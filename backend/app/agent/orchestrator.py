from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any, Awaitable, Callable

from .. import config
from ..domain import outcomes
from . import language as lang
from . import llm
from .prompts import call_context, turn_guidance
from .session import CallSession
from .tools import run_tool

Emit = Callable[[dict[str, Any]], Awaitable[None]]


def _filler_allowed(s: CallSession) -> bool:
    if s.user_turn_index == 0:
        return False
    return s.last_filler_turn < s.user_turn_index - 1


def _check_readback(s: CallSession, text: str) -> None:
    if not s.pending_readback_hash or s.pending_readback_hash != s.cart.hash:
        return
    t = text.translate(str.maketrans("०१२३४५६७८९", "0123456789")).replace(",", "")
    total = s.cart.total
    total_s = f"{total:.0f}" if abs(total - round(total)) < 1e-9 else f"{total:g}"
    ok = total_s in t and all(re.search(rf"(?<!\d){l.qty_units}(?!\d)", t) for l in s.cart.lines.values())
    if ok:
        s.readback_done, s.readback_hash = True, s.cart.hash
    else:
        s.guardrail("warn", "Read-back incomplete (total or a quantity missing in digits); confirmation stays locked")
    s.pending_readback_hash = None


def _check_amounts(s: CallSession, text: str) -> None:
    norm = text.translate(str.maketrans("०१२३४५६७८९", "0123456789")).replace(",", "")
    for m in re.finditer(r"(?:₹|rs\.?|rupaye|rupees|रुपये|रुपए)\s*(\d+(?:\.\d+)?)", norm, re.I):
        if float(m.group(1)) not in s.tool_values_inr:
            s.guardrail("warn", f"Amount ₹{m.group(1)} was not returned by any tool")
    if re.search(r"(\d+\s*%|discount|डिस्काउंट|छूट|chhoot|scheme|free\b|मुफ़्त)", norm, re.I) and re.search(
            r"(dunga|dungi|denge|de denge|milega|milegi|will give|i can give|मिलेगा|मिलेगी|दूंगी|देंगे)", norm, re.I):
        s.guardrail("warn", "Possible discount/scheme promise in reply - review")


async def run_turn(s: CallSession, emit: Emit, user_text: str | None, confidence: float | None = None,
                   source: str = "text") -> None:
    if s.ended:
        return
    low_conf = False
    lang_changed = False
    if user_text is None:
        text = call_context(s)
    else:
        s.user_turn_index += 1
        s.last_user_text = user_text
        s.last_user_confidence = confidence
        low_conf = confidence is not None and confidence < config.LOW_STT_CONFIDENCE
        if low_conf:
            s.low_confidence_streak += 1
        else:
            s.low_confidence_streak = 0
        detected = lang.detect_language(user_text, s.language_current, s.language_preferred)
        if detected != s.language_current:
            s.language_current = detected
            s.language_switches += 1
            lang_changed = True
        entry = {"role": "retailer", "text": user_text, "language": s.language_current, "confidence": confidence,
                 "source": source, "t": round(time.time() - s.started_at, 1)}
        s.transcript.append(entry)
        await emit({"type": "user_message", **entry})
        text = user_text

    provider = llm.get_provider()
    provider.add_user_turn(s, text, turn_guidance(s, low_conf, lang_changed))

    turn_id = f"t{s.user_turn_index}"
    locale = lang.LOCALES.get(s.language_current, "en-IN")
    spoken: list[str] = []
    filler_sent = False

    async def on_text(delta: str) -> None:
        await emit({"type": "agent_delta", "turn_id": turn_id, "text": delta})

    async def on_tool_start() -> None:
        nonlocal filler_sent
        if filler_sent or not _filler_allowed(s):
            return
        filler_sent = True
        s.last_filler_turn = s.user_turn_index
        await emit({"type": "filler", "text": lang.filler(s.language_current, s.user_turn_index),
                    "language": s.language_current, "locale": locale})

    try:
        for _round in range(config.MAX_TOOL_ROUNDS_PER_TURN):
            started = time.time()
            reply = await provider.reply(s, on_text, on_tool_start)
            s.add_usage(reply.usage, provider.model)
            notice = getattr(provider, "notice", None)
            if notice:
                provider.notice = None
                s.guardrail("warn", notice)
                await emit({"type": "notice", "message": notice})
            if reply.text:
                spoken.append(reply.text)
                await emit({"type": "agent_message", "turn_id": turn_id, "text": reply.text,
                            "language": s.language_current, "locale": locale,
                            "llm_ms": int((time.time() - started) * 1000)})
            if reply.stop_reason == "refusal":
                raise RuntimeError("model refusal")
            if reply.stop_reason == "max_tokens" and reply.tool_calls:
                raise RuntimeError("tool input truncated")
            if not reply.tool_calls or reply.stop_reason != "tool_use":
                break
            results = [await _execute_tool(s, emit, turn_id, call) for call in reply.tool_calls]
            provider.add_tool_results(s, results)
            await emit({"type": "call_state", "state": s.snapshot()})
    except Exception as e:
        await _graceful_failure(s, emit, f"{type(e).__name__}: {e}")
        return

    full = " ".join(spoken)
    if full:
        s.transcript.append({"role": "agent", "text": full, "language": s.language_current,
                             "t": round(time.time() - s.started_at, 1)})
        _check_readback(s, full)
        _check_amounts(s, full)
    if s.pending_end:
        await finish(s, emit, s.outcome_code or "NO_ORDER")
    else:
        await emit({"type": "call_state", "state": s.snapshot()})
        await emit({"type": "turn_complete", "turn_id": turn_id})


async def _execute_tool(s: CallSession, emit: Emit, turn_id: str, call: llm.ToolCall) -> llm.ToolResult:
    started = time.time()
    if call.input is None:
        result = {"ok": False, "error": "INVALID_ARGUMENTS", "message": "Tool arguments were not valid JSON. Retry."}
        args: dict[str, Any] = {}
    else:
        args = call.input
        try:
            result = await asyncio.to_thread(run_tool, s, call.name, args)
        except Exception as e:
            result = {"ok": False, "error": "TOOL_ERROR", "message": str(e)}
    ok = result.get("ok", True) is not False and result.get("status") != "not_found"
    log = {"turn": turn_id, "name": call.name, "input": args, "result": result, "ok": ok,
           "ms": int((time.time() - started) * 1000), "t": round(time.time() - s.started_at, 1)}
    s.tool_log.append(log)
    await emit({"type": "tool_call", **log})
    content = json.dumps(result, ensure_ascii=False, default=str)
    return llm.ToolResult(tool_call_id=call.id, content=content, is_error=result.get("ok") is False)


async def _graceful_failure(s: CallSession, emit: Emit, reason: str) -> None:
    s.guardrail("error", f"Agent failure: {reason}")
    text = lang.tech_failure(s.language_current)
    s.transcript.append({"role": "agent", "text": text, "language": s.language_current, "system": True})
    await emit({"type": "agent_message", "turn_id": "failure", "text": text, "language": s.language_current,
                "locale": lang.LOCALES.get(s.language_current, "en-IN")})
    if not s.order:
        rec = outcomes.add_callback(s.retailer_id, s.call_id, "next available slot", f"technical failure: {reason}",
                                    by="SYSTEM")
        s.records.append({"kind": "callback", "data": rec})
    await emit({"type": "error", "message": reason})
    await finish(s, emit, "ORDER_PLACED" if s.order else "TECH_FAILURE")


def build_summary(s: CallSession) -> str:
    parts = []
    if s.order:
        parts.append(f"Order {s.order['order_id']} ₹{s.order['total_value']:g} ({len(s.order['lines'])} lines)")
    elif s.cart.lines:
        parts.append(f"Draft order abandoned ({len(s.cart.lines)} lines, ₹{s.cart.total:g})")
    for r in s.records:
        k, d = r["kind"], r["data"]
        if k == "callback":
            parts.append(f"callback {d['requested_time']}")
        elif k == "complaint":
            parts.append(f"complaint {d['category']}")
        elif k == "escalation":
            parts.append(f"escalated ({d['reason']})")
        elif k == "dnc":
            parts.append("DNC set")
        elif k == "insight":
            parts.append(f"insight: {d['category']}")
    if s.cross_sell_sku:
        accepted = s.cart.lines.get(s.cross_sell_sku)
        parts.append(f"cross-sell {s.cross_sell_sku} {'accepted' if accepted else 'declined'}")
    if s.language_switches:
        parts.append(f"language switches: {s.language_switches}")
    return "; ".join(parts) or (s.end_summary or "No outcome recorded")


async def finish(s: CallSession, emit: Emit, outcome: str) -> None:
    if s.ended:
        return
    s.ended = True
    s.outcome_code = outcome
    summary = build_summary(s)
    record = {
        "call_id": s.call_id, "retailer_id": s.retailer_id, "outcome_code": outcome, "started_at": s.started_iso,
        "ended_at": outcomes.db.now_iso(), "duration_s": round(time.time() - s.started_at, 1),
        "turns": s.user_turn_index, "language_switches": s.language_switches, "summary": summary,
        "agent_summary": s.end_summary, "order_id": s.order["order_id"] if s.order else None,
        "usage": {**s.usage, "cost_inr": round(s.usage["cost_usd"] * config.USD_TO_INR, 2)},
        "transcript": s.transcript, "tool_log": s.tool_log, "scenario_id": s.scenario_id,
        "guardrail_events": s.guardrail_events,
    }
    await asyncio.to_thread(outcomes.save_call, record)
    await emit({"type": "call_state", "state": s.snapshot()})
    await emit({"type": "call_ended", "outcome_code": outcome, "summary": summary, "order": s.order})


async def hangup(s: CallSession, emit: Emit) -> None:
    if s.ended:
        return
    if s.cart.lines and not s.order:
        s.guardrail("info", "Retailer hung up before confirmation: draft order discarded (ABANDONED)")
    await finish(s, emit, s.outcome_code or ("ORDER_PLACED" if s.order else "HANGUP"))
