from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from typing import Any

from .. import config, repository
from . import inventory


@dataclass
class Line:
    sku_id: str
    product: str
    pack_size: str
    selling_unit: str
    qty_units: int
    unit_price: float
    line_value: float
    origin: str
    source_utterance: str


@dataclass
class Cart:
    retailer_id: str
    distributor_id: str
    lines: dict[str, Line] = field(default_factory=dict)
    version: int = 0

    @property
    def hash(self) -> str:
        key = "|".join(f"{s}:{l.qty_units}" for s, l in sorted(self.lines.items()))
        return hashlib.sha256(key.encode()).hexdigest()[:8]

    @property
    def total(self) -> float:
        return round(sum(l.line_value for l in self.lines.values()), 2)

    def upsert(self, sku_id: str, qty_units: int, origin: str, source_utterance: str,
               large_qty_confirmed: bool = False) -> dict[str, Any]:
        product = repository.product(sku_id)
        if not product:
            return _err("UNKNOWN_SKU", f"{sku_id} is not in the catalogue. Use search_products first.")
        if not isinstance(qty_units, int) or isinstance(qty_units, bool) or qty_units <= 0:
            return _err("QTY_NOT_POSITIVE_INTEGER", "Quantity must be a whole number of units, at least 1.")
        moq = int(product["MOQ_Units"] or 1)
        if qty_units < moq:
            return _err("BELOW_MOQ", f"Minimum order is {moq} units.")
        stock = inventory.stock(self.distributor_id, sku_id)
        if stock["available_units"] <= 0:
            return _err("OUT_OF_STOCK", f"{product['Product_Name']} {product['Pack_Size']} is out of stock at the "
                        "distributor. Do not add it; offer one in-stock alternative (get_alternatives).",
                        available_units=0)
        if qty_units > stock["available_units"]:
            return _err("EXCEEDS_STOCK", f"Only {stock['available_units']} units available. Tell the retailer and "
                        "ask if they want that many instead.", available_units=stock["available_units"])
        hist = repository.history_by_sku(self.retailer_id).get(sku_id)
        usual = max(hist["Last_Order_Quantity_Units"], hist["Previous_Order_Quantity_Units"],
                    hist["Average_Monthly_Quantity_Units"]) if hist else config.CROSS_SELL_TRIAL_CAP
        if qty_units > config.LARGE_LINE_MULTIPLIER * usual and not large_qty_confirmed:
            return _err("NEEDS_LARGE_QTY_CONFIRMATION",
                        f"{qty_units} is much more than this retailer's usual ~{usual}. Repeat the number back "
                        "(could be a mis-hearing, e.g. 15 vs 50) and call again with large_qty_confirmed=true.")

        price = float(product["Distributor_Billing_Price_INR"])
        replaced = self.lines.get(sku_id)
        self.lines[sku_id] = Line(
            sku_id=sku_id, product=product["Product_Name"], pack_size=product["Pack_Size"],
            selling_unit=product["Selling_Unit"], qty_units=qty_units, unit_price=price,
            line_value=round(price * qty_units, 2),
            origin=replaced.origin if replaced and origin == "REPLENISHMENT" else origin,
            source_utterance=source_utterance,
        )
        self.version += 1
        return {"ok": True, "action": "replaced" if replaced else "added",
                "previous_qty": replaced.qty_units if replaced else None,
                "line": asdict(self.lines[sku_id]),
                "stock_after_this_order": stock["available_units"] - qty_units,
                "low_stock": stock["status"] == "Low stock",
                "cart": self.summary()}

    def remove(self, sku_id: str) -> dict[str, Any]:
        if sku_id not in self.lines:
            return _err("NOT_IN_CART", f"{sku_id} is not in the order.")
        del self.lines[sku_id]
        self.version += 1
        return {"ok": True, "removed": sku_id, "cart": self.summary()}

    def summary(self) -> dict[str, Any]:
        return {
            "lines": [asdict(l) for l in self.lines.values()],
            "line_count": len(self.lines),
            "total_value_inr": self.total,
            "price_basis": "DISTRIBUTOR_BILLING_PRICE",
            "cart_version": self.version,
            "cart_hash": self.hash,
        }


def _err(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "error": code, "message": message, **extra}
