from __future__ import annotations

import asyncio
import copy
import json
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import anthropic
import openai

from .. import config
from .prompts import SYSTEM_PROMPT
from .session import CallSession
from .tools import TOOL_DEFS

OnText = Callable[[str], Awaitable[None]]
OnToolStart = Callable[[], Awaitable[None]]

FALLBACK_BETA = "server-side-fallback-2026-07-01"
GUIDANCE_HEADER = "[Call system note for this turn - not spoken by the retailer]"


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any] | None


@dataclass
class ToolResult:
    tool_call_id: str
    content: str
    is_error: bool


@dataclass
class LLMReply:
    text: str
    tool_calls: list[ToolCall]
    stop_reason: str
    usage: dict[str, int] = field(default_factory=dict)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self) -> None:
        self.model = config.AGENT_MODEL
        self.simulator_model = config.SIMULATOR_MODEL
        self.fallback_enabled = config.AGENT_REFUSAL_FALLBACK
        self.client = anthropic.AsyncAnthropic(timeout=anthropic.Timeout(30.0, connect=5.0), max_retries=2)
        self.system = [{"type": "text", "text": SYSTEM_PROMPT}]

    def add_user_turn(self, s: CallSession, text: str, guidance: str) -> None:
        s.messages.append({"role": "user", "content": text})
        s.messages.append({"role": "system", "content": guidance})

    def add_tool_results(self, s: CallSession, results: list[ToolResult]) -> None:
        blocks = []
        for r in results:
            block = {"type": "tool_result", "tool_use_id": r.tool_call_id, "content": r.content}
            if r.is_error:
                block["is_error"] = True
            blocks.append(block)
        s.messages.append({"role": "user", "content": blocks})

    async def reply(self, s: CallSession, on_text: OnText, on_tool_start: OnToolStart) -> LLMReply:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": config.AGENT_MAX_TOKENS,
            "system": self.system,
            "tools": TOOL_DEFS,
            "messages": s.messages,
            "output_config": {"effort": config.AGENT_EFFORT},
            "cache_control": {"type": "ephemeral"},
        }
        message = await self._stream(kwargs, on_text, on_tool_start)
        s.messages.append({"role": "assistant", "content": message.content})

        text_parts = []
        tool_calls = []
        for block in message.content:
            block_type = getattr(block, "type", "")
            if block_type == "text":
                text_parts.append(block.text)
            elif block_type == "tool_use":
                args = block.input if isinstance(block.input, dict) else None
                tool_calls.append(ToolCall(id=block.id, name=block.name, input=args))

        usage = message.usage
        return LLMReply(
            text="".join(text_parts).strip(),
            tool_calls=tool_calls,
            stop_reason=message.stop_reason or "end_turn",
            usage={
                "input_tokens": getattr(usage, "input_tokens", 0) or 0,
                "output_tokens": getattr(usage, "output_tokens", 0) or 0,
                "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", 0) or 0,
                "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", 0) or 0,
            },
        )

    async def _stream(self, kwargs: dict[str, Any], on_text: OnText, on_tool_start: OnToolStart) -> Any:
        use_fallback = self.fallback_enabled
        while True:
            try:
                if use_fallback:
                    manager = self.client.beta.messages.stream(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
                else:
                    manager = self.client.messages.stream(**kwargs)
                async with manager as stream:
                    async for event in stream:
                        if event.type == "text":
                            await on_text(event.text)
                        elif event.type == "content_block_start" and event.content_block.type == "tool_use":
                            await on_tool_start()
                    return await stream.get_final_message()
            except anthropic.BadRequestError:
                if not use_fallback:
                    raise
                self.fallback_enabled = False
                use_fallback = False

    async def simulate(self, system: str, history: list[dict[str, str]]) -> str:
        reply = await self.client.messages.create(
            model=self.simulator_model, max_tokens=2048, output_config={"effort": "low"},
            system=system, messages=history)
        return "".join(b.text for b in reply.content if b.type == "text").strip()


def _gemini_parameters(schema: dict[str, Any]) -> dict[str, Any] | None:
    if schema.get("type") == "object" and not schema.get("properties"):
        return None
    cleaned = copy.deepcopy(schema)
    _drop_unsupported(cleaned)
    return cleaned


def _drop_unsupported(node: Any) -> None:
    if isinstance(node, dict):
        node.pop("additionalProperties", None)
        for value in node.values():
            _drop_unsupported(value)
    elif isinstance(node, list):
        for value in node:
            _drop_unsupported(value)


def gemini_tools() -> list[dict[str, Any]]:
    tools = []
    for t in TOOL_DEFS:
        function: dict[str, Any] = {"name": t["name"], "description": t["description"]}
        parameters = _gemini_parameters(t["input_schema"])
        if parameters is not None:
            function["parameters"] = parameters
        tools.append({"type": "function", "function": function})
    return tools


STOP_REASONS = {"length": "max_tokens", "content_filter": "refusal"}
RATE_LIMIT_ATTEMPTS = 5


class RateLimiter:
    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self.calls: deque[float] = deque()
        self.lock = threading.Lock()

    def _reserve(self) -> float:
        with self.lock:
            now = time.monotonic()
            while self.calls and now - self.calls[0] >= 60:
                self.calls.popleft()
            if len(self.calls) < self.per_minute:
                self.calls.append(now)
                return 0.0
            return 60 - (now - self.calls[0]) + 0.5

    async def wait(self) -> None:
        if self.per_minute <= 0:
            return
        delay = self._reserve()
        while delay > 0:
            await asyncio.sleep(delay)
            delay = self._reserve()


def _error_text(error: Exception) -> str:
    return f"{error} {getattr(error, 'body', '')}"


def _retry_delay(error: Exception) -> float:
    text = _error_text(error)
    match = re.search(r"(?:retry|try again) in (?:(\d+)m)?([\d.]+)s", text)
    if match:
        minutes = int(match.group(1) or 0)
        return minutes * 60 + float(match.group(2)) + 1.0
    hint = re.search(r"retryDelay'?\"?: ?'?\"?([\d.]+)s", text)
    if hint:
        return float(hint.group(1)) + 1.0
    return 20.0


def _clean_spoken_text(text: str) -> str:
    without_markers = re.sub(r"\[[A-Z][A-Z _]{3,}\]", "", text)
    without_model_tokens = re.sub(r"<\|.*?(?:\|>|$)", "", without_markers)
    return without_model_tokens.strip()


class QuotaExhaustedError(RuntimeError):
    pass


def _is_daily_quota(error: Exception) -> bool:
    text = _error_text(error).lower()
    return bool(re.search(r"per ?day|\(tpd\)|\(rpd\)|daily", text))


def _is_bad_tool_call(error: Exception) -> bool:
    text = _error_text(error).lower()
    return "tool_use_failed" in text or "failed to call a function" in text


class ChatCompletionsProvider:
    def __init__(self, name: str, settings: dict[str, Any], client: Any = None) -> None:
        self.name = name
        self.settings = settings
        self.model = settings["model"]
        self.simulator_model = settings["simulator_model"]
        self.fixed_client = client
        self.notice: str | None = None
        self.clients: dict[int, Any] = {}
        self.limiters: dict[str, RateLimiter] = {}
        self.tools = gemini_tools()

    def _client(self) -> Any:
        if self.fixed_client is not None:
            return self.fixed_client
        loop_id = id(asyncio.get_running_loop())
        if loop_id not in self.clients:
            self.clients[loop_id] = openai.AsyncOpenAI(
                api_key=self.settings["api_key"], base_url=self.settings["base_url"], timeout=60.0, max_retries=2)
        return self.clients[loop_id]

    def _limiter(self, model: str) -> RateLimiter:
        if model not in self.limiters:
            self.limiters[model] = RateLimiter(self.settings["requests_per_minute"])
        return self.limiters[model]

    async def _create(self, kwargs: dict[str, Any]) -> Any:
        for attempt in range(RATE_LIMIT_ATTEMPTS):
            await self._limiter(kwargs["model"]).wait()
            try:
                return await self._client().chat.completions.create(**kwargs)
            except openai.RateLimitError as e:
                if _is_daily_quota(e):
                    fallback = self.settings.get("fallback_model") or ""
                    if fallback and kwargs["model"] == self.model and fallback != self.model:
                        self.notice = (f"{self.model} daily quota is used up, so the agent switched to {fallback}. "
                                       "Replies may be a little less polished.")
                        self.model = fallback
                        kwargs["model"] = fallback
                        continue
                    raise QuotaExhaustedError(
                        f"{self.name} daily free quota is used up. Try again later or switch LLM_PROVIDER.") from e
                if attempt == RATE_LIMIT_ATTEMPTS - 1:
                    raise
                await asyncio.sleep(_retry_delay(e))
            except openai.InternalServerError:
                if attempt == RATE_LIMIT_ATTEMPTS - 1:
                    raise
                await asyncio.sleep(3.0 * (attempt + 1))
            except openai.BadRequestError as e:
                if not _is_bad_tool_call(e) or attempt == RATE_LIMIT_ATTEMPTS - 1:
                    raise
        raise RuntimeError("unreachable")

    def add_user_turn(self, s: CallSession, text: str, guidance: str) -> None:
        for message in s.messages:
            content = message.get("content")
            if message.get("role") == "user" and isinstance(content, str) and GUIDANCE_HEADER in content:
                message["content"] = content.split(GUIDANCE_HEADER)[0].rstrip()
        s.messages.append({"role": "user", "content": f"{text}\n\n{GUIDANCE_HEADER}\n{guidance}"})

    def add_tool_results(self, s: CallSession, results: list[ToolResult]) -> None:
        for r in results:
            s.messages.append({"role": "tool", "tool_call_id": r.tool_call_id, "content": r.content})

    def _request(self, messages: list[dict[str, Any]], model: str, with_tools: bool) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"model": model, "messages": messages}
        if with_tools:
            kwargs["tools"] = self.tools
        if self.settings["reasoning_effort"]:
            kwargs["reasoning_effort"] = self.settings["reasoning_effort"]
        return kwargs

    async def reply(self, s: CallSession, on_text: OnText, on_tool_start: OnToolStart) -> LLMReply:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + s.messages
        response = await self._create(self._request(messages, self.model, True))
        choice = response.choices[0]
        message = choice.message

        dumped = message.model_dump(exclude_none=True)
        assistant = {"role": "assistant", "content": dumped.get("content") or ""}
        if dumped.get("tool_calls"):
            assistant["tool_calls"] = dumped["tool_calls"]
        if dumped.get("extra_content"):
            assistant["extra_content"] = dumped["extra_content"]
        s.messages.append(assistant)

        tool_calls = []
        for tc in message.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = None
            if not isinstance(args, dict):
                args = None
            tool_calls.append(ToolCall(id=tc.id, name=tc.function.name, input=args))

        if tool_calls:
            await on_tool_start()
            stop_reason = "tool_use"
        else:
            stop_reason = STOP_REASONS.get(choice.finish_reason or "", "end_turn")

        usage = response.usage
        cached = 0
        if usage and usage.prompt_tokens_details:
            cached = usage.prompt_tokens_details.cached_tokens or 0
        return LLMReply(
            text=_clean_spoken_text(message.content or ""),
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            usage={
                "input_tokens": (usage.prompt_tokens if usage else 0) - cached,
                "output_tokens": usage.completion_tokens if usage else 0,
                "cache_read_input_tokens": cached,
                "cache_creation_input_tokens": 0,
            },
        )

    async def simulate(self, system: str, history: list[dict[str, str]]) -> str:
        messages = [{"role": "system", "content": system}] + history
        response = await self._create(self._request(messages, self.simulator_model, False))
        return _clean_spoken_text(response.choices[0].message.content or "")


class GeminiProvider(ChatCompletionsProvider):
    def __init__(self, client: Any = None) -> None:
        super().__init__("gemini", config.CHAT_PROVIDERS["gemini"], client)


_provider: AnthropicProvider | ChatCompletionsProvider | None = None


def get_provider() -> AnthropicProvider | ChatCompletionsProvider:
    global _provider
    if _provider is None:
        name = config.LLM_PROVIDER
        if name in config.CHAT_PROVIDERS:
            _provider = ChatCompletionsProvider(name, config.CHAT_PROVIDERS[name])
        else:
            _provider = AnthropicProvider()
    return _provider
