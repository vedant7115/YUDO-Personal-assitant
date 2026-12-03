"""
The LLM fallback chain with Groq mocked: no network, no cost.
Each test scripts what "Groq" returns per call and checks which models were
tried, in what order, and what the caller gets back.
"""
import asyncio
import time
from types import SimpleNamespace

import httpx
import pytest
from groq import APIStatusError, APITimeoutError

from services import llm_router

MSG = [{"role": "user", "content": "hi"}]
REQ = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


def ok(text="answer", headers=None):
    response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text, tool_calls=None))],
                               usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20))
    return response, httpx.Headers(headers or {})


def http_error(status, headers=None):
    return APIStatusError(f"HTTP {status}", response=httpx.Response(status, headers=headers or {}, request=REQ), body=None)


@pytest.fixture
def groq(monkeypatch):
    """Script Groq's answers: groq.script = [result_or_exception, ...]; groq.models = models called."""
    state = SimpleNamespace(script=[], models=[], sleeps=[])

    def fake_call(request, timeout):
        state.models.append(request["model"])
        item = state.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def fake_sleep(seconds):
        state.sleeps.append(seconds)

    async def no_log(**kwargs):
        return None

    monkeypatch.setattr(llm_router, "_call_groq", fake_call)
    monkeypatch.setattr(llm_router, "_sleep", fake_sleep)
    monkeypatch.setattr(llm_router, "log_agent_call", no_log)
    llm_router.rate_limits.reset()
    return state


def run(**kwargs):
    return asyncio.run(llm_router.complete(user_id="u", yudo_model="lite", purpose="chat",
                                           messages=MSG, turn="t", **kwargs))


def test_primary_model_answers(groq):
    groq.script = [ok("hello")]
    assert run().content == "hello"
    assert groq.models == ["openai/gpt-oss-120b"]


def test_429_retries_once_honouring_retry_after_then_falls_back(groq):
    groq.script = [http_error(429, {"retry-after": "2"}), http_error(429, {"retry-after": "2"}), ok("from 20b")]
    assert run().content == "from 20b"
    assert groq.models == ["openai/gpt-oss-120b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    assert groq.sleeps == [2.0]


def test_retry_wait_is_capped(groq):
    groq.script = [http_error(503, {"retry-after": "60"}), ok()]
    run()
    assert groq.sleeps == [llm_router.MAX_RETRY_WAIT_S]


def test_timeout_moves_on_without_retry(groq):
    groq.script = [APITimeoutError(request=REQ), ok("from 20b")]
    assert run().content == "from 20b"
    assert groq.models == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"] and groq.sleeps == []


def test_400_moves_on_without_retry(groq):
    groq.script = [http_error(400), ok()]
    run()
    assert groq.models == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def test_model_in_cooldown_is_skipped(groq):
    llm_router.rate_limits.cool_down("openai/gpt-oss-120b", 30)
    groq.script = [ok("from 20b")]
    assert run().content == "from 20b"
    assert groq.models == ["openai/gpt-oss-20b"]


def test_model_near_its_token_limit_is_skipped(groq):
    llm_router.rate_limits.update("openai/gpt-oss-120b", {"x-ratelimit-remaining-tokens": "50",
                                                           "x-ratelimit-reset-tokens": "20s"})
    groq.script = [ok()]
    run()
    assert groq.models == ["openai/gpt-oss-20b"]


def test_all_models_fail_raises(groq):
    groq.script = [http_error(500), http_error(500), http_error(500), http_error(500), http_error(400)]
    with pytest.raises(llm_router.AllModelsFailed):
        run()
    assert groq.models == ["openai/gpt-oss-120b"] * 2 + ["openai/gpt-oss-20b"] * 2 + ["qwen/qwen3.8-27b"]


def test_deadline_stops_before_calling(groq):
    with pytest.raises(llm_router.AllModelsFailed, match="deadline"):
        run(deadline_at=time.monotonic() + 0.5)
    assert groq.models == []


def test_chat_shows_friendly_message_when_everything_fails(monkeypatch):
    from services import chat_service

    async def all_fail(**kwargs):
        raise llm_router.AllModelsFailed("all models failed")
    monkeypatch.setattr(chat_service.llm_router, "complete", all_fail)
    reply = asyncio.run(chat_service.run_agent([{"role": "user", "content": "hi"}], "u", "hi", "lite"))
    assert reply == chat_service.FALLBACK_ERROR


@pytest.mark.parametrize("value,seconds", [("7.66s", 7.66), ("1m26.4s", 86.4), ("250ms", 0.25), ("3", 3.0), (None, None)])
def test_parse_duration(value, seconds):
    assert llm_router._parse_duration(value) == (pytest.approx(seconds) if seconds is not None else None)
