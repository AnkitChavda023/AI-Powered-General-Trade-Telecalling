import asyncio
import time
from types import SimpleNamespace

import anthropic
import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

from app import db, repository
from app.agent import language, llm, orchestrator
from app.agent.session import SESSIONS, new_session
from app.agent.tools import run_tool, validate_args
from app.api.main import app
from app.domain import catalog, inventory, outcomes, planner, quantity, recommend
from app.domain.cart import Cart


def verified(retailer_id="R003"):
    s = new_session(retailer_id)
    run_tool(s, "verify_identity", {"confirmed": True, "name_heard": ""})
    return s


def test_string_false_does_not_verify_a_wrong_person():
    s = new_session("R027")
    run_tool(s, "verify_identity", {"confirmed": "false", "name_heard": "Shiv Medical"})
    assert s.identity_failed and not s.identity_verified
    assert run_tool(s, "get_retailer_brief", {})["error"] == "WRONG_PERSON"


def test_string_true_verifies():
    s = new_session("R003")
    run_tool(s, "verify_identity", {"confirmed": "true"})
    assert s.identity_verified


def test_tool_arguments_are_coerced():
    s = verified()
    assert run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": "10", "origin": "REPLENISHMENT"})["ok"]
    assert run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 12.0, "origin": "REPLENISHMENT"})["ok"]
    assert s.cart.lines["P001"].qty_units == 12


def test_missing_and_invalid_arguments_are_reported_not_crashed():
    s = verified()
    missing = run_tool(s, "check_stock", {})
    assert missing["error"] == "INVALID_ARGUMENTS" and "sku_id" in missing["message"]
    bad_enum = run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 5, "origin": "WHATEVER"})
    assert bad_enum["error"] == "INVALID_ARGUMENTS"
    bad_int = run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": "many", "origin": "REPLENISHMENT"})
    assert bad_int["error"] == "INVALID_ARGUMENTS"


def test_large_quantity_confirmation_cannot_be_bypassed_with_a_string():
    s = verified()
    result = run_tool(s, "upsert_order_line", {"sku_id": "P001", "qty_units": 99, "origin": "REPLENISHMENT",
                                               "large_qty_confirmed": "false"})
    assert result["error"] == "NEEDS_LARGE_QTY_CONFIRMATION"


def test_optional_arguments_get_defaults():
    clean, problem = validate_args("verify_identity", {"confirmed": True})
    assert problem is None and clean == {"confirmed": True, "name_heard": ""}


@pytest.mark.parametrize("spoken", ["bhej do", "kar do", "भेज दो", "de do"])
def test_give_word_do_is_not_the_number_two(spoken):
    result = quantity.normalise(spoken, "P001", "R003")
    assert result["status"] == "needs_clarification"


def test_do_still_means_two_when_it_is_a_number():
    assert quantity.normalise("do piece bhej do", "P001", "R003")["qty_units"] == 2
    assert quantity.normalise("do darjan", "P001", "R003")["qty_units"] == 24


@pytest.mark.parametrize("text", ["10 kar do", "haan 15 kar do", "ok 20"])
def test_reply_containing_a_number_is_not_a_clear_yes(text):
    assert language.is_affirmative(text) is None


def test_plain_yes_still_confirms():
    assert language.is_affirmative("haan kar do") is True
    assert language.is_affirmative("nahi 15") is False


def test_ten_litre_saffola_gold_is_ambiguous_not_not_found():
    result = catalog.resolve("Saffola Gold 10 litre", "R023", "D003")
    assert result["status"] == "ambiguous"
    assert {c["sku_id"] for c in result["candidates"]} == {"P006", "P007"}
    assert "normalise_quantity" in result["note"]


def test_devanagari_product_names_resolve():
    assert catalog.resolve("पैराशूट 500 मिली", "R003", "D001")["match"]["sku_id"] == "P001"
    assert catalog.resolve("सैफोला गोल्ड 5 लीटर", "R023", "D003")["match"]["sku_id"] == "P007"


def test_unknown_brand_is_still_not_found():
    assert catalog.resolve("Fortune sunflower oil", "R003", "D001")["status"] == "not_found"


def test_cross_sell_is_never_misleading_for_any_retailer():
    for retailer in repository.all_retailers():
        retailer_id = retailer["Retailer_ID"]
        hist = repository.history_by_sku(retailer_id)
        candidate = recommend.cross_sell(retailer_id)["candidate"]
        assert candidate is not None, retailer_id
        assert inventory.available(retailer["Distributor_ID"], candidate["sku_id"]) > 0
        if candidate["kind"] == "REPLENISH_CROSS_SELL":
            assert candidate["sku_id"] in hist
        else:
            assert candidate["sku_id"] not in hist
        if candidate["kind"] == "UPSELL":
            assert "P002" in hist and "P001" not in hist


def test_plan_for_matches_the_full_plan():
    full = {row["retailer_id"]: row for row in planner.plan()}
    for retailer_id in ("R003", "R004", "R059", "R001"):
        assert planner.plan_for(repository.retailer(retailer_id)) == full[retailer_id]


def test_bulk_repository_matches_single_lookups():
    bulk = {r["Retailer_ID"]: r for r in repository.all_retailers()}
    for retailer_id in ("R001", "R050", "R100"):
        assert bulk[retailer_id] == repository.retailer(retailer_id)
    all_history = repository.all_history()
    assert all_history["R003"] == repository.history("R003")


def test_planning_is_fast():
    started = time.time()
    planner.plan()
    assert time.time() - started < 2.0


def test_due_retailer_count_on_fresh_data():
    assert sum(row["eligible"] for row in planner.plan()) == 31


def test_order_ids_are_unique_and_idempotent():
    retailer = repository.retailer("R003")
    ids = []
    for call_id in ("A1", "A2", "A3"):
        cart = Cart("R003", "D001")
        cart.upsert("P001", 2, "REPLENISHMENT", "")
        result = outcomes.create_order(call_id=call_id, retailer=retailer, cart=cart, language="Hindi",
                                       confirmation_utterance="haan", affirmation="lexicon")
        assert result["ok"]
        ids.append(result["order"]["order_id"])
    assert len(set(ids)) == 3
    repeat = outcomes.create_order(call_id="A1", retailer=retailer, cart=cart, language="Hindi",
                                   confirmation_utterance="haan", affirmation="lexicon")
    assert repeat["ok"]
    count = db.query_one("SELECT COUNT(*) AS n FROM orders")["n"]
    assert count == 3


def test_order_is_rejected_when_stock_is_gone():
    retailer = repository.retailer("R003")
    cart = Cart("R003", "D001")
    cart.upsert("P009", 10, "REPLENISHMENT", "")
    db.execute("UPDATE inventory SET Available_Stock_Units = 3 WHERE Distributor_ID = 'D001' AND SKU_ID = 'P009'")
    result = outcomes.create_order(call_id="B1", retailer=retailer, cart=cart, language="Hindi",
                                   confirmation_utterance="haan", affirmation="lexicon")
    assert result["error"] == "STOCK_CHANGED" and result["available_units"] == 3
    assert db.query_one("SELECT COUNT(*) AS n FROM orders")["n"] == 0


def make_rate_limit_error(message):
    response = httpx2.Response(429, request=httpx2.Request("POST", "http://x"))
    return openai.RateLimitError(message, response=response, body=None)


def test_daily_quota_fails_fast_instead_of_waiting():
    class Client:
        def __init__(self):
            self.chat = self
            self.completions = self
            self.calls = 0

        async def create(self, **kwargs):
            self.calls += 1
            raise make_rate_limit_error("Rate limit reached on tokens per day (TPD): Limit 200000. Try again in 50s")

    client = Client()
    settings = {**llm.config.CHAT_PROVIDERS["groq"], "fallback_model": ""}
    provider = llm.ChatCompletionsProvider("groq", settings, client=client)
    started = time.time()
    with pytest.raises(llm.QuotaExhaustedError):
        asyncio.run(provider.simulate("system", [{"role": "user", "content": "hi"}]))
    assert client.calls == 1 and time.time() - started < 5


def test_per_minute_limit_is_retried(monkeypatch):
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(llm.asyncio, "sleep", fake_sleep)

    class Client:
        def __init__(self):
            self.chat = self
            self.completions = self
            self.calls = 0

        async def create(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise make_rate_limit_error("Rate limit reached on tokens per minute (TPM). Please try again in 7.5s.")
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="haan ji"))])

    client = Client()
    provider = llm.ChatCompletionsProvider("groq", llm.config.CHAT_PROVIDERS["groq"], client=client)
    assert asyncio.run(provider.simulate("system", [{"role": "user", "content": "hi"}])) == "haan ji"
    assert client.calls == 2 and sleeps and sleeps[0] == pytest.approx(8.5)


class FakeAnthropicStream:
    def __init__(self, events, message, error=None):
        self.events = events
        self.message = message
        self.error = error

    async def __aenter__(self):
        if self.error:
            raise self.error
        return self

    async def __aexit__(self, *args):
        return False

    def __aiter__(self):
        return self._events()

    async def _events(self):
        for event in self.events:
            yield event

    async def get_final_message(self):
        return self.message


def anthropic_message():
    usage = SimpleNamespace(input_tokens=50, output_tokens=8, cache_read_input_tokens=30,
                            cache_creation_input_tokens=0)
    content = [SimpleNamespace(type="text", text="Ek second ji."),
               SimpleNamespace(type="tool_use", id="tu1", name="check_stock", input={"sku_id": "P001"})]
    return SimpleNamespace(content=content, stop_reason="tool_use", usage=usage)


def test_claude_provider_streams_text_and_parses_tool_calls(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    provider = llm.AnthropicProvider()
    events = [SimpleNamespace(type="text", text="Ek second ji."),
              SimpleNamespace(type="content_block_start", content_block=SimpleNamespace(type="tool_use"))]
    calls = {"fallback": 0, "plain": 0}

    class Messages:
        def stream(self, **kwargs):
            calls["plain"] += 1
            return FakeAnthropicStream(events, anthropic_message())

    provider.client = SimpleNamespace(messages=Messages(), beta=SimpleNamespace(messages=Messages()))
    provider.fallback_enabled = False
    s = new_session("R003")
    provider.add_user_turn(s, "haan ji", "[Stage: IDENTITY]")
    deltas, tool_starts = [], []

    async def on_text(text):
        deltas.append(text)

    async def on_tool_start():
        tool_starts.append(True)

    reply = asyncio.run(provider.reply(s, on_text, on_tool_start))
    assert deltas == ["Ek second ji."] and tool_starts == [True]
    assert reply.text == "Ek second ji." and reply.stop_reason == "tool_use"
    assert reply.tool_calls[0].name == "check_stock" and reply.tool_calls[0].input == {"sku_id": "P001"}
    assert reply.usage["cache_read_input_tokens"] == 30
    assert s.messages[0]["role"] == "user" and s.messages[1]["role"] == "system"
    assert s.messages[-1]["role"] == "assistant"


def test_claude_provider_retries_without_fallback_when_it_is_rejected(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    provider = llm.AnthropicProvider()
    response = httpx2.Response(400, request=httpx2.Request("POST", "http://x"))
    rejected = anthropic.BadRequestError("fallbacks not supported", response=response, body=None)
    seen = []

    class BetaMessages:
        def stream(self, **kwargs):
            seen.append("beta")
            return FakeAnthropicStream([], None, error=rejected)

    class Messages:
        def stream(self, **kwargs):
            seen.append("plain")
            return FakeAnthropicStream([], anthropic_message())

    provider.client = SimpleNamespace(messages=Messages(), beta=SimpleNamespace(messages=BetaMessages()))
    provider.fallback_enabled = True
    s = new_session("R003")
    provider.add_user_turn(s, "haan ji", "[Stage: IDENTITY]")

    async def noop(*_):
        return None

    asyncio.run(provider.reply(s, noop, noop))
    assert seen == ["beta", "plain"] and provider.fallback_enabled is False


class ScriptedProvider:
    model = "scripted"

    def __init__(self, replies):
        self.replies = iter(replies)

    def add_user_turn(self, s, text, guidance):
        s.messages.append({"role": "user", "content": text})

    def add_tool_results(self, s, results):
        s.messages.append({"role": "tool"})

    async def reply(self, s, on_text, on_tool_start):
        s.messages.append({"role": "assistant"})
        return next(self.replies)


def reply_text(text):
    return llm.LLMReply(text=text, tool_calls=[], stop_reason="end_turn", usage={})


def test_websocket_call_end_to_end(monkeypatch):
    provider = ScriptedProvider([
        reply_text("Namaste! Kya main Friends Provisions se baat kar rahi hoon?"),
        reply_text("Dhanyavaad, kya order dena hai?"),
    ])
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    monkeypatch.setattr("app.config.LLM_PROVIDER", "groq")
    monkeypatch.setitem(llm.config.CHAT_PROVIDERS["groq"], "api_key", "test")
    with TestClient(app) as client:
        started = client.post("/api/calls", json={"retailer_id": "R003"})
        assert started.status_code == 200
        call_id = started.json()["call_id"]
        with client.websocket_connect(f"/ws/calls/{call_id}") as ws:
            seen = []
            while not any(e["type"] == "turn_complete" for e in seen):
                seen.append(ws.receive_json())
            assert any(e["type"] == "agent_message" for e in seen)
            ws.send_json({"type": "user_utterance", "text": "haan ji", "confidence": "bad-number"})
            seen2 = []
            while not any(e["type"] == "turn_complete" for e in seen2):
                seen2.append(ws.receive_json())
            assert any(e["type"] == "user_message" and e["confidence"] is None for e in seen2)
            ws.send_json({"type": "hangup"})
            ended = []
            while not any(e["type"] == "call_ended" for e in ended):
                ended.append(ws.receive_json())
        saved = db.query_one("SELECT outcome_code FROM calls WHERE call_id = ?", (call_id,))
        assert saved["outcome_code"] == "HANGUP"
        assert call_id not in SESSIONS
        assert client.get(f"/api/calls/{call_id}").json()["outcome_code"] == "HANGUP"


def test_dropped_websocket_closes_the_call(monkeypatch):
    provider = ScriptedProvider([reply_text("Namaste! Kya main Friends Provisions se baat kar rahi hoon?")])
    monkeypatch.setattr(llm, "get_provider", lambda: provider)
    monkeypatch.setattr("app.config.LLM_PROVIDER", "groq")
    monkeypatch.setitem(llm.config.CHAT_PROVIDERS["groq"], "api_key", "test")
    with TestClient(app) as client:
        call_id = client.post("/api/calls", json={"retailer_id": "R004"}).json()["call_id"]
        with client.websocket_connect(f"/ws/calls/{call_id}") as ws:
            while ws.receive_json()["type"] != "turn_complete":
                pass
        for _ in range(40):
            if call_id not in SESSIONS:
                break
            time.sleep(0.05)
        saved = db.query_one("SELECT outcome_code FROM calls WHERE call_id = ?", (call_id,))
        assert saved["outcome_code"] == "HANGUP"
        assert call_id not in SESSIONS


def test_orchestrator_reports_quota_failure_clearly(monkeypatch):
    class Quota(ScriptedProvider):
        async def reply(self, s, on_text, on_tool_start):
            raise llm.QuotaExhaustedError("groq daily free quota is used up.")

    monkeypatch.setattr(llm, "get_provider", lambda: Quota([]))
    s = new_session("R003")
    events = []

    async def emit(ev):
        events.append(ev)

    asyncio.run(orchestrator.run_turn(s, emit, None))
    error = next(e for e in events if e["type"] == "error")
    assert "daily free quota" in error["message"] and s.outcome_code == "TECH_FAILURE"


def gemini_daily_error():
    response = httpx2.Response(429, request=httpx2.Request("POST", "http://x"))
    body = [{"error": {"code": 429, "message": "You exceeded your current quota", "details": [
        {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
        {"retryDelay": "42579s"}]}}]
    return openai.RateLimitError("Error code: 429", response=response, body=body)


def test_daily_quota_is_detected_from_the_error_body():
    error = gemini_daily_error()
    assert str(error) == "Error code: 429"
    assert llm._is_daily_quota(error)
    assert llm._retry_delay(error) == pytest.approx(42580.0)


def test_agent_falls_back_to_the_lite_model_when_the_daily_quota_is_gone():
    class Client:
        def __init__(self):
            self.chat = self
            self.completions = self
            self.models_used = []

        async def create(self, **kwargs):
            self.models_used.append(kwargs["model"])
            if kwargs["model"] == "big-model":
                raise gemini_daily_error()
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="haan ji"))])

    client = Client()
    settings = {**llm.config.CHAT_PROVIDERS["gemini"], "model": "big-model", "simulator_model": "big-model",
                "fallback_model": "lite-model"}
    provider = llm.ChatCompletionsProvider("gemini", settings, client=client)
    assert asyncio.run(provider.simulate("system", [{"role": "user", "content": "hi"}])) == "haan ji"
    assert client.models_used == ["big-model", "lite-model"]
    assert provider.model == "lite-model" and "switched to lite-model" in provider.notice


def test_orchestrator_shows_the_fallback_notice(monkeypatch):
    class Switching(ScriptedProvider):
        notice = "big-model daily quota is used up, so the agent switched to lite-model."

        async def reply(self, s, on_text, on_tool_start):
            return reply_text("Namaste! Kya main Friends Provisions se baat kar rahi hoon?")

    monkeypatch.setattr(llm, "get_provider", lambda: Switching([]))
    s = new_session("R003")
    events = []

    async def emit(ev):
        events.append(ev)

    asyncio.run(orchestrator.run_turn(s, emit, None))
    assert any(e["type"] == "notice" and "switched to lite-model" in e["message"] for e in events)
    assert any("switched to lite-model" in g["message"] for g in s.guardrail_events)


def test_stale_sessions_are_dropped_when_a_new_call_starts():
    from app.agent import session

    old = session.new_session("R003")
    old.started_at -= session.SESSION_MAX_AGE_SECONDS + 1
    fresh = session.new_session("R002")
    assert old.call_id not in session.SESSIONS
    assert fresh.call_id in session.SESSIONS


def test_identity_can_be_corrected_when_the_retailer_clearly_confirms():
    from app.agent.session import new_session

    s = new_session("R003")
    run_tool(s, "verify_identity", {"confirmed": False, "name_heard": ""})
    assert s.identity_failed
    result = run_tool(s, "verify_identity", {"confirmed": True, "name_heard": "Friends"})
    assert result["identity_verified"] and not s.identity_failed
    assert run_tool(s, "get_retailer_brief", {})["ok"]


def test_ambiguous_product_cannot_be_added_until_the_retailer_answers():
    from app.agent.session import new_session

    s = new_session("R002")
    run_tool(s, "verify_identity", {"confirmed": True, "name_heard": ""})
    s.user_turn_index = 1
    found = run_tool(s, "search_products", {"query": "parachute chhoti bottle"})
    assert found["status"] == "ambiguous"
    sku = found["candidates"][0]["sku_id"]
    blocked = run_tool(s, "upsert_order_line", {"sku_id": sku, "qty_units": 10, "origin": "RETAILER_REQUEST"})
    assert blocked["error"] == "NEEDS_PACK_CLARIFICATION"
    s.user_turn_index = 2
    allowed = run_tool(s, "upsert_order_line", {"sku_id": sku, "qty_units": 10, "origin": "RETAILER_REQUEST"})
    assert allowed["ok"]
