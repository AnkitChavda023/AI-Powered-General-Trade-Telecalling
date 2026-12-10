import pytest

from app import db, repository
from app.agent import language, orchestrator
from app.agent.session import new_session
from app.agent.tools import TOOL_DEFS, run_tool


def verified(rid="R003"):
    s = new_session(rid)
    run_tool(s, "verify_identity", {"confirmed": True, "name_heard": ""})
    return s


def test_tool_schemas_are_strict():
    for t in TOOL_DEFS:
        sch = t["input_schema"]
        assert t["strict"] and sch["additionalProperties"] is False
        assert set(sch["required"]) == set(sch["properties"])


def test_history_locked_before_identity():
    s = new_session("R003")
    for name, args in [("get_recommendations", {"type": "replenish"}), ("search_products", {"query": "parachute"}),
                       ("get_retailer_brief", {})]:
        assert run_tool(s, name, args)["error"] == "IDENTITY_NOT_VERIFIED"


def test_wrong_person_locks_everything():
    s = new_session("R027")
    run_tool(s, "verify_identity", {"confirmed": False, "name_heard": "Shiv Medical"})
    assert run_tool(s, "schedule_callback", {"when_text": "", "time_24h": "", "reason": ""})["error"] == "WRONG_PERSON"
    assert run_tool(s, "end_call", {"outcome": "NO_ORDER", "summary": ""})["outcome"] == "WRONG_PERSON"


def test_confirm_requires_readback_and_yes():
    s = verified()
    run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 10, "origin": "REPLENISHMENT",
                                      "retailer_words": "10", "large_qty_confirmed": False})
    h = s.cart.hash
    assert run_tool(s, "confirm_order", {"cart_hash": h})["error"] == "READBACK_REQUIRED"
    run_tool(s, "get_order_summary", {})
    orchestrator._check_readback(s, "Parachute 500 ml के 10 पीस, कुल ₹1,760. कन्फर्म कर दूँ?")
    assert s.readback_done
    s.last_user_text = "nahi ruko"
    assert run_tool(s, "confirm_order", {"cart_hash": h})["error"] == "RETAILER_DID_NOT_CONFIRM"
    s.last_user_text = "haan confirm kar do"
    res = run_tool(s, "confirm_order", {"cart_hash": h})
    assert res["ok"] and s.order["total_value"] == 1760


def test_change_after_readback_relocks_confirmation():
    s = verified()
    run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 10, "origin": "REPLENISHMENT",
                                      "retailer_words": "", "large_qty_confirmed": False})
    run_tool(s, "get_order_summary", {})
    orchestrator._check_readback(s, "10 pieces, total ₹1760")
    old = s.cart.hash
    run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 15, "origin": "REPLENISHMENT",
                                      "retailer_words": "15 kar do", "large_qty_confirmed": False})
    s.last_user_text = "haan"
    assert run_tool(s, "confirm_order", {"cart_hash": old})["error"] == "CART_CHANGED"
    assert run_tool(s, "confirm_order", {"cart_hash": s.cart.hash})["error"] == "READBACK_REQUIRED"


def test_incomplete_readback_does_not_unlock():
    s = verified()
    run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 10, "origin": "REPLENISHMENT",
                                      "retailer_words": "", "large_qty_confirmed": False})
    run_tool(s, "get_order_summary", {})
    orchestrator._check_readback(s, "Aapka order ready hai, confirm kar doon?")
    assert not s.readback_done and s.guardrail_events


def test_low_confidence_blocks_line_capture():
    s = verified()
    s.last_user_confidence = 0.3
    r = run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 10, "origin": "REPLENISHMENT",
                                          "retailer_words": "", "large_qty_confirmed": False})
    assert r["error"] == "LOW_CONFIDENCE_AUDIO"


def test_one_cross_sell_per_call():
    s = verified()
    assert run_tool(s, "get_recommendations", {"type": "cross_sell"})["error"] == "TOO_EARLY"
    run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 6, "origin": "REPLENISHMENT",
                                      "retailer_words": "", "large_qty_confirmed": False})
    assert run_tool(s, "get_recommendations", {"type": "cross_sell"})["candidate"]["sku_id"] == "P013"
    assert run_tool(s, "get_recommendations", {"type": "cross_sell"})["error"] == "CROSS_SELL_ALREADY_OFFERED"


def test_callback_outside_hours_rejected():
    s = verified()
    assert run_tool(s, "schedule_callback", {"when_text": "raat 10 baje", "time_24h": "22:00",
                                             "reason": "busy"})["error"] == "OUTSIDE_CALLING_HOURS"
    assert run_tool(s, "schedule_callback", {"when_text": "after 5", "time_24h": "17:00", "reason": "busy"})["ok"]


def test_dnc_takes_effect_immediately():
    s = verified("R039")
    run_tool(s, "set_do_not_call", {"reason": "asked"})
    assert repository.retailer("R039")["DNC"]


@pytest.mark.parametrize("text,expected", [
    ("Please send eight pieces of Parachute.", "English"),
    ("haan ji, 10 piece bhej do", "Hindi"),
    ("हाँ जी भेज दो", "Hindi"),
    ("ok", "Hindi"),
])
def test_language_detection(text, expected):
    assert language.detect_language(text, "Hindi", "Hindi") == expected


@pytest.mark.parametrize("text,expected", [
    ("haan confirm kar do", True), ("Yes, please place it", True), ("हाँ जी", True), ("kar do na", True),
    ("nahi, 15 kar do", False), ("wait, change it", False), ("hmm", None),
])
def test_affirmation(text, expected):
    assert language.is_affirmative(text) is expected
