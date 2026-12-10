from __future__ import annotations

from functools import lru_cache
from typing import Any

from . import config, db


def _flag(v: Any) -> bool:
    return str(v).strip().lower() == "yes"


@lru_cache(maxsize=1)
def products() -> dict[str, dict[str, Any]]:
    return {p["SKU_ID"]: p for p in db.query("SELECT * FROM products ORDER BY SKU_ID")}


def product(sku_id: str) -> dict[str, Any] | None:
    return products().get(sku_id)


def clear_caches() -> None:
    products.cache_clear()


RETAILER_SQL = """SELECT r.*, p.Preferred_Calling_Window, p.Preferred_Language AS Pref_Language,
                  p.Preferred_Brands, p.Purchase_Frequency_Days, p.Typical_Order_Value_INR,
                  p.Cross_Sell_Opportunity, p.Do_Not_Call_Flag
           FROM retailers r LEFT JOIN preferences p USING (Retailer_ID)"""

HISTORY_SQL = """SELECT h.*, p.Brand, p.Product_Name, p.Pack_Size, p.Category, p.MRP_INR,
                  p.Distributor_Billing_Price_INR, p.Selling_Unit, p.MOQ_Units,
                  i.Available_Stock_Units, i.Stock_Status, i.Last_Updated
           FROM purchase_history h
           JOIN products p USING (SKU_ID)
           JOIN retailers r USING (Retailer_ID)
           LEFT JOIN inventory i ON i.Distributor_ID = r.Distributor_ID AND i.SKU_ID = h.SKU_ID"""


def _shape_retailer(row: dict[str, Any], dnc_ids: set[str]) -> dict[str, Any]:
    row["Language"] = row.get("Pref_Language") or row["Preferred_Language"]
    row["DNC"] = _flag(row.get("Do_Not_Call_Flag")) or row["Retailer_ID"] in dnc_ids
    brands = str(row.get("Preferred_Brands") or "").split(",")
    row["Preferred_Brands_List"] = [b.strip() for b in brands if b.strip()]
    return row


def _dnc_ids(retailer_id: str | None = None) -> set[str]:
    if retailer_id:
        rows = db.query("SELECT retailer_id FROM dnc_updates WHERE retailer_id = ?", (retailer_id,))
    else:
        rows = db.query("SELECT retailer_id FROM dnc_updates")
    return {r["retailer_id"] for r in rows}


def retailer(retailer_id: str) -> dict[str, Any] | None:
    row = db.query_one(RETAILER_SQL + " WHERE r.Retailer_ID = ?", (retailer_id,))
    if not row:
        return None
    return _shape_retailer(row, _dnc_ids(retailer_id))


def all_retailers() -> list[dict[str, Any]]:
    rows = db.query(RETAILER_SQL + " ORDER BY r.Retailer_ID")
    dnc_ids = _dnc_ids()
    return [_shape_retailer(row, dnc_ids) for row in rows]


def history(retailer_id: str) -> list[dict[str, Any]]:
    return db.query(HISTORY_SQL + " WHERE h.Retailer_ID = ? ORDER BY h.SKU_ID", (retailer_id,))


def all_history() -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in db.query(HISTORY_SQL + " ORDER BY h.Retailer_ID, h.SKU_ID"):
        grouped.setdefault(row["Retailer_ID"], []).append(row)
    return grouped


def history_by_sku(retailer_id: str) -> dict[str, dict[str, Any]]:
    return {h["SKU_ID"]: h for h in history(retailer_id)}


def peers(retailer_id: str) -> list[str]:
    r = retailer(retailer_id)
    if not r:
        return []
    rows = db.query("SELECT Retailer_ID FROM retailers WHERE Outlet_Type = ? AND Retailer_Segment = ? "
                    "AND Retailer_ID != ?", (r["Outlet_Type"], r["Retailer_Segment"], retailer_id))
    return [x["Retailer_ID"] for x in rows]


def pending_callbacks(retailer_id: str | None = None) -> list[dict[str, Any]]:
    if retailer_id:
        return db.query("SELECT * FROM callbacks WHERE status = 'OPEN' AND retailer_id = ?", (retailer_id,))
    return db.query("SELECT * FROM callbacks WHERE status = 'OPEN'")


def open_complaints(retailer_id: str) -> list[dict[str, Any]]:
    return db.query("SELECT * FROM complaints WHERE status = 'OPEN' AND retailer_id = ?", (retailer_id,))


def last_order(retailer_id: str) -> dict[str, Any] | None:
    return db.query_one("SELECT order_id, total_value, created_at FROM orders WHERE retailer_id = ? "
                        "ORDER BY created_at DESC LIMIT 1", (retailer_id,))


def low_stock_threshold() -> int:
    return config.LOW_STOCK_THRESHOLD
