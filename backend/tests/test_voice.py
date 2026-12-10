import asyncio

import pytest
from fastapi.testclient import TestClient

from app import voice
from app.api.main import app


def test_every_supported_language_has_a_neural_voice():
    for language in ("Hindi", "English", "Tamil", "Telugu", "Kannada", "Malayalam", "Marathi", "Gujarati", "Bengali"):
        assert voice.voice_for(language).endswith("Neural")
        assert voice.voice_for(language).startswith(voice.voice_for(language)[:2])


def test_languages_without_a_voice_fall_back_to_hindi():
    assert voice.voice_for("Odia") == voice.FALLBACK_VOICE
    assert voice.voice_for("Assamese") == voice.FALLBACK_VOICE


def test_rupee_amounts_are_spoken_as_words():
    assert voice.prepare_text("Kul ₹1,760 hai", "Hindi") == "Kul 1760 रुपये hai"
    assert voice.prepare_text("Total ₹2264", "English") == "Total 2264 rupees"


def test_markdown_and_emoji_are_removed():
    assert voice.prepare_text("**Namaste** ji 😊 # order", "Hindi") == "Namaste ji order"


def test_synthesis_is_cached(monkeypatch):
    calls = []

    class FakeCommunicate:
        def __init__(self, text, voice_name, rate=None):
            calls.append(text)

        async def stream(self):
            yield {"type": "WordBoundary"}
            yield {"type": "audio", "data": b"mp3-bytes"}

    monkeypatch.setattr(voice.edge_tts, "Communicate", FakeCommunicate)
    voice._cache.clear()
    first = asyncio.run(voice.synthesize("Namaste ji", "Hindi"))
    second = asyncio.run(voice.synthesize("Namaste ji", "Hindi"))
    assert first == second == b"mp3-bytes" and len(calls) == 1


def test_tts_endpoint_returns_audio(monkeypatch):
    async def fake(text, language, pace="natural"):
        return b"audio"

    monkeypatch.setattr(voice, "synthesize", fake)
    with TestClient(app) as client:
        res = client.get("/api/tts", params={"text": "Namaste", "language": "Hindi"})
        assert res.status_code == 200 and res.headers["content-type"] == "audio/mpeg" and res.content == b"audio"


def test_tts_endpoint_rejects_bad_input_and_reports_outages(monkeypatch):
    async def broken(text, language, pace="natural"):
        raise ConnectionError("offline")

    monkeypatch.setattr(voice, "synthesize", broken)
    with TestClient(app) as client:
        assert client.get("/api/tts", params={"text": "  "}).status_code == 400
        assert client.get("/api/tts", params={"text": "x" * 700}).status_code == 400
        assert client.get("/api/tts", params={"text": "Namaste"}).status_code == 502


@pytest.mark.skipif(True, reason="needs internet; run manually")
def test_real_neural_voice_returns_audio():
    audio = asyncio.run(voice.synthesize("नमस्ते जी", "Hindi"))
    assert len(audio) > 1000


def test_units_are_spoken_as_words():
    assert voice.prepare_text("Parachute 500 ml ke 10 piece", "Hindi") == "Parachute 500 मिलीलीटर ke 10 piece"
    assert voice.prepare_text("Oats 1 kg aur 500 g", "Hindi") == "Oats 1 किलो aur 500 ग्राम"
    assert voice.prepare_text("Saffola 5 litre", "Hindi") == "Saffola 5 लीटर"
    assert voice.prepare_text("Parachute 200 ml", "English") == "Parachute 200 millilitres"
    assert voice.prepare_text("Parachute 200 ml", "Tamil") == "Parachute 200 ml"


def test_pace_changes_the_speaking_rate(monkeypatch):
    rates = []

    class FakeCommunicate:
        def __init__(self, text, voice_name, rate=None):
            rates.append(rate)

        async def stream(self):
            yield {"type": "audio", "data": b"x"}

    monkeypatch.setattr(voice.edge_tts, "Communicate", FakeCommunicate)
    voice._cache.clear()
    for pace in ("calm", "natural", "brisk", "fast", "unknown"):
        asyncio.run(voice.synthesize("Namaste ji", "Hindi", pace))
    assert rates == ["+0%", "+10%", "+22%", "+35%"]


def test_live_usage_is_priced_by_modality():
    from app.agent import live
    from app.agent.session import new_session

    s = new_session("R003")
    call = live.LiveCall(s, None)
    call._count({"promptTokensDetails": [{"modality": "TEXT", "tokenCount": 1000}, {"modality": "AUDIO", "tokenCount": 1000}],
                 "responseTokensDetails": [{"modality": "AUDIO", "tokenCount": 1000}], "thoughtsTokenCount": 1000})
    assert s.usage["input_tokens"] == 2000 and s.usage["output_tokens"] == 2000
    assert s.usage["cost_usd"] == pytest.approx(0.02025)
