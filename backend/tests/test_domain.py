import pytest

from app import db, repository
from app.domain import catalog, inventory, outcomes, planner, quantity, recommend
from app.domain.cart import Cart


def resolve(rid, q):
    return catalog.resolve(q, rid, repository.retailer(rid)["Distributor_ID"])


def test_dnc_retailers_never_eligible():
    plan = {p["retailer_id"]: p for p in planner.plan()}
    for rid in ("R001", "R025", "R082"):
        assert plan[rid]["dnc"] and not plan[rid]["eligible"]
        assert plan[rid]["exclusion_reason"] == "Do-not-call flag"


def test_due_retailers_count_matches_readme():
    assert sum(p["eligible"] for p in planner.plan()) == 31


def test_preferences_is_language_source_of_truth():
    assert repository.retailer("R005")["Language"] == "Gujarati"


def test_r003_worked_example():
    items = recommend.replenishment("R003")["items"]
    assert [i["sku_id"] for i in items] == ["P001", "P010", "P009"]
    by = {i["sku_id"]: i for i in items}
    assert by["P001"]["suggested_qty"] == 5
    assert by["P009"]["suggested_qty"] == 11


def test_cross_sell_skips_out_of_stock_livon_100ml():
    cand = recommend.cross_sell("R003")["candidate"]
    assert cand["sku_id"] == "P013"


def test_cross_sell_never_returns_out_of_stock_or_excluded():
    for r in repository.all_retailers():
        c = recommend.cross_sell(r["Retailer_ID"])["candidate"]
        if c:
            assert inventory.available(r["Distributor_ID"], c["sku_id"]) > 0


def test_replenishment_excludes_zero_stock():
    reco = recommend.replenishment("R059")
    assert "P001" not in [i["sku_id"] for i in reco["all_in_stock_ranked"]]
    assert "P001" in [i["sku_id"] for i in reco["out_of_stock_due"]]


def test_alternatives_are_in_stock_same_category():
    alts = recommend.alternatives("R059", "P001")
    assert alts and all(a["available_units"] > 0 for a in alts)
    assert all(repository.product(a["sku_id"])["Category"] == "Coconut oil" for a in alts)


def test_exact_pack_resolves():
    assert resolve("R003", "Parachute 500 ml")["match"]["sku_id"] == "P001"


def test_small_bottle_is_ambiguous_when_several_variants_bought():
    r = resolve("R002", "Parachute chhoti bottle")
    assert r["status"] == "ambiguous"
    assert {"P002", "P004", "P005"} <= {c["sku_id"] for c in r["candidates"]}


def test_history_disambiguates_plain_200ml():
    assert resolve("R004", "Parachute 200 ml")["match"]["sku_id"] == "P002"


def test_named_variant_filters():
    assert resolve("R002", "parachute jasmine 200 ml")["match"]["sku_id"] == "P004"


def test_saffola_gold_pack_ambiguous_when_both_bought():
    r = resolve("R023", "Saffola Gold")
    assert r["status"] == "ambiguous" and {c["sku_id"] for c in r["candidates"]} == {"P006", "P007"}


def test_unknown_product():
    assert resolve("R003", "Fortune sunflower")["status"] == "not_found"


@pytest.mark.parametrize("spoken,sku,qty", [
    ("15", "P001", 15), ("do darjan", "P001", 24), ("ek darjan", "P001", 12), ("aadha darjan", "P002", 6),
    ("pandrah", "P001", 15), ("पंद्रह", "P001", 15), ("१५", "P001", 15), ("dedh sau", "P001", 150),
    ("10 litre", "P006", 10), ("10 litre", "P007", 2), ("same as last time", "P001", 6), ("ten pieces", "P001", 10),
])
def test_quantity_ok(spoken, sku, qty):
    r = quantity.normalise(spoken, sku, "R003")
    assert r["status"] == "ok" and r["qty_units"] == qty


@pytest.mark.parametrize("spoken,sku,reason", [
    ("10 boxes", "P001", "UNIT_NOT_CONVERTIBLE"), ("2 peti", "P001", "UNIT_NOT_CONVERTIBLE"),
    ("thoda zyada", "P001", "VAGUE_QUANTITY"), ("a few more than last time", "P001", "RELATIVE_QUANTITY"),
    ("dedh", "P001", "NOT_WHOLE_NUMBER"), ("7 litre", "P007", "UNIT_NOT_WHOLE"), ("2 kg", "P001", "UNIT_MISMATCH"),
])
def test_quantity_needs_clarification(spoken, sku, reason):
    r = quantity.normalise(spoken, sku, "R003")
    assert r["status"] == "needs_clarification" and r["reason"] == reason


def test_box_from_llm_unit_still_clarifies():
    assert quantity.normalise("10", "P001", "R003", llm_number=10, llm_unit="box")["status"] == "needs_clarification"


def test_parser_llm_disagreement_clarifies():
    assert quantity.normalise("pandrah", "P001", "R003", llm_number=50)["reason"] == "READING_MISMATCH"


def test_cart_replaces_line_and_changes_hash():
    c = Cart("R003", "D001")
    c.upsert("P001", 10, "REPLENISHMENT", "10 de do")
    h1 = c.hash
    res = c.upsert("P001", 15, "REPLENISHMENT", "15 kar do")
    assert res["action"] == "replaced" and res["previous_qty"] == 10
    assert len(c.lines) == 1 and c.lines["P001"].qty_units == 15 and c.hash != h1


def test_cart_rejects_over_stock():
    c = Cart("R003", "D001")
    r = c.upsert("P009", 20, "REPLENISHMENT", "20")
    assert not r["ok"] and r["error"] == "EXCEEDS_STOCK" and r["available_units"] == 13


def test_cart_rejects_out_of_stock():
    r = Cart("R059", "D006").upsert("P001", 5, "REPLENISHMENT", "5")
    assert r["error"] == "OUT_OF_STOCK"


def test_large_qty_needs_confirmation():
    c = Cart("R003", "D001")
    assert c.upsert("P001", 50, "REPLENISHMENT", "50")["error"] == "NEEDS_LARGE_QTY_CONFIRMATION"
    assert c.upsert("P001", 50, "REPLENISHMENT", "50", large_qty_confirmed=True)["ok"]


def test_total_uses_billing_price():
    c = Cart("R003", "D001")
    c.upsert("P001", 6, "REPLENISHMENT", "")
    c.upsert("P010", 6, "REPLENISHMENT", "")
    c.upsert("P013", 6, "CROSS_SELL", "")
    assert c.total == 3240


def test_order_is_idempotent_and_reserves_stock():
    r = repository.retailer("R003")
    before = inventory.available("D001", "P001")
    c = Cart("R003", "D001")
    c.upsert("P001", 6, "REPLENISHMENT", "")
    o1 = outcomes.create_order(call_id="T1", retailer=r, cart=c, language="Hindi",
                               confirmation_utterance="haan", affirmation="lexicon")
    o2 = outcomes.create_order(call_id="T1", retailer=r, cart=c, language="Hindi",
                               confirmation_utterance="haan", affirmation="lexicon")
    assert o1["ok"] and o2.get("duplicate")
    assert inventory.available("D001", "P001") == before - 6
    assert o1["order"]["confirmation"]["status"] == "CONFIRMED"
    assert o1["order"]["oms_ack"]["status"] == "RECEIVED"
