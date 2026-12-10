from __future__ import annotations

from datetime import date
from typing import Any

from .. import config, db


def status_for(units: int) -> str:
    if units <= 0:
        return "Out of stock"
    if units <= config.LOW_STOCK_THRESHOLD:
        return "Low stock"
    return "Available"


def stock(distributor_id: str, sku_id: str) -> dict[str, Any]:
    row = db.query_one("SELECT Available_Stock_Units, Last_Updated FROM inventory "
                       "WHERE Distributor_ID = ? AND SKU_ID = ?", (distributor_id, sku_id))
    if row is None:
        return {"sku_id": sku_id, "distributor_id": distributor_id, "available_units": 0,
                "status": "Not stocked", "snapshot_date": None, "snapshot_age_days": None}
    units = int(row["Available_Stock_Units"])
    snap = row["Last_Updated"]
    age = (config.BUSINESS_DATE - date.fromisoformat(str(snap)[:10])).days if snap else None
    return {"sku_id": sku_id, "distributor_id": distributor_id, "available_units": units,
            "status": status_for(units), "snapshot_date": snap, "snapshot_age_days": age}


def available(distributor_id: str, sku_id: str) -> int:
    return stock(distributor_id, sku_id)["available_units"]


class ReservationError(Exception):
    def __init__(self, sku_id: str, available_units: int):
        super().__init__(f"{sku_id}: only {available_units} available")
        self.sku_id = sku_id
        self.available_units = available_units


def reserve(conn, distributor_id: str, lines: list[tuple[str, int]]) -> None:
    for sku_id, qty in lines:
        cur = conn.execute(
            "UPDATE inventory SET Available_Stock_Units = Available_Stock_Units - ? "
            "WHERE Distributor_ID = ? AND SKU_ID = ? AND Available_Stock_Units >= ?",
            (qty, distributor_id, sku_id, qty))
        if cur.rowcount != 1:
            row = conn.execute("SELECT Available_Stock_Units FROM inventory WHERE Distributor_ID = ? AND SKU_ID = ?",
                               (distributor_id, sku_id)).fetchone()
            raise ReservationError(sku_id, int(row[0]) if row else 0)
        units = conn.execute("SELECT Available_Stock_Units FROM inventory WHERE Distributor_ID = ? AND SKU_ID = ?",
                             (distributor_id, sku_id)).fetchone()[0]
        conn.execute("UPDATE inventory SET Stock_Status = ? WHERE Distributor_ID = ? AND SKU_ID = ?",
                     (status_for(int(units)), distributor_id, sku_id))
