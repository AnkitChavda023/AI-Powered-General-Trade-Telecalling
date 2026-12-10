import asyncio

import httpx2
import openai
import pytest
from openai.types.chat import ChatCompletion

from app import config, db, repository
from app.agent import llm, orchestrator
from app.agent.session import new_session


class FakeProvider:
    model = "fake-model"

    def __init__(self, replies):
        self.replies = iter(replies)

    def add_user_turn(self, s, text, guidance):
        s.messages.append({"role": "user", "content": text, "guidance": guidance})

    def add_tool_results(self, s, results):
        s.messages.append({"role": "tool", "results": [r.tool_call_id for r in results]})

    async def reply(self, s, on_text, on_tool_start):
        reply = next(self.replies)
        for call in reply.tool_calls:
            if call.name == "confirm_order":
                call.input["cart_hash"] = s.cart.hash
        if reply.tool_calls:
            await on_tool_start()
        s.messages.append({"role": "assistant", "content": reply.text})
        return reply


def say(text):
    return llm.LLMReply(text=text, tool_calls=[], stop_reason="end_turn",
                        usage={"input_tokens": 10, "output_tokens": 5})


def use_tools(*calls):
    tool_calls = [llm.ToolCall(id=f"id{i}", name=name, input=args) for i, (name, args) in enumerate(calls)]
    return llm.LLMReply(text="", tool_calls=tool_calls, stop_reason="tool_use",
                        usage={"input_tokens": 10, "output_tokens": 5})


def run_turns(s, turns):
    events = []

    async def emit(ev):
        events.append(ev)

    async def run():
        for text in turns:
            confidence = None if text is None else 0.95
            await orchestrator.run_turn(s, emit, text, confidence)

    asyncio.run(run())
    return events


def test_orchestrator_full_order_flow(monkeypatch):
    s = new_session("R003")
    fake = FakeProvider([
        say("Namaste! Kya main Friends Provisions se baat kar rahi hoon?"),
        use_tools(("verify_identity", {"confirmed": True, "name_heard": "Friends Provisions"})),
        say("Dhanyavaad! Parachute 500 ml ke kitne bhejoon?"),
        use_tools(("upsert_order_line", {"sku_id": "P001", "qty_units": 10, "origin": "REPLENISHMENT",
                                         "retailer_words": "10", "large_qty_confirmed": False}),
                  ("get_order_summary", {})),
        say("Parachute 500 ml, 10 piece, total ₹1760. Confirm kar doon?"),
        use_tools(("confirm_order", {"cart_hash": "HASH"})),
        use_tools(("end_call", {"outcome": "ORDER_PLACED", "summary": "ok"})),
        say("Order ho gaya, dhanyavaad!"),
    ])
    monkeypatch.setattr(llm, "get_provider", lambda: fake)
    events = run_turns(s, [None, "haan ji, Friends Provisions", "Parachute 500 ml ke 10 bhej do",
                           "haan, confirm kar do"])

    assert s.order and s.order["lines"][0]["qty_units"] == 10
    assert s.ended and s.outcome_code == "ORDER_PLACED"
    assert any(e["type"] == "call_ended" for e in events)
    assert any(e["type"] == "filler" for e in events)
    assert "Stage: GREETING" in s.messages[0]["guidance"]
    saved = db.query_one("SELECT outcome_code, order_id FROM calls WHERE call_id = ?", (s.call_id,))
    assert saved["outcome_code"] == "ORDER_PLACED" and saved["order_id"] == s.order["order_id"]


def test_invalid_tool_arguments_are_reported_to_model(monkeypatch):
    s = new_session("R003")
    bad_call = llm.LLMReply(text="", tool_calls=[llm.ToolCall(id="x", name="verify_identity", input=None)],
                            stop_reason="tool_use", usage={})
    fake = FakeProvider([bad_call, say("Kya main Friends Provisions se baat kar rahi hoon?")])
    monkeypatch.setattr(llm, "get_provider", lambda: fake)
    events = run_turns(s, [None])
    tool_events = [e for e in events if e["type"] == "tool_call"]
    assert tool_events[0]["result"]["error"] == "INVALID_ARGUMENTS"
    assert not s.ended


def test_llm_failure_degrades_gracefully(monkeypatch):
    s = new_session("R003")

    class Broken(FakeProvider):
        async def reply(self, s, on_text, on_tool_start):
            raise RuntimeError("simulated outage")

    monkeypatch.setattr(llm, "get_provider", lambda: Broken([]))
    run_turns(s, [None])
    assert s.ended and s.outcome_code == "TECH_FAILURE"
    assert db.query("SELECT * FROM callbacks WHERE call_id = ?", (s.call_id,))


def test_gemini_tool_schemas_are_compatible():
    tools = {t["function"]["name"]: t["function"] for t in llm.gemini_tools()}
    assert len(tools) == 17
    assert "parameters" not in tools["get_order_summary"]
    assert "parameters" not in tools["get_retailer_brief"]
    assert "additionalProperties" not in str(tools)
    assert tools["upsert_order_line"]["parameters"]["required"] == [
        "sku_id", "qty_units", "origin", "retailer_words", "large_qty_confirmed"]


def completion(content, tool_calls=None, finish="stop"):
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return ChatCompletion.model_validate({
        "id": "c", "object": "chat.completion", "created": 0, "model": "gemini-test",
        "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
    })


class FakeGeminiClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []
        self.chat = self
        self.completions = self

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        return next(self.responses)


async def noop(*_):
    return None


def test_gemini_provider_round_trip():
    s = new_session("R003")
    tool_call = {
        "id": "call_1", "type": "function",
        "function": {"name": "verify_identity", "arguments": '{"confirmed": true, "name_heard": ""}'},
        "extra_content": {"google": {"thought_signature": "sig"}},
    }
    client = FakeGeminiClient([completion(None, [tool_call]), completion("Dhanyavaad!")])
    provider = llm.GeminiProvider(client=client)

    async def run():
        provider.add_user_turn(s, "haan ji", "[Stage: IDENTITY]")
        first = await provider.reply(s, noop, noop)
        provider.add_tool_results(s, [llm.ToolResult("call_1", '{"ok": true}', False)])
        second = await provider.reply(s, noop, noop)
        return first, second

    first, second = asyncio.run(run())
    assert first.stop_reason == "tool_use"
    assert first.tool_calls[0].input == {"confirmed": True, "name_heard": ""}
    assert second.text == "Dhanyavaad!" and second.stop_reason == "end_turn"
    sent = client.requests[1]["messages"]
    assert sent[0]["role"] == "system"
    assert [m["role"] for m in sent[1:]] == ["user", "assistant", "tool"]
    assert sent[2]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "sig"
    assert "[Stage: IDENTITY]" in sent[1]["content"]
    assert first.usage["input_tokens"] == 100


def test_gemini_bad_json_arguments_become_none():
    s = new_session("R003")
    bad = {"id": "c1", "type": "function", "function": {"name": "check_stock", "arguments": "{not json"}}
    provider = llm.GeminiProvider(client=FakeGeminiClient([completion(None, [bad], finish="tool_calls")]))
    reply = asyncio.run(provider.reply(s, noop, noop))
    assert reply.tool_calls[0].input is None


def test_gemini_simulator_returns_text():
    provider = llm.GeminiProvider(client=FakeGeminiClient([completion("haan ji, boliye")]))
    text = asyncio.run(provider.simulate("You are a shopkeeper.", [{"role": "user", "content": "Namaste"}]))
    assert text == "haan ji, boliye"


def test_groq_retry_delay_parses_minutes_and_seconds():
    assert llm._retry_delay(Exception("Please try again in 7.5s.")) == 8.5
    assert llm._retry_delay(Exception("Please try again in 2m10.5s.")) == 131.5
    assert llm._retry_delay(Exception("Please retry in 2.84s")) == pytest.approx(3.84)
    assert llm._retry_delay(Exception("nothing useful")) == 20.0


def test_groq_provider_uses_its_own_settings():
    provider = llm.ChatCompletionsProvider("groq", config.CHAT_PROVIDERS["groq"], client=FakeGeminiClient([]))
    assert provider.name == "groq"
    assert provider.model == "openai/gpt-oss-120b"
    assert provider.simulator_model == "openai/gpt-oss-20b"
    assert config.CHAT_PROVIDERS["groq"]["base_url"] == "https://api.groq.com/openai/v1"
    assert config.CHAT_PROVIDERS["groq"]["key_name"] == "GROQ_API_KEY"


def test_malformed_tool_call_is_retried():
    class Flaky(FakeGeminiClient):
        async def create(self, **kwargs):
            self.requests.append(kwargs)
            if len(self.requests) == 1:
                raise openai.BadRequestError(
                    "Failed to call a function", response=httpx2.Response(400, request=httpx2.Request("POST", "http://x")),
                    body={"error": {"code": "tool_use_failed"}})
            return next(self.responses)

    client = Flaky([completion("Namaste!")])
    provider = llm.ChatCompletionsProvider("groq", config.CHAT_PROVIDERS["groq"], client=client)
    s = new_session("R003")
    reply = asyncio.run(provider.reply(s, noop, noop))
    assert reply.text == "Namaste!" and len(client.requests) == 2


def test_bracketed_markers_are_not_spoken():
    spoken = "Dhanyavaad!" + chr(10) + chr(10) + "[CALL ENDED]"
    assert llm._clean_spoken_text(spoken) == "Dhanyavaad!"
    assert llm._clean_spoken_text("Total [Rs 1760] ok") == "Total [Rs 1760] ok"


def test_model_control_tokens_are_removed():
    assert llm._clean_spoken_text("both order karte hain. <|constrain|>parachute 500 ml") == "both order karte hain. parachute 500 ml"
    assert llm._clean_spoken_text("haan ji <|") == "haan ji"
