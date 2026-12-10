from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from typing import Any

from .. import config, db
from ..agent import llm, orchestrator
from ..agent.session import SESSIONS, CallSession, new_session
from .definitions import BY_ID, SCENARIOS, Scenario

RESULTS_PATH = config.RUNTIME_DIR / "scenario_results.json"
_state: dict[str, Any] = {"running": False, "current": None, "results": {}}
_lock = threading.Lock()

SIM_SYSTEM = """You are role-playing a retailer (shopkeeper) in India who has just received a phone call from \
Marico's AI sales assistant. Stay fully in character. Reply with ONLY what the shopkeeper says out loud: one or two \
short, natural sentences, no stage directions, no quotes. If the caller asks whether they are speaking to your shop \
(the shop named in your role), confirm it (unless your role says otherwise). When the call is clearly over (they said \
goodbye), reply exactly [HANGUP].

Your role in this call:
"""


def list_scenarios() -> list[dict[str, Any]]:
    res = results()["results"]
    return [{"id": s.id, "name": s.name, "retailer_id": s.retailer_id, "expected": s.expected,
             "checks": [c[0] for c in s.checks], "last_result": res.get(s.id)} for s in SCENARIOS]


def results() -> dict[str, Any]:
    if not _state["results"] and RESULTS_PATH.exists():
        _state["results"] = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    return {"running": _state["running"], "current": _state["current"], "results": _state["results"]}


def _snapshot() -> dict[str, list[dict[str, Any]]]:
    return {"inventory": db.query("SELECT Distributor_ID, SKU_ID, Available_Stock_Units, Stock_Status FROM inventory"),
            "preferences": db.query("SELECT Retailer_ID, Do_Not_Call_Flag FROM preferences")}


def _restore(snap: dict[str, list[dict[str, Any]]], call_id: str) -> None:
    with db.transaction() as conn:
        conn.executemany("UPDATE inventory SET Available_Stock_Units = ?, Stock_Status = ? "
                         "WHERE Distributor_ID = ? AND SKU_ID = ?",
                         [(r["Available_Stock_Units"], r["Stock_Status"], r["Distributor_ID"], r["SKU_ID"])
                          for r in snap["inventory"]])
        conn.executemany("UPDATE preferences SET Do_Not_Call_Flag = ? WHERE Retailer_ID = ?",
                         [(r["Do_Not_Call_Flag"], r["Retailer_ID"]) for r in snap["preferences"]])
        conn.execute("DELETE FROM dnc_updates WHERE call_id = ?", (call_id,))
        for table in ("callbacks", "escalations", "complaints"):
            conn.execute(f"UPDATE {table} SET status = 'SCENARIO' WHERE call_id = ?", (call_id,))


def _failure_reason(s: CallSession) -> str | None:
    if s.outcome_code != "TECH_FAILURE":
        return None
    for event in s.guardrail_events:
        if event["level"] == "error":
            return event["message"]
    return "technical failure"


async def _simulate(sc: Scenario) -> dict[str, Any]:
    snap = _snapshot()
    try:
        return await _simulate_inner(sc)
    finally:
        _restore(snap, _state.get("last_call_id") or "")


async def _simulate_inner(sc: Scenario) -> dict[str, Any]:
    provider = llm.get_provider()
    s: CallSession = new_session(sc.retailer_id, scenario_id=sc.id)
    _state["last_call_id"] = s.call_id
    events: list[dict[str, Any]] = []
    agent_said: list[str] = []

    async def emit(ev: dict[str, Any]) -> None:
        events.append(ev)
        if ev["type"] in ("agent_message", "filler"):
            agent_said.append(ev["text"])

    shop = f"Your shop on record: {s.retailer['Retailer_Name']}, {s.retailer['City']}.\n"
    system = SIM_SYSTEM + shop + sc.persona
    sim_messages: list[dict[str, str]] = []
    t0 = time.time()
    await orchestrator.run_turn(s, emit, None)
    for _ in range(sc.max_turns):
        if s.ended:
            break
        heard = " ".join(agent_said).strip() or "(silence)"
        agent_said.clear()
        sim_messages.append({"role": "user", "content": heard})
        text = await provider.simulate(system, sim_messages)
        if not text:
            text = await provider.simulate(system, sim_messages)
        sim_messages.append({"role": "assistant", "content": text or "[HANGUP]"})
        if not text or "[HANGUP]" in text:
            await orchestrator.hangup(s, emit)
            break
        confidence = 0.95
        if text.startswith("[MUMBLE]"):
            text = text.replace("[MUMBLE]", "").strip()
            confidence = 0.32
        await orchestrator.run_turn(s, emit, text, confidence, source="simulator")
    if not s.ended:
        await orchestrator.hangup(s, emit)

    checks = []
    for label, fn in sc.checks:
        try:
            ok, detail = fn(s)
        except Exception as e:
            ok, detail = False, f"check error: {e}"
        checks.append({"check": label, "passed": bool(ok), "detail": detail})
    SESSIONS.pop(s.call_id, None)
    return {"id": sc.id, "name": sc.name, "retailer_id": sc.retailer_id, "call_id": s.call_id,
            "passed": all(c["passed"] for c in checks), "checks": checks, "outcome": s.outcome_code,
            "error": _failure_reason(s), "turns": s.user_turn_index, "seconds": round(time.time() - t0, 1),
            "cost_inr": round(s.usage["cost_usd"] * config.USD_TO_INR, 2),
            "transcript": s.transcript, "guardrails": s.guardrail_events,
            "order": s.order}


async def run(ids: list[str] | None = None) -> dict[str, Any]:
    chosen = [BY_ID[i] for i in ids] if ids else SCENARIOS
    results()
    _state["running"] = True
    try:
        for index, sc in enumerate(chosen):
            if index > 0 and config.SCENARIO_PAUSE_SECONDS > 0:
                await asyncio.sleep(config.SCENARIO_PAUSE_SECONDS)
            _state["current"] = sc.id
            try:
                res = await _simulate(sc)
            except Exception as e:
                res = {"id": sc.id, "name": sc.name, "passed": False, "error": f"{type(e).__name__}: {e}", "checks": []}
            quota_gone = "daily free quota" in str(res.get("error") or "")
            with _lock:
                _state["results"][sc.id] = res
                RESULTS_PATH.write_text(json.dumps(_state["results"], indent=2, ensure_ascii=False, default=str),
                                        encoding="utf-8")
            if quota_gone:
                break
    finally:
        _state["running"], _state["current"] = False, None
    return _state["results"]


def start_background(ids: list[str]) -> dict[str, Any]:
    if _state["running"]:
        return {"started": False, "message": f"Already running ({_state['current']})"}
    def worker() -> None:
        asyncio.run(run(ids or None))

    threading.Thread(target=worker, daemon=True).start()
    return {"started": True, "ids": ids or [s.id for s in SCENARIOS]}


if __name__ == "__main__":
    db.ensure_loaded()
    out = asyncio.run(run(sys.argv[1:] or None))
    passed = sum(1 for r in out.values() if r.get("passed"))
    for r in out.values():
        mark = "PASS" if r.get("passed") else "FAIL"
        print(f"{mark}  {r['id']:5} {r['name']}  {r.get('error', '')}")
        for c in r.get("checks", []):
            print(f"        {'ok ' if c['passed'] else 'XX '} {c['check']}: {c['detail']}")
    print(f"\n{passed}/{len(out)} scenarios passed")
