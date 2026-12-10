from __future__ import annotations

import math
from statistics import median
from typing import Any, Callable

from .. import config, db, repository
from . import inventory


def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def suggested_qty(h: dict[str, Any], frequency_days: int, available: int) -> int:
    last, prev, avg = h["Last_Order_Quantity_Units"], h["Previous_Order_Quantity_Units"], h["Average_Monthly_Quantity_Units"]
    cycle_need = avg * frequency_days / 30
    base = _round_half_up(0.5 * last + 0.5 * cycle_need)
    cap = math.ceil(config.QTY_CAP_MULTIPLIER * max(last, prev, avg))
    moq = int(h.get("MOQ_Units") or 1)
    if available <= 0:
        return 0
    return max(moq, min(base, cap, available))


def replenishment(retailer_id: str, top_n: int | None = None, retailer: dict[str, Any] | None = None,
                  rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    r = retailer or repository.retailer(retailer_id)
    if not r:
        return {"items": [], "all_in_stock_ranked": [], "out_of_stock_due": []}
    freq = int(r["Purchase_Frequency_Days"])
    prefs = {b.lower() for b in r["Preferred_Brands_List"]}
    if rows is None:
        rows = repository.history(retailer_id)
    values = [h["Average_Monthly_Quantity_Units"] * h["Distributor_Billing_Price_INR"] for h in rows]
    max_value = max(values, default=1) or 1

    items, oos = [], []
    for h in rows:
        due_ratio = h["Days_Since_Last_Order"] / freq
        value = h["Average_Monthly_Quantity_Units"] * h["Distributor_Billing_Price_INR"]
        brand_pref = h["Brand"].lower() in prefs
        w = config.SKU_WEIGHTS
        score = (w["dueness"] * min(due_ratio, 2) / 2 + w["value"] * value / max_value
                 + w["brand"] * (1 if brand_pref else 0))
        available = int(h["Available_Stock_Units"] or 0)
        item = {
            "sku_id": h["SKU_ID"], "product": h["Product_Name"], "pack_size": h["Pack_Size"], "brand": h["Brand"],
            "last_order_qty": h["Last_Order_Quantity_Units"], "previous_order_qty": h["Previous_Order_Quantity_Units"],
            "avg_monthly_qty": h["Average_Monthly_Quantity_Units"], "days_since_last_order": h["Days_Since_Last_Order"],
            "due_ratio": round(due_ratio, 2), "preferred_brand": brand_pref, "score": round(score, 3),
            "available_units": available, "stock_status": inventory.status_for(available),
            "billing_price_inr": h["Distributor_Billing_Price_INR"],
            "suggested_qty": suggested_qty(h, freq, available),
            "reason": (f"last bought {h['Days_Since_Last_Order']} days ago (cycle {freq} days, {due_ratio:.1f}x); "
                       f"usual {h['Last_Order_Quantity_Units']}-{h['Previous_Order_Quantity_Units']} units"
                       + ("; preferred brand" if brand_pref else "")),
        }
        (items if available > 0 else oos).append(item)
    items.sort(key=lambda x: -x["score"])
    oos.sort(key=lambda x: -x["score"])
    return {"items": items[: top_n or config.TOP_N_REPLENISH], "all_in_stock_ranked": items,
            "out_of_stock_due": oos}


def _peer_popularity(retailer_id: str) -> dict[str, list[int]]:
    peers = repository.peers(retailer_id)
    if not peers:
        return {}
    marks = ",".join("?" * len(peers))
    rows = db.query(f"SELECT SKU_ID, Average_Monthly_Quantity_Units AS a FROM purchase_history "
                    f"WHERE Retailer_ID IN ({marks})", tuple(peers))
    pop: dict[str, list[int]] = {}
    for row in rows:
        pop.setdefault(row["SKU_ID"], []).append(int(row["a"]))
    return pop


def _monthly_qty(hist: dict[str, dict[str, Any]], sku_id: str) -> int:
    if sku_id in hist:
        return hist[sku_id]["Average_Monthly_Quantity_Units"]
    return -1


def _trial_qty(sku_id: str, pop: dict[str, list[int]], available: int) -> int:
    peer_med = median(pop[sku_id]) if pop.get(sku_id) else 3
    return max(1, min(int(peer_med), config.CROSS_SELL_TRIAL_CAP, available))


CROSS_SELL_RULES: dict[str, dict[str, Any]] = {
    "Parachute 200 ml to 500 ml trade-up": {
        "kind": "UPSELL", "candidates": ["P001"], "requires_any": ["P002"], "mode": "new",
        "pitch": "Parachute 500 ml costs shoppers ~16% less per ml (MRP Rs 0.44/ml vs Rs 0.525/ml for 200 ml); "
                 "good trade-up for regular 200 ml buyers."},
    "Saffola Gold replenishment": {
        "kind": "REPLENISH_CROSS_SELL", "candidates": ["P006", "P007"], "requires_any": [], "mode": "history",
        "pitch": "Saffola Gold sells regularly in this store and is due."},
    "Livon / Set Wet personal care cross-sell": {
        "kind": "CROSS_SELL", "candidates": ["P012", "P013", "P014", "P015"], "requires_any": [], "mode": "new",
        "pitch": "Similar stores in this segment stock this personal-care item; small trial quantity."},
    "Saffola Oats cross-sell": {
        "kind": "CROSS_SELL", "candidates": ["P011", "P009", "P010"], "requires_any": [], "mode": "new",
        "pitch": "Healthy-breakfast demand; Masala Oats is a low-cost trial (Rs 16 billing per sachet)."},
}


def _rule_candidate(rule: dict[str, Any], hist: dict[str, dict[str, Any]], pop: dict[str, list[int]],
                    exclude: set[str], stock_of: Callable[[str], int]) -> dict[str, Any] | None:
    if rule["requires_any"] and not any(s in hist or s in exclude for s in rule["requires_any"]):
        return None
    if rule["mode"] == "history":
        skus = [sku for sku in rule["candidates"] if sku in hist]
        skus.sort(key=lambda sku: -hist[sku]["Average_Monthly_Quantity_Units"])
    else:
        skus = [sku for sku in rule["candidates"] if sku not in hist]
        skus.sort(key=lambda sku: -len(pop.get(sku, [])))
    for sku in skus:
        if sku in exclude:
            continue
        units = stock_of(sku)
        if units <= 0:
            continue
        if sku in hist:
            qty = min(hist[sku]["Last_Order_Quantity_Units"], units)
        else:
            qty = _trial_qty(sku, pop, units)
        return _cand(repository.product(sku), qty, units, rule["kind"], rule["pitch"])
    return None


def _peer_candidate(r: dict[str, Any], hist: dict[str, dict[str, Any]], pop: dict[str, list[int]],
                    exclude: set[str], stock_of: Callable[[str], int]) -> dict[str, Any] | None:
    ranked = [sku for sku in pop if sku not in hist and sku not in exclude]
    ranked.sort(key=lambda sku: (-len(pop[sku]), sku))
    for sku in ranked:
        units = stock_of(sku)
        if units <= 0:
            continue
        pitch = (f"{len(pop[sku])} similar stores ({r['Outlet_Type']}, {r['Retailer_Segment']}) "
                 "buy this; this store does not yet.")
        return _cand(repository.product(sku), _trial_qty(sku, pop, units), units, "PEER_CROSS_SELL", pitch)
    return None


def cross_sell(retailer_id: str, exclude_skus: set[str] | None = None) -> dict[str, Any]:
    r = repository.retailer(retailer_id)
    if not r:
        return {"candidate": None, "reason": "unknown retailer"}
    exclude = set(exclude_skus or ())
    hist = repository.history_by_sku(retailer_id)
    pop = _peer_popularity(retailer_id)
    tag = r.get("Cross_Sell_Opportunity") or config.NO_OPPORTUNITY_TAG
    distributor_id = r["Distributor_ID"]
    skipped: list[str] = []

    def stock_of(sku: str) -> int:
        units = inventory.available(distributor_id, sku)
        if units <= 0:
            skipped.append(f"{sku} out of stock at {distributor_id}")
        return units

    candidate = None
    rule = CROSS_SELL_RULES.get(tag)
    if rule:
        candidate = _rule_candidate(rule, hist, pop, exclude, stock_of)
    if candidate is None:
        candidate = _peer_candidate(r, hist, pop, exclude, stock_of)

    if candidate is None:
        return {"candidate": None, "tag": tag, "reason": "nothing relevant in stock", "skipped": skipped}
    return {"candidate": candidate, "tag": tag, "skipped": skipped}


def _cand(p: dict[str, Any], qty: int, units: int, kind: str, pitch: str) -> dict[str, Any]:
    return {"sku_id": p["SKU_ID"], "product": p["Product_Name"], "pack_size": p["Pack_Size"], "kind": kind,
            "suggested_trial_qty": qty, "available_units": units,
            "billing_price_inr": p["Distributor_Billing_Price_INR"], "mrp_inr": p["MRP_INR"], "pitch": pitch}


def alternatives(retailer_id: str, sku_id: str, limit: int = 2) -> list[dict[str, Any]]:
    r = repository.retailer(retailer_id)
    target = repository.product(sku_id)
    if not r or not target:
        return []
    hist = repository.history_by_sku(retailer_id)
    out = []
    for p in repository.products().values():
        if p["SKU_ID"] == sku_id or p["Category"] != target["Category"]:
            continue
        units = inventory.available(r["Distributor_ID"], p["SKU_ID"])
        if units <= 0:
            continue
        rank = (0 if p["Brand"] == target["Brand"] else 1, 0 if p["SKU_ID"] in hist else 1,
                abs(p["Distributor_Billing_Price_INR"] - target["Distributor_Billing_Price_INR"]))
        out.append((rank, {"sku_id": p["SKU_ID"], "product": p["Product_Name"], "pack_size": p["Pack_Size"],
                           "available_units": units, "billing_price_inr": p["Distributor_Billing_Price_INR"],
                           "in_purchase_history": p["SKU_ID"] in hist}))
    return [o for _, o in sorted(out, key=lambda x: x[0])[:limit]]
