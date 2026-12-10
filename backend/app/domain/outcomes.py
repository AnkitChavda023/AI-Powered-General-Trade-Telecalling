from __future__ import annotations

import json
from typing import Any

from .. import config, db
from .cart import Cart
from .inventory import ReservationError, reserve


def _write_json(kind: str, name: str, payload: dict[str, Any]) -> None:
    folder = config.OUTPUTS_DIR / kind
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _order_payload(order_id: str, idem: str, call_id: str, retailer: dict[str, Any], cart: Cart, language: str,
                   utterance: str, affirmation: str, now: str) -> dict[str, Any]:
    summary = cart.summary()
    total = summary["total_value_inr"]
    flags = []
    if total > config.LARGE_ORDER_MULTIPLIER * float(retailer["Typical_Order_Value_INR"]):
        flags.append("LARGE_ORDER_VERIFY_BY_REP")
    lines = [{"sku_id": l["sku_id"], "product": l["product"], "pack_size": l["pack_size"],
              "qty_units": l["qty_units"], "selling_unit": l["selling_unit"], "unit_price": l["unit_price"],
              "line_value": l["line_value"], "origin": l["origin"]} for l in summary["lines"]]
    return {
        "order_id": order_id, "idempotency_key": idem, "source": "AI_TELECALL", "call_id": call_id,
        "retailer_id": retailer["Retailer_ID"], "retailer_name": retailer["Retailer_Name"],
        "distributor_id": cart.distributor_id, "created_at": now, "language": language, "currency": "INR",
        "lines": lines, "total_value": total, "price_basis": "DISTRIBUTOR_BILLING_PRICE",
        "confirmation": {"status": "CONFIRMED", "readback_cart_hash": cart.hash, "utterance": utterance,
                         "affirmation_check": affirmation, "confirmed_at": now},
        "stock_check": {"snapshot_date": config.BUSINESS_DATE.isoformat(), "all_lines_within_stock": True,
                        "reserved": True},
        "flags": flags,
    }


def create_order(*, call_id: str, retailer: dict[str, Any], cart: Cart, language: str,
                 confirmation_utterance: str, affirmation: str) -> dict[str, Any]:
    idem = f"{call_id}:{cart.hash}"
    now = db.now_iso()
    reservations = [(l.sku_id, l.qty_units) for l in cart.lines.values()]
    try:
        with db.transaction() as conn:
            existing = conn.execute("SELECT payload FROM orders WHERE idempotency_key = ?", (idem,)).fetchone()
            if existing:
                return {"ok": True, "duplicate": True, "order": json.loads(existing[0])}
            seq = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] + 1
            order_id = f"ORD-{config.BUSINESS_DATE:%Y%m%d}-{retailer['Retailer_ID']}-{seq:04d}"
            order = _order_payload(order_id, idem, call_id, retailer, cart, language, confirmation_utterance,
                                   affirmation, now)
            reserve(conn, cart.distributor_id, reservations)
            oms_ref = f"OMS-{cart.distributor_id}-{seq:05d}"
            order["oms_ack"] = {"oms_ref": oms_ref, "status": "RECEIVED", "received_at": now}
            payload = json.dumps(order, ensure_ascii=False)
            conn.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?)",
                         (order_id, idem, call_id, retailer["Retailer_ID"], cart.distributor_id,
                          order["total_value"], "CONFIRMED", now, payload))
            conn.execute("INSERT INTO oms_inbox VALUES (?,?,?,?,?)",
                         (oms_ref, order_id, cart.distributor_id, now, payload))
    except ReservationError as e:
        return {"ok": False, "error": "STOCK_CHANGED",
                "message": f"Stock changed during the call: {e.sku_id} now has only {e.available_units} units. "
                           "Tell the retailer, update the line and read back again.",
                "sku_id": e.sku_id, "available_units": e.available_units}
    _write_json("orders", order["order_id"], order)
    return {"ok": True, "order": order}


def add_callback(retailer_id: str, call_id: str, requested_time: str, reason: str, by: str = "RETAILER") -> dict:
    rid = db.execute("INSERT INTO callbacks (retailer_id, call_id, requested_time, reason, requested_by, status, "
                     "created_at) VALUES (?,?,?,?,?,'OPEN',?)",
                     (retailer_id, call_id, requested_time, reason, by, db.now_iso()))
    rec = {"id": rid, "retailer_id": retailer_id, "call_id": call_id, "requested_time": requested_time,
           "reason": reason, "requested_by": by, "status": "OPEN"}
    _write_json("callbacks", f"CB-{rid:04d}", rec)
    return rec


def close_callbacks(retailer_id: str) -> None:
    db.execute("UPDATE callbacks SET status = 'DONE' WHERE retailer_id = ? AND status = 'OPEN'", (retailer_id,))


def add_complaint(retailer_id: str, call_id: str, category: str, description: str, related: str,
                  severity: str) -> dict:
    cid = db.execute("INSERT INTO complaints (retailer_id, call_id, category, description, related_order_ref, "
                     "severity, status, created_at) VALUES (?,?,?,?,?,?,'OPEN',?)",
                     (retailer_id, call_id, category, description, related, severity, db.now_iso()))
    rec = {"id": cid, "retailer_id": retailer_id, "call_id": call_id, "category": category,
           "description": description, "related_order_ref": related, "severity": severity, "status": "OPEN"}
    _write_json("complaints", f"CMP-{cid:04d}", rec)
    return rec


def add_escalation(retailer_id: str, call_id: str, reason: str, priority: str, summary: str) -> dict:
    eid = db.execute("INSERT INTO escalations (retailer_id, call_id, reason, priority, summary, status, created_at) "
                     "VALUES (?,?,?,?,?,'OPEN',?)", (retailer_id, call_id, reason, priority, summary, db.now_iso()))
    rec = {"id": eid, "retailer_id": retailer_id, "call_id": call_id, "reason": reason, "priority": priority,
           "summary": summary, "status": "OPEN"}
    _write_json("escalations", f"ESC-{eid:04d}", rec)
    return rec


def set_dnc(retailer_id: str, call_id: str, reason: str) -> dict:
    db.execute("INSERT INTO dnc_updates (retailer_id, call_id, source, reason, created_at) VALUES (?,?,?,?,?)",
               (retailer_id, call_id, "RETAILER_REQUEST", reason, db.now_iso()))
    db.execute("UPDATE preferences SET Do_Not_Call_Flag = 'Yes' WHERE Retailer_ID = ?", (retailer_id,))
    return {"retailer_id": retailer_id, "dnc": True, "reason": reason}


def add_insight(retailer_id: str, call_id: str, category: str, text: str, competitor: str) -> dict:
    iid = db.execute("INSERT INTO insights (retailer_id, call_id, category, text, competitor, created_at) "
                     "VALUES (?,?,?,?,?,?)", (retailer_id, call_id, category, text, competitor, db.now_iso()))
    return {"id": iid, "retailer_id": retailer_id, "category": category, "text": text, "competitor": competitor}


def save_call(record: dict[str, Any]) -> None:
    db.execute(
        "INSERT OR REPLACE INTO calls (call_id, retailer_id, outcome_code, started_at, ended_at, duration_s, turns, "
        "language_switches, summary, order_id, usage, transcript, tool_log, scenario_id) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (record["call_id"], record["retailer_id"], record["outcome_code"], record["started_at"], record["ended_at"],
         record["duration_s"], record["turns"], record["language_switches"], record["summary"], record.get("order_id"),
         json.dumps(record["usage"]), json.dumps(record["transcript"], ensure_ascii=False),
         json.dumps(record["tool_log"], ensure_ascii=False), record.get("scenario_id")))
    _write_json("calls", record["call_id"], record)
