"""The Groq model is one setting (GROQ_MODEL), defaulting to a model Groq still serves."""
from backend.agents import llm


def test_default_model_is_not_the_retired_llama():
    assert llm.DEFAULT_MODEL == "openai/gpt-oss-120b"


def test_model_comes_from_env(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "qwen/qwen3.6-27b")
    assert llm.model_name() == "qwen/qwen3.6-27b"
    monkeypatch.delenv("GROQ_MODEL")
    assert llm.model_name() == llm.DEFAULT_MODEL


def test_agents_share_one_call(monkeypatch):
    seen = {}

    class FakeCompletions:
        def create(self, **kw):
            seen.update(kw)
            msg = type("M", (), {"content": '{"ok": true}'})
            return type("R", (), {"choices": [type("C", (), {"message": msg})]})

    class FakeGroq:
        def __init__(self, api_key):
            seen["api_key"] = api_key
            self.chat = type("Chat", (), {"completions": FakeCompletions()})

    monkeypatch.setattr(llm, "Groq", FakeGroq)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    assert llm.call_groq("k", "hi", temperature=0.2) == '{"ok": true}'
    assert seen["model"] == llm.DEFAULT_MODEL and seen["temperature"] == 0.2 and seen["api_key"] == "k"


def _fake_groq(monkeypatch, outcomes, seen):
    """outcomes: list of exceptions or strings, returned/raised in order."""
    class FakeCompletions:
        def create(self, **kw):
            seen.append(kw)
            o = outcomes.pop(0)
            if isinstance(o, Exception):
                raise o
            msg = type("M", (), {"content": o})
            return type("R", (), {"choices": [type("C", (), {"message": msg})]})

    class FakeGroq:
        def __init__(self, api_key):
            self.chat = type("Chat", (), {"completions": FakeCompletions()})

    monkeypatch.setattr(llm, "Groq", FakeGroq)


class FakeRateLimit(Exception):
    pass


def test_gpt_oss_asks_for_low_reasoning(monkeypatch):
    seen = []
    _fake_groq(monkeypatch, ["ok"], seen)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    llm.call_groq("k", "hi", temperature=0.1)
    assert seen[0]["reasoning_effort"] == "low"
    monkeypatch.setenv("GROQ_MODEL", "qwen/qwen3.6-27b")
    _fake_groq(monkeypatch, ["ok"], seen)
    llm.call_groq("k", "hi", temperature=0.1)
    assert "reasoning_effort" not in seen[1]


def test_rate_limit_waits_as_told_then_retries(monkeypatch):
    seen, slept = [], []
    monkeypatch.setattr(llm, "RateLimitError", FakeRateLimit)
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    _fake_groq(monkeypatch, [FakeRateLimit("Please try again in 20.4975s. Need more tokens?"), "done"], seen)
    assert llm.call_groq("k", "hi", temperature=0.1) == "done"
    assert len(seen) == 2 and slept == [21.5]


def test_rate_limit_gives_up_after_retries(monkeypatch):
    monkeypatch.setattr(llm, "RateLimitError", FakeRateLimit)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    _fake_groq(monkeypatch, [FakeRateLimit("try again in 1s")] * 3, [])
    import pytest
    with pytest.raises(FakeRateLimit):
        llm.call_groq("k", "hi", temperature=0.1)
