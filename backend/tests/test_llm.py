import httpx
import pytest
from groq import APIConnectionError, RateLimitError
from pydantic import BaseModel

from app import llm


class Answer(BaseModel):
    ok: bool


def fake_groq(monkeypatch, outcomes: dict):
    """outcomes[model] = an exception to raise, or the JSON string to return."""
    calls: list[str] = []

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = self
            self.completions = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def create(self, *, model, **kwargs):
            calls.append(model)
            if isinstance(outcomes[model], Exception):
                raise outcomes[model]
            message = type("M", (), {"content": outcomes[model]})
            return type("C", (), {"choices": [type("Ch", (), {"message": message})]})

    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(llm, "AsyncGroq", FakeClient)
    return calls


request = httpx.Request("POST", "https://api.groq.com")
RATE_LIMITED = RateLimitError("429", response=httpx.Response(429, request=request), body=None)


async def ask(**kwargs):
    return await llm.structured_completion(system_prompt="s", user_prompt="u", schema=Answer, **kwargs)


async def test_rate_limit_switches_to_backup_model(monkeypatch):
    calls = fake_groq(monkeypatch, {"a": RATE_LIMITED, "b": '{"ok": true}'})
    assert (await ask(model="a", backup_model="b")).ok
    assert calls == ["a", "b"]


async def test_both_rate_limited_gives_friendly_message(monkeypatch):
    fake_groq(monkeypatch, {"a": RATE_LIMITED, "b": RATE_LIMITED})
    with pytest.raises(llm.AIUnavailable, match="Too many requests"):
        await ask(model="a", backup_model="b")


async def test_outage_does_not_try_backup(monkeypatch):
    calls = fake_groq(monkeypatch, {"a": APIConnectionError(request=request), "b": '{"ok": true}'})
    with pytest.raises(llm.AIUnavailable, match="unreachable"):
        await ask(model="a", backup_model="b")
    assert calls == ["a"]  # if Groq itself is down, the other model is down too


async def test_missing_key_is_vague(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(llm.AIUnavailable, match="Something went wrong on our side"):
        await ask(model="a")
