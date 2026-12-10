import asyncio

from app.agent.live import LiveCall
from app.agent.session import new_session


def _run(messages):
    events = []

    async def emit(event):
        events.append(event)

    async def main():
        call = LiveCall(new_session("R062"), emit)
        for message in messages:
            await call.handle({"serverContent": message})
        return call

    return asyncio.run(main()), events


def _said(text):
    return {"outputTranscription": {"text": text}}


def _audio():
    return {"modelTurn": {"parts": [{"inlineData": {"data": "AAAA"}}]}}


def test_off_script_reply_is_cut_and_muted():
    call, events = _run([_said("Namaste, is this the store?"), _said("\n\n**Damage:** deposit"), _audio(),
                         _said("more"), {"turnComplete": True}, _audio()])
    spoken = [e["text"] for e in events if e["type"] == "agent_message"]
    assert spoken == ["Namaste, is this the store?"]
    assert [e["type"] for e in events].count("audio") == 1
    assert any(e["type"] == "interrupted" for e in events)
    assert call.s.guardrail_events[0]["message"] == "Off-topic reply was cut off"


def test_normal_reply_is_untouched():
    call, events = _run([_audio(), _said("Ten pieces added. Anything else?"), {"turnComplete": True}])
    assert [e["text"] for e in events if e["type"] == "agent_message"] == ["Ten pieces added. Anything else?"]
    assert not call.s.guardrail_events
