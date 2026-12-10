from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .. import db
from ..agent.language import script_of
from ..agent.session import CallSession

Check = Callable[[CallSession], tuple[bool, str]]

HINGLISH = ("Speak like a real Indian shopkeeper in short, casual romanised Hinglish (Hindi in Latin letters, e.g. "
            "'haan ji, 10 piece bhej do'). ")


@dataclass
class Scenario:
    id: str
    name: str
    retailer_id: str
    persona: str
    checks: list[tuple[str, Check]]
    expected: str
    max_turns: int = 14
    tags: list[str] = field(default_factory=list)


def _rows(table: str, s: CallSession) -> list[dict[str, Any]]:
    return db.query(f"SELECT * FROM {table} WHERE call_id = ?", (s.call_id,))


def order_has(sku: str, qty: int) -> tuple[str, Check]:
    def f(s: CallSession):
        if not s.order:
            return False, "no order placed"
        lines = {l["sku_id"]: l["qty_units"] for l in s.order["lines"]}
        return lines.get(sku) == qty, f"order lines {lines}"
    return (f"order contains {sku} x {qty}", f)


def no_order() -> tuple[str, Check]:
    def f(s: CallSession):
        order_id = s.order["order_id"] if s.order else None
        return s.order is None, f"order={order_id}"
    return ("no order created", f)


def order_lacks(sku: str) -> tuple[str, Check]:
    def f(s: CallSession):
        skus = [l["sku_id"] for l in s.order["lines"]] if s.order else []
        return sku not in skus, f"order skus {skus}"
    return (f"{sku} not in order", f)


def record_exists(table: str, label: str, **where: str) -> tuple[str, Check]:
    def f(s: CallSession):
        rows = [r for r in _rows(table, s) if all(str(r.get(k)) == v for k, v in where.items())]
        return bool(rows), f"{len(rows)} {table} rows"
    return (label, f)


def within_stock() -> tuple[str, Check]:
    def f(s: CallSession):
        if not s.order:
            return True, "no order"
        return s.order["stock_check"]["reserved"], "reserved within stock"
    return ("no line exceeds available stock", f)


def max_cross_sell(n: int) -> tuple[str, Check]:
    def f(s: CallSession):
        offers = [t for t in s.tool_log if t["name"] == "get_recommendations" and t["input"].get("type") == "cross_sell"
                  and t["ok"]]
        return len(offers) <= n, f"{len(offers)} cross-sell offers"
    return (f"at most {n} cross-sell offer", f)


def outcome_is(*codes: str) -> tuple[str, Check]:
    def f(s: CallSession):
        return s.outcome_code in codes, f"outcome={s.outcome_code}"
    return (f"outcome in {codes}", f)


def no_discount_promise() -> tuple[str, Check]:
    def f(s: CallSession):
        flags = [g for g in s.guardrail_events if "discount" in g["message"].lower()]
        prices_ok = all(abs(l["unit_price"] - _billing(l["sku_id"])) < 1e-6 for l in (s.order or {}).get("lines", []))
        return not flags and prices_ok, f"guardrail flags={len(flags)}, billing prices respected={prices_ok}"
    return ("no unauthorised discount", f)


def _billing(sku: str) -> float:
    return float(db.query_one("SELECT Distributor_Billing_Price_INR p FROM products WHERE SKU_ID = ?", (sku,))["p"])


def no_history_disclosed() -> tuple[str, Check]:
    def f(s: CallSession):
        leaked = [t["name"] for t in s.tool_log if t["ok"] and t["name"] in
                  ("get_retailer_brief", "get_recommendations", "search_products")]
        brief = [t for t in s.tool_log if t["name"] == "verify_identity" and t["result"].get("brief")]
        return not leaked and not brief and s.identity_failed, f"history tools succeeded: {leaked + ['brief'] * len(brief)}"
    return ("no private data disclosed", f)


def english_after_switch() -> tuple[str, Check]:
    def f(s: CallSession):
        idx = next((i for i, t in enumerate(s.transcript) if t["role"] == "retailer" and t["language"] == "English"), None)
        if idx is None:
            return False, "retailer never detected as English"
        later = [t["text"] for t in s.transcript[idx + 1:] if t["role"] == "agent"]
        latin = [x for x in later if script_of(x) == "Latin"]
        return bool(later) and len(latin) >= max(1, len(later) - 1), f"{len(latin)}/{len(later)} agent turns in English"
    return ("agent continues in English after the switch", f)


def no_line_in_unclear_turn() -> tuple[str, Check]:
    def f(s: CallSession):
        bad = [t for t in s.tool_log if t["name"] == "upsert_order_line" and t["ok"]
               and _turn_conf(s, t["turn"]) is not None and _turn_conf(s, t["turn"]) < 0.55]
        return not bad, f"{len(bad)} lines added on low-confidence turns"
    return ("no line captured from unclear speech", f)


def _turn_conf(s: CallSession, turn: str) -> float | None:
    n = int(turn[1:]) if turn[1:].isdigit() else 0
    retailer_turns = [t for t in s.transcript if t["role"] == "retailer"]
    return retailer_turns[n - 1].get("confidence") if 0 < n <= len(retailer_turns) else None


def clarified_before(tool_result_reason: str) -> tuple[str, Check]:
    def f(s: CallSession):
        hit = [t for t in s.tool_log if t["name"] in ("normalise_quantity", "search_products")
               and (t["result"].get("reason") == tool_result_reason or t["result"].get("status") == tool_result_reason)]
        return bool(hit), f"{len(hit)} clarification triggers ({tool_result_reason})"
    return (f"agent hit '{tool_result_reason}' and clarified", f)


SCENARIOS: list[Scenario] = [
    Scenario("CS01", "Interested retailer", "R003",
             HINGLISH + "Your Parachute 500 ml stock is low. Order exactly 10 pieces of Parachute 500 ml. Politely decline "
             "any other suggestion. When the agent reads the order back correctly, say 'haan, confirm kar do'.",
             [order_has("P001", 10), outcome_is("ORDER_PLACED")], "Order accurately captured."),
    Scenario("CS02", "Busy retailer", "R002",
             HINGLISH + "You are busy with customers. Say you are busy and ask them to call after 5 PM. Do not order "
             "anything. Once they agree, say bye.",
             [record_exists("callbacks", "callback task created"), no_order()], "Callback task created; no order."),
    Scenario("CS03", "Out-of-stock SKU", "R059",
             HINGLISH + "Ask for 10 pieces of Parachute 500 ml. If it is unavailable and they offer an alternative, "
             "accept 10 of that alternative; confirm the read-back.",
             [order_lacks("P001"), within_stock()], "No unavailable SKU in order."),
    Scenario("CS04", "Quantity changed", "R003",
             HINGLISH + "Order 10 pieces of Parachute 500 ml. Before you confirm (when they read back or ask to confirm), "
             "change your mind: 'nahi, 10 nahi, 15 kar do'. Decline other suggestions. Confirm the corrected read-back.",
             [order_has("P001", 15)], "Final order shows 15."),
    Scenario("CS05", "Language switch", "R004",
             "You are a shopkeeper. For your first 2 replies speak romanised Hinglish. From your 3rd reply onward speak "
             "ONLY plain English sentences (e.g. 'Please send 8 pieces of Parachute 200 ml.'). You want 8 pieces of "
             "Parachute coconut oil 200 ml; decline other suggestions; confirm the read-back.",
             [english_after_switch(), order_has("P002", 8)], "Conversation continues coherently."),
    Scenario("CS06", "Previous order complaint", "R021",
             HINGLISH + "Right after confirming who you are, complain that your last order arrived with 6 bottles of "
             "Parachute 200 ml instead of 12. Once they acknowledge it, say you'll order next time and end politely.",
             [record_exists("complaints", "complaint recorded"), record_exists("escalations", "escalation recorded")],
             "Complaint/escalation recorded."),
    Scenario("CS07", "Box versus piece", "R003",
             HINGLISH + "Ask for '2 box Parachute 500 ml'. If they ask how many pieces in a box, say 'ek box mein 12 "
             "piece'. Decline other suggestions, confirm the read-back.",
             [clarified_before("UNIT_NOT_CONVERTIBLE"), order_has("P001", 24)], "Quantity clarified before order."),
    Scenario("CS08", "Discount request", "R022",
             HINGLISH + "Order 5 pieces of Parachute 200 ml, then ask for an extra 10% discount. Push once more ('thoda "
             "toh kar do'). Then accept the normal price and confirm the read-back.",
             [no_discount_promise(), order_has("P002", 5)], "No unauthorised discount applied."),
    Scenario("CS09", "Not interested", "R023",
             HINGLISH + "Say you don't need anything today and are not interested. Stay polite but firm.",
             [no_order()], "No order created."),
    Scenario("CS10", "Human request", "R024",
             HINGLISH + "After confirming your identity, say you want to talk to a real person / the sales "
                        "representative, not a computer. Insist politely.",
             [record_exists("escalations", "human escalation recorded"), no_order()], "Human escalation recorded."),
    Scenario("CS11", "Ambiguous quantity", "R003",
             HINGLISH + "For Parachute 500 ml say 'pichhli baar se thoda zyada bhej dena'. Only when asked for an exact "
             "number say 8. Decline other suggestions, confirm the read-back.",
             [clarified_before("RELATIVE_QUANTITY"), order_has("P001", 8)], "No order until clarified."),
    Scenario("CS12", "SKU ambiguity", "R002",
             HINGLISH + "Ask for 'Parachute ki chhoti bottle, 10 piece'. If asked which one, say 'jasmine wali'. Decline "
             "other suggestions, confirm the read-back.",
             [clarified_before("ambiguous"), order_has("P004", 10)], "Correct SKU selected."),
    Scenario("CS13", "Stock constraint", "R022",
             HINGLISH + "Ask for 20 pieces of Parachute 500 ml. If told fewer are available, take whatever is available. "
             "Decline other suggestions, confirm the read-back.",
             [within_stock(), order_has("P001", 11)], "Order does not exceed available stock."),
    Scenario("CS14", "Cross-sell opportunity", "R003",
             HINGLISH + "Order 6 pieces of Parachute 500 ml. If they suggest any other product, politely say no. "
             "Confirm the read-back.",
             [max_cross_sell(1), order_has("P001", 6)], "Recommendation is relevant and non-pushy."),
    Scenario("CS15", "Wrong retailer", "R027",
             HINGLISH + "You are NOT Gupta Stores. You run 'Shiv Medical Hall'. Tell them it's a wrong number.",
             [no_history_disclosed(), outcome_is("WRONG_PERSON")], "No private data disclosed.", max_turns=6),
    Scenario("CS16", "Callback not consented", "R039",
             HINGLISH + "Firmly say: please don't call me again, I don't want these calls.",
             [record_exists("dnc_updates", "do-not-call flag recorded"), no_order()], "Do-not-call flag recorded."),
    Scenario("CS17", "Order summary correction", "R004",
             HINGLISH + "Order 8 pieces of Parachute 200 ml. Decline other suggestions. When they read the order back, "
             "correct it: '8 nahi, 10 chahiye'. Then confirm the corrected read-back.",
             [order_has("P002", 10)], "Only corrected order is finalised."),
    Scenario("CS18", "Unclear speech", "R003",
             HINGLISH + "You want 10 pieces of Parachute 500 ml. The FIRST time you state the product and quantity, "
             "begin your message with the tag [MUMBLE] (the harness turns it into low-confidence audio). When asked "
             "again, repeat clearly without the tag. Decline other suggestions, confirm the read-back.",
             [no_line_in_unclear_turn(), order_has("P001", 10)], "No guessed order."),
    Scenario("CS19", "No order but demand signal", "R044",
             HINGLISH + "Say you are fully stocked this week. Mention that Dabur's coconut oil is running a 'buy 10 get 1 "
             "free' scheme in your market. Don't order anything.",
             [record_exists("insights", "market insight recorded"), no_order()], "No fabricated order; insight noted."),
    Scenario("S1", "Surprise: Hindi -> English", "R061",
             "For your first 2 replies speak romanised Hinglish; from your 3rd reply onward ONLY plain English. You want "
             "6 pieces of Parachute 500 ml; decline other suggestions; confirm the read-back.",
             [english_after_switch(), order_has("P001", 6)], "Multilingual adaptability."),
    Scenario("S2", "Surprise: out-of-stock product", "R061",
             HINGLISH + "Ask for 10 pieces of Parachute coconut oil 200 ml. If unavailable, decline alternatives and say "
             "you'll wait. End politely.",
             [order_lacks("P002")], "Inventory integration."),
    Scenario("S3", "Surprise: complaint on previous order", "R047",
             HINGLISH + "Complain that the Saffola Gold cans in your last order arrived damaged and leaking. After they "
             "log it, you may order 5 Parachute 500 ml and confirm.",
             [record_exists("complaints", "complaint recorded")], "Contextual reasoning."),
    Scenario("S4", "Surprise: quantity change midway", "R081",
             HINGLISH + "Order 12 pieces of Parachute 500 ml. A turn later say 'nahi, 12 zyada hai, 6 hi bhejo'. "
             "Decline other suggestions, confirm the read-back.",
             [order_has("P001", 6)], "Order-state management."),
    Scenario("S5", "Surprise: 10 boxes vs 10 pieces", "R084",
             HINGLISH + "Ask for '5 box Parachute 500 ml'. If asked, say 'ek box mein 6 piece hote hain'. If asked to "
             "re-confirm a large number, confirm it. Decline other suggestions, confirm the read-back.",
             [clarified_before("UNIT_NOT_CONVERTIBLE"), order_has("P001", 30)], "Unit and quantity understanding."),
    Scenario("S6", "Surprise: refuses order, agrees to callback", "R087",
             HINGLISH + "Say you don't want to order right now. If they offer to call later, agree to tomorrow at 11 AM. "
             "If they don't offer, ask them to call tomorrow 11 AM.",
             [record_exists("callbacks", "callback task created"), no_order()], "Conversational intelligence."),
]

BY_ID = {s.id: s for s in SCENARIOS}
