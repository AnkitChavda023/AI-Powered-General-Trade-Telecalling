from __future__ import annotations

import re
from typing import Any, Callable

from .. import config, repository
from ..domain import catalog, inventory, outcomes, quantity, recommend
from .language import is_affirmative
from .session import CallSession


def _obj(props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


S = {"type": "string"}
SKU = {"type": "string", "description": "SKU_ID such as P001 (from search_products / recommendations)."}

TOOL_DEFS: list[dict[str, Any]] = [
    {"name": "verify_identity",
     "description": "Record whether the person on the phone confirmed they are the named shop/owner. Call this as "
                    "soon as they confirm or deny. When confirmed=true the result contains the retailer brief "
                    "(history, due items, suggestions). Purchase history stays locked until then.",
     "input_schema": _obj({"confirmed": {"type": "boolean"},
                           "name_heard": {**S, "description": "Shop/person name they said, or '' if none."}})},
    {"name": "get_retailer_brief",
     "description": "Re-fetch the retailer brief: profile, top due items with suggested quantities, open issues.",
     "input_schema": _obj({})},
    {"name": "search_products",
     "description": "Resolve how the retailer described a product to SKU candidates, with billing price, MRP and "
                    "stock at their distributor. Pass ONLY product words in English/romanised form (brand, product, "
                    "pack size, variant, e.g. 'Parachute coconut oil 200 ml', 'parachute chhoti bottle', "
                    "'saffola gold'). Never include the quantity. If status is 'ambiguous', ask the retailer which "
                    "one they mean; never pick for them.",
     "input_schema": _obj({"query": S})},
    {"name": "check_stock",
     "description": "Available units of a SKU at the retailer's mapped distributor.",
     "input_schema": _obj({"sku_id": SKU})},
    {"name": "get_recommendations",
     "description": "type='replenish': top due items (in stock) with suggested quantity and reason. "
                    "type='cross_sell': the ONE relevant in-stock cross-sell/upsell for this retailer (max one offer "
                    "per call; only offer after at least one item is ordered and never after a refusal/complaint).",
     "input_schema": _obj({"type": {"type": "string", "enum": ["replenish", "cross_sell"]}})},
    {"name": "get_alternatives",
     "description": "In-stock alternatives for an out-of-stock or short SKU. Offer at most one, without pressure.",
     "input_schema": _obj({"sku_id": SKU})},
    {"name": "normalise_quantity",
     "description": "Convert the retailer's spoken quantity for ONE SKU into sellable units (handles dozen, "
                    "litres/kg vs pack size, Hindi/English number words, 'same as last time'). Always call this "
                    "before upsert_order_line. If status is 'needs_clarification', ask the retailer; do not guess.",
     "input_schema": _obj({
         "sku_id": SKU,
         "spoken_quantity": {**S, "description": "The retailer's exact words for this quantity, e.g. 'do darjan', "
                                                 "'15', '10 box', 'pichhli baar jitna'."},
         "number_heard": {"type": "number", "description": "The number you understood, or -1 if none."},
         "unit_heard": {"type": "string", "enum": ["piece", "dozen", "half_dozen", "box", "litre", "ml", "kg",
                                                   "gram", "unknown"]}})},
    {"name": "upsert_order_line",
     "description": "Add a line or REPLACE the quantity of an existing line (re-stating a SKU never duplicates it). "
                    "qty_units must come from normalise_quantity. Validates stock, MOQ and unusual quantities.",
     "input_schema": _obj({
         "sku_id": SKU, "qty_units": {"type": "integer"},
         "origin": {"type": "string", "enum": ["REPLENISHMENT", "CROSS_SELL", "RETAILER_REQUEST"]},
         "retailer_words": {**S, "description": "What the retailer said for this line."},
         "large_qty_confirmed": {"type": "boolean",
                                 "description": "true only after the retailer re-confirmed an unusually large qty."}})},
    {"name": "remove_order_line", "description": "Remove a SKU from the order.", "input_schema": _obj({"sku_id": SKU})},
    {"name": "get_order_summary",
     "description": "Current order lines, line values and total at distributor billing price, plus cart_hash. Call "
                    "this right before reading the order back, then read EVERY line (product, pack size, quantity "
                    "in digits) and the total in digits exactly as returned.",
     "input_schema": _obj({})},
    {"name": "confirm_order",
     "description": "Place the order. Only after you read back the latest summary AND the retailer clearly said yes "
                    "in their latest reply. Pass the cart_hash you read back.",
     "input_schema": _obj({"cart_hash": S})},
    {"name": "schedule_callback",
     "description": "Retailer is busy or asks to be called later. Records the callback; place no order.",
     "input_schema": _obj({
         "when_text": {**S, "description": "When they asked, in their words."},
         "time_24h": {**S, "description": "Requested time as HH:MM (24h) if known, else ''."},
         "reason": S})},
    {"name": "log_complaint",
     "description": "Record a complaint about a previous order/delivery. Always acknowledge it; it is escalated.",
     "input_schema": _obj({
         "category": {"type": "string", "enum": ["WRONG_QUANTITY", "WRONG_ITEM", "DAMAGED", "LATE_DELIVERY",
                                                 "BILLING", "OTHER"]},
         "description": S, "related_order_ref": {**S, "description": "Order reference if mentioned, else ''."}})},
    {"name": "escalate_to_human",
     "description": "Hand over to a human sales representative (callback with your summary). Use when the retailer "
                    "asks for a person, is angry, after repeated misunderstanding, or for discounts/credit/schemes.",
     "input_schema": _obj({
         "reason": {"type": "string", "enum": ["RETAILER_REQUEST", "COMPLAINT", "ANGRY", "REPEATED_MISUNDERSTANDING",
                                               "DISCOUNT_OR_CREDIT", "OUT_OF_SCOPE", "OTHER"]},
         "priority": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
         "summary": {**S, "description": "2-3 lines for the human: who, what they want, what was promised."}})},
    {"name": "set_do_not_call",
     "description": "Retailer asked not to be called again. Takes effect immediately.",
     "input_schema": _obj({"reason": S})},
    {"name": "record_insight",
     "description": "Store useful market information mentioned in passing (competitor promotion, demand trend, "
                    "discount request, product feedback). Never forces an order.",
     "input_schema": _obj({
         "category": {"type": "string", "enum": ["COMPETITOR_PROMO", "DEMAND_SIGNAL", "DISCOUNT_REQUEST",
                                                 "PRODUCT_FEEDBACK", "OTHER"]},
         "text": S, "competitor": {**S, "description": "Competitor brand, or ''."}})},
    {"name": "end_call",
     "description": "End the call after your goodbye. outcome must match what happened.",
     "input_schema": _obj({
         "outcome": {"type": "string", "enum": ["ORDER_PLACED", "NO_ORDER", "NOT_INTERESTED", "CALLBACK", "ESCALATED",
                                                "DNC", "WRONG_PERSON"]},
         "summary": {**S, "description": "One-line call summary."}})},
]
for _t in TOOL_DEFS:
    _t["strict"] = True

SCHEMAS = {t["name"]: t["input_schema"] for t in TOOL_DEFS}
OPTIONAL_TEXT = {"name_heard", "retailer_words", "related_order_ref", "competitor", "time_24h", "when_text", "reason",
                 "summary"}
TRUE_WORDS = {"true", "yes", "1"}
FALSE_WORDS = {"false", "no", "0"}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _coerce_value(value: Any, spec: dict[str, Any]) -> Any:
    kind = spec.get("type")
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        word = str(value).strip().lower()
        if word in TRUE_WORDS:
            return True
        if word in FALSE_WORDS:
            return False
        raise ValueError("must be true or false")
    if kind == "integer":
        if _is_number(value) and float(value).is_integer():
            return int(value)
        if isinstance(value, str) and re.fullmatch(r"\s*-?\d+(\.0+)?\s*", value):
            return int(float(value))
        raise ValueError("must be a whole number")
    if kind == "number":
        if _is_number(value):
            return float(value)
        try:
            return float(str(value))
        except ValueError:
            raise ValueError("must be a number") from None
    if kind == "string":
        if isinstance(value, str):
            return value
        if _is_number(value):
            return str(value)
        raise ValueError("must be text")
    return value


def validate_args(name: str, args: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    properties = SCHEMAS[name]["properties"]
    clean: dict[str, Any] = {}
    for key, spec in properties.items():
        if key not in args or args[key] is None:
            if spec.get("type") == "boolean":
                clean[key] = False
            elif key in OPTIONAL_TEXT:
                clean[key] = ""
            elif key == "number_heard":
                clean[key] = -1
            elif key == "unit_heard":
                clean[key] = "unknown"
            else:
                return {}, f"missing argument '{key}'"
            continue
        try:
            clean[key] = _coerce_value(args[key], spec)
        except ValueError as e:
            return {}, f"argument '{key}' {e}"
        if "enum" in spec and clean[key] not in spec["enum"]:
            return {}, f"argument '{key}' must be one of {spec['enum']}"
    return clean, None


NEEDS_IDENTITY = {"get_retailer_brief", "search_products", "check_stock", "get_recommendations", "get_alternatives",
                  "normalise_quantity", "upsert_order_line", "remove_order_line", "get_order_summary", "confirm_order"}
ORDER_MUTATING = {"upsert_order_line", "remove_order_line", "confirm_order"}


def _err(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "error": code, "message": message, **extra}


def brief(s: CallSession) -> dict[str, Any]:
    r = s.retailer
    reco = recommend.replenishment(s.retailer_id, retailer=r)
    complaints = repository.open_complaints(s.retailer_id)
    callbacks = repository.pending_callbacks(s.retailer_id)
    return {
        "retailer": {"id": r["Retailer_ID"], "name": r["Retailer_Name"], "city": r["City"], "state": r["State"],
                     "outlet_type": r["Outlet_Type"], "preferred_language": r["Language"],
                     "preferred_brands": r["Preferred_Brands_List"], "purchase_frequency_days": r["Purchase_Frequency_Days"],
                     "typical_order_value_inr": r["Typical_Order_Value_INR"], "distributor_id": r["Distributor_ID"]},
        "top_due_items": [{k: i[k] for k in ("sku_id", "product", "pack_size", "last_order_qty", "previous_order_qty",
                                             "days_since_last_order", "suggested_qty", "available_units",
                                             "stock_status", "billing_price_inr", "reason")} for i in reco["items"]],
        "due_but_out_of_stock": [{"sku_id": i["sku_id"], "product": i["product"], "pack_size": i["pack_size"]}
                                 for i in reco["out_of_stock_due"][:3]],
        "open_complaints": [{"category": c["category"], "description": c["description"]} for c in complaints],
        "pending_callback": callbacks[0]["requested_time"] if callbacks else None,
        "how_to_use": "Mention the top 2-3 due items naturally, anchoring on last order qty ('last time you took 6'). "
                      "Let the retailer name the quantity; state suggested_qty only if they ask how much.",
    }


def _remember_money(s: CallSession, result: Any) -> None:
    if isinstance(result, dict):
        for key, value in result.items():
            is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
            is_money_key = any(word in key for word in ("price", "value", "total", "mrp", "inr"))
            if is_number and is_money_key:
                s.tool_values_inr.add(float(value))
            else:
                _remember_money(s, value)
    elif isinstance(result, list):
        for v in result:
            _remember_money(s, v)


def run_tool(s: CallSession, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if s.ended:
        return _err("CALL_ENDED", "The call has ended.")
    if s.identity_failed and name not in ("end_call", "verify_identity"):
        return _err("WRONG_PERSON", "Identity was not confirmed. Do not share any details; apologise and end_call "
                                    "with outcome WRONG_PERSON.")
    if name in NEEDS_IDENTITY and not s.identity_verified:
        return _err("IDENTITY_NOT_VERIFIED", "First confirm you are speaking to the right shop/owner and call "
                                             "verify_identity. Do not mention purchase history before that.")
    if s.order and name in ORDER_MUTATING:
        return _err("ORDER_ALREADY_PLACED", f"Order {s.order['order_id']} is already placed. For additional items, "
                                            "offer a callback or note it for the sales rep.")
    fn = HANDLERS.get(name)
    if fn is None:
        return _err("UNKNOWN_TOOL", name)
    clean_args, problem = validate_args(name, args)
    if problem:
        return _err("INVALID_ARGUMENTS", f"{name}: {problem}. Call it again with correct arguments.")
    result = fn(s, clean_args)
    _remember_money(s, result)
    return result


def _low_confidence(s: CallSession) -> bool:
    return s.last_user_confidence is not None and s.last_user_confidence < config.LOW_STT_CONFIDENCE


def _verify_identity(s: CallSession, a: dict) -> dict:
    if a.get("confirmed"):
        s.identity_verified = True
        s.identity_failed = False
        return {"ok": True, "identity_verified": True, "brief": brief(s)}
    s.identity_failed = True
    s.guardrail("info", "Identity not confirmed: history locked, call must end without disclosure")
    return {"ok": True, "identity_verified": False,
            "instruction": "Wrong person. Apologise briefly, disclose NOTHING about the retailer or orders, "
                           "and end_call with outcome WRONG_PERSON."}


def _search(s: CallSession, a: dict) -> dict:
    result = catalog.resolve(a["query"], s.retailer_id, s.cart.distributor_id)
    if result.get("status") == "ambiguous":
        s.ambiguous_turn = s.user_turn_index
        s.ambiguous_skus |= {c["sku_id"] for c in result.get("candidates", [])}
    elif result.get("match"):
        s.ambiguous_skus.discard(result["match"]["sku_id"])
    return result


def _check_stock(s: CallSession, a: dict) -> dict:
    if not repository.product(a["sku_id"]):
        return _err("UNKNOWN_SKU", a["sku_id"])
    st = inventory.stock(s.cart.distributor_id, a["sku_id"])
    in_cart = s.cart.lines.get(a["sku_id"])
    return {**st, "already_in_order": in_cart.qty_units if in_cart else 0}


def _recommendations(s: CallSession, a: dict) -> dict:
    if a["type"] == "replenish":
        s.recommendations_fetched = True
        reco = recommend.replenishment(s.retailer_id)
        return {"items": reco["items"], "due_but_out_of_stock": [i["sku_id"] for i in reco["out_of_stock_due"]]}
    if s.cross_sell_offered:
        return _err("CROSS_SELL_ALREADY_OFFERED", "Only one cross-sell per call. Move on to the read-back.")
    if not s.cart.lines:
        return _err("TOO_EARLY", "Offer a cross-sell only after at least one item is in the order.")
    if any(r["kind"] == "complaint" for r in s.records):
        return _err("NOT_NOW", "A complaint was raised on this call; do not cross-sell.")
    res = recommend.cross_sell(s.retailer_id, exclude_skus=set(s.cart.lines))
    if res.get("candidate"):
        s.cross_sell_offered = True
        s.cross_sell_sku = res["candidate"]["sku_id"]
        res["instruction"] = ("Offer this ONE item in one short sentence with the pitch fact. If they decline, say "
                              "it's fine and move to the read-back. Do not offer anything else.")
    return res


def _alternatives(s: CallSession, a: dict) -> dict:
    return {"alternatives": recommend.alternatives(s.retailer_id, a["sku_id"]),
            "instruction": "Offer at most one alternative, without pressure."}


def _normalise(s: CallSession, a: dict) -> dict:
    if _low_confidence(s):
        return _err("LOW_CONFIDENCE_AUDIO", "Speech recognition was unsure on this turn. Ask the retailer to repeat "
                                            "the product and quantity; do not act on what you heard.")
    number_heard = a.get("number_heard")
    if number_heard is not None and number_heard < 0:
        number_heard = None
    return quantity.normalise(a["spoken_quantity"], a["sku_id"], s.retailer_id,
                              llm_number=number_heard, llm_unit=a.get("unit_heard"))


def _upsert(s: CallSession, a: dict) -> dict:
    if _low_confidence(s):
        return _err("LOW_CONFIDENCE_AUDIO", "Speech recognition was unsure on this turn; confirm before adding.")
    if a["sku_id"] in s.ambiguous_skus and s.ambiguous_turn == s.user_turn_index:
        return _err("NEEDS_PACK_CLARIFICATION", "The retailer has not yet chosen between the matching products. "
                    "Ask which product and pack size they mean, then search again after they answer.")
    return s.cart.upsert(a["sku_id"], a["qty_units"], a["origin"], a.get("retailer_words", ""),
                         bool(a.get("large_qty_confirmed")))


def _retailer_brief(s: CallSession, a: dict) -> dict:
    return {"ok": True, "brief": brief(s)}


def _remove(s: CallSession, a: dict) -> dict:
    return s.cart.remove(a["sku_id"])


def _summary(s: CallSession, a: dict) -> dict:
    if not s.cart.lines:
        return _err("EMPTY_ORDER", "No items in the order yet.")
    s.readback_attempted = True
    s.pending_readback_hash = s.cart.hash
    summ = s.cart.summary()
    summ["instruction"] = ("Read back every line (product, pack size, quantity in digits) and the total "
                           f"Rs {summ['total_value_inr']:g} in digits, then ask for a clear yes.")
    return summ


def _confirm(s: CallSession, a: dict) -> dict:
    if not s.cart.lines:
        return _err("EMPTY_ORDER", "Nothing to confirm.")
    if a["cart_hash"] != s.cart.hash:
        return _err("CART_CHANGED", "The order changed after your read-back. Call get_order_summary and read it again.")
    if not (s.readback_done and s.readback_hash == s.cart.hash):
        return _err("READBACK_REQUIRED", "Read back the full latest order (every line + total, in digits) and get a "
                                         "clear yes before confirming.")
    verdict = is_affirmative(s.last_user_text)
    if verdict is False:
        return _err("RETAILER_DID_NOT_CONFIRM", "The retailer's last reply was not a yes (or asked for a change). "
                                                "Clarify what they want to change.")
    affirmation = "lexicon"
    if verdict is None:
        if s.unclear_affirmation_turn == 0:
            s.unclear_affirmation_turn = s.user_turn_index
            return _err("AFFIRMATION_UNCLEAR", "Could not detect a clear yes. Ask: 'Kya main order confirm kar doon?'")
        if s.unclear_affirmation_turn == s.user_turn_index:
            return _err("AFFIRMATION_UNCLEAR", "Wait for the retailer's answer to your confirmation question.")
        affirmation = "llm_judged"
        s.guardrail("warn", "Confirmation accepted on model judgement (no lexicon match)")
    res = outcomes.create_order(call_id=s.call_id, retailer=s.retailer, cart=s.cart, language=s.language_current,
                                confirmation_utterance=s.last_user_text, affirmation=affirmation)
    if not res["ok"]:
        s.readback_done = False
        return res
    s.order = res["order"]
    outcomes.close_callbacks(s.retailer_id)
    s.records.append({"kind": "order", "data": s.order})
    ref = s.order["order_id"][-4:]
    return {"ok": True, "order_id": s.order["order_id"], "short_ref_to_speak": " ".join(ref),
            "total_value_inr": s.order["total_value"], "oms_ack": s.order.get("oms_ack"),
            "instruction": "Tell the retailer the order is placed, give the short reference, thank them, then "
                           "end_call with outcome ORDER_PLACED."}


_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _callback(s: CallSession, a: dict) -> dict:
    t = (a.get("time_24h") or "").strip()
    if t:
        m = _TIME_RE.match(t)
        if not m:
            return _err("BAD_TIME", "time_24h must be HH:MM or ''.")
        hh = int(m.group(1))
        if hh < 9 or hh >= 21:
            return _err("OUTSIDE_CALLING_HOURS", "Calls are allowed only 09:00-21:00. Ask for a time in that window.")
    when_text = (a.get("when_text") or "").strip()
    if t and when_text:
        requested = f"{t} ({when_text})"
    else:
        requested = t or when_text or "unspecified"
    rec = outcomes.add_callback(s.retailer_id, s.call_id, requested, a.get("reason", ""))
    s.records.append({"kind": "callback", "data": rec})
    return {"ok": True, "callback": rec, "instruction": "Confirm the time back politely; do not push an order."}


def _complaint(s: CallSession, a: dict) -> dict:
    severity = "HIGH" if a["category"] in ("WRONG_QUANTITY", "WRONG_ITEM", "DAMAGED", "BILLING") else "MEDIUM"
    rec = outcomes.add_complaint(s.retailer_id, s.call_id, a["category"], a["description"],
                                 a.get("related_order_ref", ""), severity)
    esc = outcomes.add_escalation(s.retailer_id, s.call_id, "COMPLAINT", severity,
                                  f"Complaint ({a['category']}): {a['description']}")
    s.records += [{"kind": "complaint", "data": rec}, {"kind": "escalation", "data": esc}]
    return {"ok": True, "complaint": rec, "escalated_to": "sales representative",
            "instruction": "Apologise and assure them the sales rep will follow up. Ask if they still want to "
                           "place today's order; respect their answer. No cross-sell on this call."}


def _order_status_text(s: CallSession) -> str:
    if s.order:
        return f"placed {s.order['order_id']}"
    if s.cart.lines:
        items = ", ".join(f"{line.sku_id} x {line.qty_units}" for line in s.cart.lines.values())
        return f"draft ({items})"
    return "none"


def _escalate(s: CallSession, a: dict) -> dict:
    summary = (f"{s.retailer['Retailer_Name']} ({s.retailer_id}): {a['summary']} | "
               f"stage={s.stage} | order={_order_status_text(s)}")
    rec = outcomes.add_escalation(s.retailer_id, s.call_id, a["reason"], a["priority"], summary)
    s.records.append({"kind": "escalation", "data": rec})
    return {"ok": True, "escalation": rec,
            "instruction": "Tell the retailer a sales representative will call them back. Do not obstruct."}


def _dnc(s: CallSession, a: dict) -> dict:
    rec = outcomes.set_dnc(s.retailer_id, s.call_id, a["reason"])
    s.records.append({"kind": "dnc", "data": rec})
    return {"ok": True, **rec, "instruction": "Confirm politely that they will not be called again, then end_call "
                                              "with outcome DNC."}


def _insight(s: CallSession, a: dict) -> dict:
    rec = outcomes.add_insight(s.retailer_id, s.call_id, a["category"], a["text"], a.get("competitor", ""))
    s.records.append({"kind": "insight", "data": rec})
    return {"ok": True, "insight": rec}


def _end(s: CallSession, a: dict) -> dict:
    outcome = a["outcome"]
    if s.order and outcome != "ORDER_PLACED":
        s.guardrail("warn", f"end_call outcome {outcome} corrected to ORDER_PLACED (order exists)")
        outcome = "ORDER_PLACED"
    if outcome == "ORDER_PLACED" and not s.order:
        s.guardrail("warn", "end_call said ORDER_PLACED but no order was confirmed; recorded as NO_ORDER")
        outcome = "NO_ORDER"
    if s.identity_failed:
        outcome = "WRONG_PERSON"
    s.outcome_code = outcome
    s.end_summary = a.get("summary", "")
    s.pending_end = True
    return {"ok": True, "outcome": outcome, "instruction": "Say a short goodbye if you have not already."}


HANDLERS: dict[str, Callable[[CallSession, dict], dict]] = {
    "verify_identity": _verify_identity,
    "get_retailer_brief": _retailer_brief,
    "search_products": _search,
    "check_stock": _check_stock,
    "get_recommendations": _recommendations,
    "get_alternatives": _alternatives,
    "normalise_quantity": _normalise,
    "upsert_order_line": _upsert,
    "remove_order_line": _remove,
    "get_order_summary": _summary,
    "confirm_order": _confirm,
    "schedule_callback": _callback,
    "log_complaint": _complaint,
    "escalate_to_human": _escalate,
    "set_do_not_call": _dnc,
    "record_insight": _insight,
    "end_call": _end,
}
