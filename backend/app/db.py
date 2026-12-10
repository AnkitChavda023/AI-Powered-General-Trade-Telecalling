from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

import pandas as pd

from . import config

SHEETS = {
    "Retailer_Master": "retailers",
    "Product_Master": "products",
    "Purchase_History": "purchase_history",
    "Distributor_Inventory": "inventory",
    "Retailer_Preferences": "preferences",
    "Call_Scenarios": "call_scenarios",
}

REQUIRED_COLUMNS = {
    "Retailer_Master": ["Retailer_ID", "Retailer_Name", "City", "Preferred_Language", "Distributor_ID"],
    "Product_Master": ["SKU_ID", "Brand", "Product_Name", "Pack_Size", "Distributor_Billing_Price_INR", "MOQ_Units"],
    "Purchase_History": ["Retailer_ID", "SKU_ID", "Last_Order_Quantity_Units", "Previous_Order_Quantity_Units",
                         "Average_Monthly_Quantity_Units", "Days_Since_Last_Order"],
    "Distributor_Inventory": ["Distributor_ID", "SKU_ID", "Available_Stock_Units", "Stock_Status", "Last_Updated"],
    "Retailer_Preferences": ["Retailer_ID", "Preferred_Calling_Window", "Preferred_Language", "Preferred_Brands",
                             "Purchase_Frequency_Days", "Typical_Order_Value_INR", "Cross_Sell_Opportunity",
                             "Do_Not_Call_Flag"],
}

OUTCOME_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE, call_id TEXT, retailer_id TEXT,
    distributor_id TEXT, total_value REAL, status TEXT, created_at TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS oms_inbox (
    oms_ref TEXT PRIMARY KEY, order_id TEXT UNIQUE, distributor_id TEXT, received_at TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS callbacks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, retailer_id TEXT, call_id TEXT, requested_time TEXT,
    reason TEXT, requested_by TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTOINCREMENT, retailer_id TEXT, call_id TEXT, category TEXT,
    description TEXT, related_order_ref TEXT, severity TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS escalations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, retailer_id TEXT, call_id TEXT, reason TEXT,
    priority TEXT, summary TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS dnc_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT, retailer_id TEXT, call_id TEXT, source TEXT,
    reason TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT, retailer_id TEXT, call_id TEXT, category TEXT,
    text TEXT, competitor TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS calls (
    call_id TEXT PRIMARY KEY, retailer_id TEXT, outcome_code TEXT, started_at TEXT, ended_at TEXT,
    duration_s REAL, turns INTEGER, language_switches INTEGER, summary TEXT, order_id TEXT,
    usage TEXT, transcript TEXT, tool_log TEXT, scenario_id TEXT);
"""


_wal_ready: set[str] = set()


def connect() -> sqlite3.Connection:
    config.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    path = str(config.DB_PATH)
    if path not in _wal_ready:
        conn.execute("PRAGMA journal_mode=WAL")
        _wal_ready.add(path)
    return conn


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def query(sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
    conn = connect()
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def query_one(sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: tuple | dict = ()) -> int:
    conn = connect()
    try:
        cur = conn.execute(sql, params)
        return cur.lastrowid or cur.rowcount
    finally:
        conn.close()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_workbook(reset_outcomes: bool = True) -> dict[str, Any]:
    if not config.DATA_XLSX.exists():
        raise FileNotFoundError(f"Workbook not found: {config.DATA_XLSX}")
    sheets = pd.read_excel(config.DATA_XLSX, sheet_name=None)
    report: dict[str, Any] = {"source": str(config.DATA_XLSX), "loaded_at": now_iso(),
                              "row_counts": {}, "issues": [], "notes": []}

    for sheet, cols in REQUIRED_COLUMNS.items():
        if sheet not in sheets:
            raise ValueError(f"Missing sheet: {sheet}")
        missing = [c for c in cols if c not in sheets[sheet].columns]
        if missing:
            raise ValueError(f"Sheet {sheet} missing columns {missing}")

    conn = connect()
    try:
        for sheet, table in SHEETS.items():
            df = sheets.get(sheet)
            if df is None:
                report["issues"].append(f"Sheet {sheet} not found")
                continue
            df = df.copy()
            for col in df.columns:
                if pd.api.types.is_datetime64_any_dtype(df[col]):
                    df[col] = df[col].dt.strftime("%Y-%m-%d")
            df.to_sql(table, conn, if_exists="replace", index=False)
            report["row_counts"][sheet] = len(df)
        conn.execute("CREATE INDEX IF NOT EXISTS ix_ph ON purchase_history(Retailer_ID, SKU_ID)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_inv ON inventory(Distributor_ID, SKU_ID)")
        if reset_outcomes:
            for t in ("orders", "oms_inbox", "callbacks", "complaints", "escalations", "dnc_updates",
                      "insights", "calls"):
                conn.execute(f"DROP TABLE IF EXISTS {t}")
        conn.executescript(OUTCOME_SCHEMA)
    finally:
        conn.close()

    report["issues"] += _quality_checks(sheets)
    report["notes"].append(f"Business date fixed at {config.BUSINESS_DATE.isoformat()} (matches Days_Since_Last_Order "
                           "and the inventory snapshot).")
    report["notes"].append("Retailer_Preferences is the source of truth for language, calling window and DNC.")
    (config.RUNTIME_DIR / "data_quality.json").write_text(json.dumps(report, indent=2))
    return report


def _quality_checks(s: dict[str, pd.DataFrame]) -> list[str]:
    issues: list[str] = []
    rm, pm, ph = s["Retailer_Master"], s["Product_Master"], s["Purchase_History"]
    inv, pref = s["Distributor_Inventory"], s["Retailer_Preferences"]

    bad_sku = set(ph.SKU_ID) - set(pm.SKU_ID)
    bad_ret = set(ph.Retailer_ID) - set(rm.Retailer_ID)
    if bad_sku or bad_ret:
        issues.append(f"Purchase_History references unknown SKUs {sorted(bad_sku)} / retailers {sorted(bad_ret)}")
    dist_skus = set(zip(inv.Distributor_ID, inv.SKU_ID))
    unmapped = [(r.Distributor_ID, sku) for r in rm.itertuples() for sku in pm.SKU_ID
                if (r.Distributor_ID, sku) not in dist_skus]
    if unmapped:
        issues.append(f"{len(unmapped)} retailer-distributor-SKU combinations have no inventory row")
    dups = ph.duplicated(["Retailer_ID", "SKU_ID"]).sum()
    if dups:
        issues.append(f"{dups} duplicate retailer-SKU rows in Purchase_History")

    merged = rm.merge(pref, on="Retailer_ID", suffixes=("_master", "_pref"))
    mismatch = merged[merged.Preferred_Language_master != merged.Preferred_Language_pref]
    if len(mismatch):
        issues.append(f"{len(mismatch)} retailers have different languages in Master vs Preferences "
                      "(Preferences used)")
    dnc = pref[pref.Do_Not_Call_Flag.str.strip().str.lower() == "yes"].Retailer_ID.tolist()
    issues.append(f"Do-not-call retailers excluded from calling: {', '.join(dnc)}")

    if len(inv) != 100:
        issues.append(f"Workbook README says 100 inventory rows; found {len(inv)} (10 distributors x 20 SKUs)")
    if "Call_Scenarios" in s and len(s["Call_Scenarios"]) != 20:
        issues.append(f"Brief mentions 20 scenarios; workbook has {len(s['Call_Scenarios'])}")
    status_mismatch = inv[((inv.Available_Stock_Units == 0) & (inv.Stock_Status != "Out of stock")) |
                          ((inv.Available_Stock_Units > 0) & (inv.Stock_Status == "Out of stock"))]
    if len(status_mismatch):
        issues.append(f"{len(status_mismatch)} inventory rows where Stock_Status disagrees with units")
    issues.append("No box/case/carton conversion in Product_Master: such units are always clarified, never converted")
    return issues


def ensure_loaded() -> None:
    if not config.DB_PATH.exists():
        load_workbook()
        return
    if not query("SELECT name FROM sqlite_master WHERE type='table' AND name='retailers'"):
        load_workbook()
    else:
        conn = connect()
        try:
            conn.executescript(OUTCOME_SCHEMA)
        finally:
            conn.close()
