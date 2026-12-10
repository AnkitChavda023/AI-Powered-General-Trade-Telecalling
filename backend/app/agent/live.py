from __future__ import annotations

import asyncio
import base64
import json
import time
from typing import Any

import websockets

from .. import config
from . import language as lang
from . import orchestrator
from .prompts import SYSTEM_PROMPT, call_context
from .session import CallSession
from .tools import TOOL_DEFS, run_tool

LIVE_URL = ("wss://generativelanguage.googleapis.com/ws/"
            "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent")

LIVE_RULES = """
THIS IS A LIVE SPOKEN CALL
- You are heard, not read. Keep each turn to one or two short sentences and then stop and listen.
- Never say tool names or describe what you are checking.
- Before suggesting any extra product, call get_recommendations with type cross_sell and offer only what it returns.
- Greet first, then wait. Do not call any tool until the retailer has answered you.
- When you read an order back, say every quantity and the total amount clearly.
- If the retailer interrupts, stop, listen and answer what they just said.
- You are Asha, a woman. Keep exactly the same female voice from the first word to the last, in every language. Never imitate the retailer's voice, pitch or accent, and never speak as the retailer.
- If you are not sure which product or number you heard, ask them to repeat it. Never add or change an order line from an unclear word.
- Talk only about this shop's Marico order: products, quantity, stock, price, delivery, complaints and call back. For anything else, say in one short sentence that you can only help with the order, then ask your order question.
- Speak plain sentences. Never produce lists, headings, long explanations or general knowledge.
"""

TRANSCRIPT_WAIT_SECONDS = 2.0
GOODBYE_WAIT_SECONDS = 12.0
MAX_TURN_CHARACTERS = 600
WRITTEN_STYLE_MARKS = ("**", "\n\n")


def off_script_at(text: str) -> int | None:
    marks = [text.find(mark) for mark in WRITTEN_STYLE_MARKS if mark in text]
    if len(text) > MAX_TURN_CHARACTERS:
        marks.append(MAX_TURN_CHARACTERS)
    return min(marks) if marks else None


def _to_live_schema(schema: dict[str, Any]) -> dict[str, Any]:
    converted: dict[str, Any] = {"type": schema["type"].upper()}
    if "description" in schema:
        converted["description"] = schema["description"]
    if "enum" in schema:
        converted["enum"] = schema["enum"]
    if schema.get("properties"):
        converted["properties"] = {k: _to_live_schema(v) for k, v in schema["properties"].items()}
        converted["required"] = schema.get("required", [])
    return converted


def live_tools() -> list[dict[str, Any]]:
    declarations = []
    for tool in TOOL_DEFS:
        declaration = {"name": tool["name"], "description": tool["description"]}
        if tool["input_schema"].get("properties"):
            declaration["parameters"] = _to_live_schema(tool["input_schema"])
        declarations.append(declaration)
    return [{"functionDeclarations": declarations}]


def setup_message(s: CallSession) -> dict[str, Any]:
    instruction = f"{SYSTEM_PROMPT}\n{LIVE_RULES}\n{call_context(s)}"
    return {"setup": {
        "model": f"models/{config.GEMINI_LIVE_MODEL}",
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": config.GEMINI_LIVE_VOICE}}},
        },
        "systemInstruction": {"parts": [{"text": instruction}]},
        "tools": live_tools(),
        "inputAudioTranscription": {},
        "outputAudioTranscription": {},
    }}


class LiveCall:
    def __init__(self, s: CallSession, emit: orchestrator.Emit) -> None:
        self.s = s
        self.emit = emit
        self.upstream: Any = None
        self.heard = ""
        self.said = ""
        self.interrupted = False
        self.muted = False
        self.turn = 0
        self.tool_tasks: set[asyncio.Task] = set()
        self.goodbye_task: asyncio.Task | None = None

    async def send(self, message: dict[str, Any]) -> None:
        await self.upstream.send(json.dumps(message))

    async def send_audio(self, pcm: bytes) -> None:
        data = base64.b64encode(pcm).decode("ascii")
        await self.send({"realtimeInput": {"audio": {"data": data, "mimeType": "audio/pcm;rate=16000"}}})

    async def send_text(self, text: str) -> None:
        self._hear(text)
        await self._flush_heard("text")
        await self.send({"realtimeInput": {"text": text}})

    def _hear(self, chunk: str) -> None:
        if not self.heard:
            self.s.user_turn_index += 1
        self.heard += chunk
        self.s.last_user_text = self.heard.strip()
        self.s.last_user_confidence = None

    async def _flush_heard(self, source: str = "voice") -> None:
        text = self.heard.strip()
        self.heard = ""
        if not text:
            return
        s = self.s
        detected = lang.detect_language(text, s.language_current, s.language_preferred)
        if detected != s.language_current:
            s.language_current = detected
            s.language_switches += 1
        entry = {"role": "retailer", "text": text, "language": s.language_current, "confidence": None,
                 "source": source, "t": round(time.time() - s.started_at, 1)}
        s.transcript.append(entry)
        await self.emit({"type": "user_message", **entry})

    async def _finish_turn(self) -> None:
        text = self.said.strip()
        self.said = ""
        s = self.s
        if text:
            locale = lang.LOCALES.get(s.language_current, "en-IN")
            s.transcript.append({"role": "agent", "text": text, "language": s.language_current,
                                 "t": round(time.time() - s.started_at, 1)})
            await self.emit({"type": "agent_message", "turn_id": f"live{self.turn}", "text": text,
                             "language": s.language_current, "locale": locale})
            if not self.interrupted:
                orchestrator._check_readback(s, text)
            orchestrator._check_amounts(s, text)
            s.usage["llm_requests"] += 1
        self.turn += 1
        self.interrupted = False
        self.muted = False
        if s.pending_end and text:
            await self._end_call()
        else:
            await self.emit({"type": "call_state", "state": s.snapshot()})

    async def _run_tools(self, calls: list[dict[str, Any]]) -> None:
        responses = []
        for call in calls:
            name = call["name"]
            if name == "confirm_order":
                await self._wait_for_reply()
            started = time.time()
            args = call.get("args") or {}
            try:
                result = await asyncio.to_thread(run_tool, self.s, name, args)
            except Exception as e:
                result = {"ok": False, "error": "TOOL_ERROR", "message": str(e)}
            ok = result.get("ok", True) is not False and result.get("status") != "not_found"
            log = {"turn": f"live{self.turn}", "name": name, "input": args, "result": result, "ok": ok,
                   "ms": int((time.time() - started) * 1000), "t": round(time.time() - self.s.started_at, 1)}
            self.s.tool_log.append(log)
            await self.emit({"type": "tool_call", **log})
            safe = json.loads(json.dumps(result, ensure_ascii=False, default=str))
            responses.append({"id": call["id"], "name": name, "response": safe})
        await self.send({"toolResponse": {"functionResponses": responses}})
        await self.emit({"type": "call_state", "state": self.s.snapshot()})
        if self.s.pending_end and self.goodbye_task is None:
            self.goodbye_task = asyncio.create_task(self._end_if_silent())

    async def _wait_for_reply(self) -> None:
        deadline = time.time() + TRANSCRIPT_WAIT_SECONDS
        while not self.s.last_user_text and time.time() < deadline:
            await asyncio.sleep(0.1)

    async def _end_if_silent(self) -> None:
        await asyncio.sleep(GOODBYE_WAIT_SECONDS)
        await self._end_call()

    async def _end_call(self) -> None:
        await orchestrator.finish(self.s, self.emit, self.s.outcome_code or "NO_ORDER")

    def _count(self, usage: dict[str, Any]) -> None:
        tokens = {"out_TEXT": usage.get("thoughtsTokenCount", 0)}
        for direction, field in (("in", "promptTokensDetails"), ("out", "responseTokensDetails")):
            for row in usage.get(field, []):
                key = f"{direction}_{row.get('modality')}"
                tokens[key] = tokens.get(key, 0) + row.get("tokenCount", 0)
        for key, count in tokens.items():
            self.s.usage["input_tokens" if key.startswith("in") else "output_tokens"] += count
            self.s.usage["cost_usd"] += count * config.LIVE_PRICING.get(key, 0.0) / 1_000_000

    async def handle(self, message: dict[str, Any]) -> None:
        if "usageMetadata" in message:
            self._count(message["usageMetadata"])
        if "toolCall" in message:
            await self._flush_heard()
            task = asyncio.create_task(self._run_tools(message["toolCall"].get("functionCalls", [])))
            self.tool_tasks.add(task)
            task.add_done_callback(self.tool_tasks.discard)
            return
        content = message.get("serverContent")
        if not content:
            return
        heard = content.get("inputTranscription", {}).get("text")
        if heard:
            self._hear(heard)
            await self.emit({"type": "user_partial", "text": self.heard.strip()})
        if content.get("interrupted"):
            self.interrupted = True
            await self.emit({"type": "interrupted"})
        for part in content.get("modelTurn", {}).get("parts", []):
            if "inlineData" in part and not self.muted:
                await self.emit({"type": "audio", "data": part["inlineData"]["data"]})
        said = content.get("outputTranscription", {}).get("text")
        if said and not self.muted:
            await self._flush_heard()
            await self._speak(said)
        if content.get("turnComplete"):
            await self._finish_turn()

    async def _speak(self, chunk: str) -> None:
        cut = off_script_at(self.said + chunk)
        if cut is None:
            self.said += chunk
            await self.emit({"type": "agent_delta", "turn_id": f"live{self.turn}", "text": chunk})
            return
        self.said = (self.said + chunk)[:cut]
        self.muted = True
        self.s.guardrail("warn", "Off-topic reply was cut off")
        await self.emit({"type": "interrupted"})
        await self._finish_turn()
        self.muted = True

    async def receive(self) -> None:
        async for raw in self.upstream:
            await self.handle(json.loads(raw))
            if self.s.ended:
                return

    async def __aenter__(self) -> "LiveCall":
        headers = {"x-goog-api-key": config.CHAT_PROVIDERS["gemini"]["api_key"]}
        self.upstream = await websockets.connect(LIVE_URL, additional_headers=headers, max_size=20_000_000)
        await self.send(setup_message(self.s))
        await asyncio.wait_for(self.upstream.recv(), 20)
        await self.send({"realtimeInput": {"text": "[CALL CONNECTED] Say only your short greeting and ask if this is the store. Then stop and wait."}})
        return self

    async def __aexit__(self, *args: Any) -> None:
        for task in [*self.tool_tasks, self.goodbye_task]:
            if task:
                task.cancel()
        await self.upstream.close()
