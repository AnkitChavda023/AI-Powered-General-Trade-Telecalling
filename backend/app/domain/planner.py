from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .. import config, db, repository
from . import recommend


@dataclass
class PlanContext:
    max_order_value: float
    callbacks: dict[str, dict[str, Any]]
    open_escalations: set[str]
    called_today: set[str]
    history: dict[str, list[dict[str, Any]]]


def build_context(retailers: list[dict[str, Any]]) -> PlanContext:
    callbacks = {c["retailer_id"]: c for c in repository.pending_callbacks()}
    escalations = db.query("SELECT retailer_id FROM escalations WHERE status = 'OPEN'")
    calls = db.query("SELECT retailer_id FROM calls WHERE scenario_id IS NULL")
    return PlanContext(
        max_order_value=max((r["Typical_Order_Value_INR"] for r in retailers), default=1) or 1,
        callbacks=callbacks,
        open_escalations={e["retailer_id"] for e in escalations},
        called_today={c["retailer_id"] for c in calls},
        history=repository.all_history(),
    )


def _priority(days_since: int, frequency: int, order_value: float, max_value: float,
              has_cross_sell: bool, in_stock_share: float) -> float:
    w = config.PLANNER_WEIGHTS
    dueness = min(days_since / frequency, 2) / 2
    value = order_value / max_value
    cross_sell = 1 if has_cross_sell else 0
    return (w["dueness"] * dueness + w["value"] * value
            + w["cross_sell"] * cross_sell + w["stock"] * in_stock_share)


def _exclusion_reason(retailer_id: str, is_dnc: bool, has_due_items: bool, ctx: PlanContext) -> str | None:
    if is_dnc:
        return "Do-not-call flag"
    if retailer_id in ctx.open_escalations:
        return "Open escalation: human owns the next call"
    if not has_due_items:
        return "No due SKU in stock at mapped distributor"
    if retailer_id in ctx.called_today and retailer_id not in ctx.callbacks:
        return "Already called today"
    return None


def _status(callback: dict | None, exclusion: str | None, eligible: bool) -> str:
    if callback and exclusion is None:
        return "CALLBACK"
    if eligible:
        return "CALL"
    if exclusion:
        return "EXCLUDED"
    return "NOT_DUE"


def plan_row(r: dict[str, Any], ctx: PlanContext) -> dict[str, Any]:
    retailer_id = r["Retailer_ID"]
    history = ctx.history.get(retailer_id, [])
    frequency = int(r["Purchase_Frequency_Days"])
    days_since = min((h["Days_Since_Last_Order"] for h in history), default=0)
    due = days_since >= config.DUE_FACTOR * frequency

    reco = recommend.replenishment(retailer_id, retailer=r, rows=history)
    top_items = reco["items"]
    in_stock_share = len(reco["all_in_stock_ranked"]) / len(history) if history else 0
    cross_sell_tag = r.get("Cross_Sell_Opportunity") or config.NO_OPPORTUNITY_TAG
    has_cross_sell = cross_sell_tag != config.NO_OPPORTUNITY_TAG

    callback = ctx.callbacks.get(retailer_id)
    exclusion = _exclusion_reason(retailer_id, r["DNC"], bool(top_items), ctx)
    eligible = exclusion is None and (due or callback is not None)

    if callback:
        priority = 1.0
        window = callback["requested_time"]
    else:
        priority = _priority(days_since, frequency, r["Typical_Order_Value_INR"], ctx.max_order_value,
                             has_cross_sell, in_stock_share)
        window = r["Preferred_Calling_Window"]

    reasons = []
    if callback:
        reasons.append(f"callback requested for {callback['requested_time']}")
    reasons.append(f"last order {days_since}d ago vs {frequency}d cycle ({days_since / frequency:.1f}x)")
    if has_cross_sell:
        reasons.append(f"cross-sell: {cross_sell_tag}")

    return {
        "retailer_id": retailer_id,
        "retailer_name": r["Retailer_Name"],
        "city": r["City"],
        "language": r["Language"],
        "distributor_id": r["Distributor_ID"],
        "outlet_type": r["Outlet_Type"],
        "segment": r["Retailer_Segment"],
        "calling_window": window,
        "days_since_last_order": days_since,
        "purchase_frequency_days": frequency,
        "due": due,
        "priority": round(priority, 3),
        "eligible": eligible,
        "status": _status(callback, exclusion, eligible),
        "exclusion_reason": exclusion,
        "reasons": reasons,
        "dnc": r["DNC"],
        "top_skus": [f"{i['product']} {i['pack_size']}" for i in top_items],
        "typical_order_value_inr": r["Typical_Order_Value_INR"],
    }


def plan() -> list[dict[str, Any]]:
    retailers = repository.all_retailers()
    ctx = build_context(retailers)
    rows = [plan_row(r, ctx) for r in retailers]
    rows.sort(key=lambda x: (not x["eligible"], x["calling_window"], -x["priority"]))
    return rows


def plan_for(retailer: dict[str, Any]) -> dict[str, Any]:
    retailer_id = retailer["Retailer_ID"]
    ctx = build_context([retailer])
    ctx.history = {retailer_id: repository.history(retailer_id)}
    ctx.max_order_value = max(ctx.max_order_value, _global_max_order_value())
    return plan_row(retailer, ctx)


def _global_max_order_value() -> float:
    row = db.query_one("SELECT MAX(Typical_Order_Value_INR) AS m FROM preferences")
    return float(row["m"] or 1) if row else 1.0
