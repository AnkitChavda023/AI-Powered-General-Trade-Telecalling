from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .. import config, db, repository, voice
from ..agent import live, orchestrator
from ..agent.session import SESSIONS, new_session
from ..domain import catalog, planner, recommend
from ..scenarios import runner as scenario_runner


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.ensure_loaded()
    yield


app = FastAPI(title="Marico AI Telecaller", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "llm_provider": config.LLM_PROVIDER, "llm_configured": config.llm_configured(),
            "live_available": bool(config.CHAT_PROVIDERS["gemini"]["api_key"]), "key_name": config.key_name(),
            "agent_model": config.active_model(), "agent_effort": config.AGENT_EFFORT, "business_date": config.BUSINESS_DATE.isoformat(),
            "speech": "browser (Web Speech API)", "data_file": config.DATA_XLSX.name}


@app.get("/api/tts")
async def text_to_speech(text: str, language: str = "Hindi", pace: str = "natural") -> Response:
    if not text.strip() or len(text) > voice.MAX_TEXT_CHARS:
        raise HTTPException(400, "Text is empty or too long")
    try:
        audio = await voice.synthesize(text, language, pace)
    except Exception as e:
        raise HTTPException(502, f"Voice service unavailable: {type(e).__name__}") from e
    if not audio:
        raise HTTPException(422, "Nothing to speak")
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/data-quality")
def data_quality() -> dict[str, Any]:
    p = config.RUNTIME_DIR / "data_quality.json"
    return json.loads(p.read_text()) if p.exists() else db.load_workbook(reset_outcomes=False)


@app.post("/api/admin/reset")
def reset() -> dict[str, Any]:
    SESSIONS.clear()
    report = db.load_workbook(reset_outcomes=True)
    repository.clear_caches()
    return report


@app.get("/api/retailers")
def retailers() -> list[dict[str, Any]]:
    plan = {p["retailer_id"]: p for p in planner.plan()}
    out = []
    for r in repository.all_retailers():
        p = plan[r["Retailer_ID"]]
        out.append({"retailer_id": r["Retailer_ID"], "name": r["Retailer_Name"], "city": r["City"],
                    "language": r["Language"], "distributor_id": r["Distributor_ID"], "outlet_type": r["Outlet_Type"],
                    "dnc": r["DNC"], "due": p["due"], "eligible": p["eligible"], "status": p["status"],
                    "priority": p["priority"], "calling_window": p["calling_window"]})
    return out


@app.get("/api/retailers/{retailer_id}")
def retailer_detail(retailer_id: str) -> dict[str, Any]:
    r = repository.retailer(retailer_id)
    if not r:
        raise HTTPException(404, "Unknown retailer")
    rows = repository.history(retailer_id)
    reco = recommend.replenishment(retailer_id, retailer=r, rows=rows)
    return {
        "profile": {k: r[k] for k in ("Retailer_ID", "Retailer_Name", "City", "State", "Language", "Outlet_Type",
                                      "Retailer_Segment", "Distributor_ID", "Preferred_Calling_Window",
                                      "Preferred_Brands", "Purchase_Frequency_Days", "Typical_Order_Value_INR",
                                      "Cross_Sell_Opportunity", "DNC", "Synthetic_Contact_ID")},
        "recommendations": reco["items"], "out_of_stock_due": reco["out_of_stock_due"],
        "cross_sell": recommend.cross_sell(retailer_id, {i["sku_id"] for i in reco["items"]}),
        "history": [{k: h[k] for k in ("SKU_ID", "Product_Name", "Pack_Size", "Last_Order_Quantity_Units",
                                       "Previous_Order_Quantity_Units", "Average_Monthly_Quantity_Units",
                                       "Days_Since_Last_Order", "Available_Stock_Units", "Stock_Status")}
                    for h in rows],
        "plan": planner.plan_for(r),
    }


@app.get("/api/plan")
def plan() -> list[dict[str, Any]]:
    return planner.plan()


@app.get("/api/products")
def products() -> list[dict[str, Any]]:
    return list(repository.products().values())


@app.get("/api/resolve")
def resolve(q: str, retailer_id: str | None = None) -> dict[str, Any]:
    r = repository.retailer(retailer_id) if retailer_id else None
    return catalog.resolve(q, retailer_id, r["Distributor_ID"] if r else None)


class StartCall(BaseModel):
    retailer_id: str
    allow_not_due: bool = True


@app.post("/api/calls")
def start_call(body: StartCall) -> dict[str, Any]:
    r = repository.retailer(body.retailer_id)
    if not r:
        raise HTTPException(404, "Unknown retailer")
    if r["DNC"]:
        raise HTTPException(403, f"{r['Retailer_Name']} is on the do-not-call list. The dialer refuses this call.")
    if not config.llm_configured():
        raise HTTPException(503, config.missing_key_message())
    s = new_session(body.retailer_id)
    return {"call_id": s.call_id, "retailer_id": s.retailer_id, "language": s.language_current,
            "locale": orchestrator.lang.LOCALES.get(s.language_current, "en-IN")}


@app.get("/api/calls/{call_id}")
def call_detail(call_id: str) -> dict[str, Any]:
    s = SESSIONS.get(call_id)
    if s:
        return {"state": s.snapshot(), "transcript": s.transcript, "tool_log": s.tool_log}
    row = db.query_one("SELECT * FROM calls WHERE call_id = ?", (call_id,))
    if not row:
        raise HTTPException(404, "Unknown call")
    for k in ("usage", "transcript", "tool_log"):
        row[k] = json.loads(row[k] or "null")
    return row


def _confidence(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@app.websocket("/ws/calls/{call_id}")
async def call_socket(ws: WebSocket, call_id: str) -> None:
    await ws.accept()
    s = SESSIONS.get(call_id)
    if not s:
        await ws.send_json({"type": "error", "message": "Unknown call"})
        await ws.close()
        return
    lock = asyncio.Lock()
    client_gone = False

    async def emit(ev: dict[str, Any]) -> None:
        if client_gone:
            return
        try:
            await ws.send_text(json.dumps(ev, ensure_ascii=False, default=str))
        except Exception:
            pass

    try:
        await emit({"type": "call_state", "state": s.snapshot()})
        async with lock:
            if not s.messages:
                await orchestrator.run_turn(s, emit, None)
        while not s.ended:
            msg = await ws.receive_json()
            kind = msg.get("type")
            if kind == "user_utterance":
                text = str(msg.get("text") or "").strip()
                if text:
                    async with lock:
                        await orchestrator.run_turn(s, emit, text, _confidence(msg.get("confidence")),
                                                    str(msg.get("source", "text")))
            elif kind == "hangup":
                await orchestrator.hangup(s, emit)
    except (WebSocketDisconnect, RuntimeError):
        client_gone = True
    finally:
        SESSIONS.pop(call_id, None)
        await orchestrator.hangup(s, emit)


async def _forward_browser(ws: WebSocket, call: live.LiveCall) -> None:
    while not call.s.ended:
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            return
        if message.get("bytes"):
            await call.send_audio(message["bytes"])
            continue
        data = json.loads(message.get("text") or "{}")
        if data.get("type") == "hangup":
            return
        text = str(data.get("text") or "").strip()
        if data.get("type") == "user_utterance" and text:
            await call.send_text(text)


@app.websocket("/ws/live/{call_id}")
async def live_socket(ws: WebSocket, call_id: str) -> None:
    await ws.accept()
    s = SESSIONS.get(call_id)
    if not s:
        await ws.send_json({"type": "error", "message": "Unknown call"})
        await ws.close()
        return

    async def emit(ev: dict[str, Any]) -> None:
        try:
            await ws.send_text(json.dumps(ev, ensure_ascii=False, default=str))
        except Exception:
            pass

    try:
        await emit({"type": "call_state", "state": s.snapshot()})
        async with live.LiveCall(s, emit) as call:
            tasks = [asyncio.create_task(call.receive()), asyncio.create_task(_forward_browser(ws, call))]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                task.result()
            if not s.ended and tasks[0] in done:
                await emit({"type": "error", "message": "Live connection closed by Google."})
    except Exception as e:
        await emit({"type": "error", "message": f"Live mode failed: {type(e).__name__}: {str(e)[:200]}"})
    finally:
        SESSIONS.pop(call_id, None)
        await orchestrator.hangup(s, emit)


@app.get("/api/outcomes")
def outcomes_view(include_scenarios: bool = False) -> dict[str, Any]:
    live = ""
    if not include_scenarios:
        live = " WHERE call_id NOT IN (SELECT call_id FROM calls WHERE scenario_id IS NOT NULL)"

    def rows(table: str, order: str) -> list[dict[str, Any]]:
        return db.query(f"SELECT * FROM {table}{live} ORDER BY {order} DESC")

    orders = [json.loads(o["payload"]) for o in rows("orders", "created_at")]
    calls = db.query("SELECT call_id, retailer_id, outcome_code, started_at, duration_s, turns, language_switches, "
                     "summary, order_id, usage, scenario_id FROM calls"
                     + ("" if include_scenarios else " WHERE scenario_id IS NULL") + " ORDER BY started_at DESC")
    for c in calls:
        c["usage"] = json.loads(c["usage"] or "{}")
    with_order = sum(1 for c in calls if c["order_id"])
    total_value = sum(o["total_value"] for o in orders)
    lines = sum(len(o["lines"]) for o in orders)
    xsell_lines = sum(1 for o in orders for l in o["lines"] if l["origin"] == "CROSS_SELL")
    cost_inr = sum(c["usage"].get("cost_inr", 0) for c in calls)
    escalations, callbacks = rows("escalations", "id"), rows("callbacks", "id")
    return {
        "kpis": {
            "calls": len(calls), "orders": len(orders),
            "conversion_pct": round(100 * with_order / len(calls), 1) if calls else 0,
            "order_value_inr": total_value, "aov_inr": round(total_value / len(orders), 0) if orders else 0,
            "lines_per_order": round(lines / len(orders), 2) if orders else 0,
            "cross_sell_lines": xsell_lines, "escalations": len(escalations), "callbacks": len(callbacks),
            "llm_cost_inr": round(cost_inr, 2),
            "llm_cost_per_order_inr": round(cost_inr / len(orders), 2) if orders else 0,
        },
        "orders": orders, "calls": calls, "callbacks": callbacks,
        "complaints": rows("complaints", "id"), "escalations": escalations,
        "dnc_updates": rows("dnc_updates", "id"), "insights": rows("insights", "id"),
    }


@app.get("/api/scenarios")
def scenarios() -> list[dict[str, Any]]:
    return scenario_runner.list_scenarios()


class RunScenarios(BaseModel):
    ids: list[str] = []


@app.post("/api/scenarios/run")
async def run_scenarios(body: RunScenarios) -> dict[str, Any]:
    if not config.llm_configured():
        raise HTTPException(503, config.missing_key_message())
    return scenario_runner.start_background(body.ids)


@app.get("/api/scenarios/results")
def scenario_results() -> dict[str, Any]:
    return scenario_runner.results()
