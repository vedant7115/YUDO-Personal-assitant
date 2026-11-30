"""
The one place YUDO talks to a language model.

Users see our own model names, "YUDO Lite" and "YUDO Core". Each name maps,
per purpose, to a CHAIN of real Groq models, tried in order:

    purpose "chat"    the agent's answer (needs tool calling)
    purpose "rerank"  scoring search snippets 0-10 (a small model is enough)

Reliability rules (same pattern as the QUANTUM project's llm_service.py):
  - Skip a model while it is cooling down after a 429, or when Groq's last
    x-ratelimit-remaining-tokens says this request will not fit before the
    window resets. It is used again automatically once that time passes.
  - On 429 or 5xx: wait (Retry-After if given, capped at 3 s) and retry once,
    then move to the next model. Timeouts, network errors and other 4xx move
    on at once.
  - Every attempt is bounded by one overall deadline (the caller passes
    deadline_at; default 30 s), so a chat request always finishes in time.
  - If no model answers, AllModelsFailed is raised and the caller shows a
    friendly fallback message.

Every attempt (including skips) is logged as a JSON line with the request_id,
and every real call is written to agent_logs (tokens, cost, latency, purpose).
"""
import asyncio
import json
import logging
import os
import re
import threading
import time
from dataclasses import dataclass

from dotenv import load_dotenv
from groq import APIConnectionError, APIStatusError, APITimeoutError, Groq

from services.cost_tracker import log_agent_call

load_dotenv()
logger = logging.getLogger("yudo.llm")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY must be set in .env")

# max_retries=0: retries and fallbacks are decided here, not hidden in the SDK.
groq_client = Groq(api_key=GROQ_API_KEY, max_retries=0)

CHAT_MODEL = (os.getenv("GROQ_MODEL") or "").strip() or "openai/gpt-oss-120b"
SMALL_MODEL = (os.getenv("GROQ_SMALL_MODEL") or "").strip() or "openai/gpt-oss-20b"
LAST_RESORT_MODEL = "qwen/qwen3.8-27b"

# YUDO model name -> purpose -> chain of real models (first = preferred).
MODELS = {
    "lite": {"chat": [CHAT_MODEL, SMALL_MODEL, LAST_RESORT_MODEL], "rerank": [SMALL_MODEL, CHAT_MODEL]},
    "core": {"chat": [CHAT_MODEL, SMALL_MODEL, LAST_RESORT_MODEL], "rerank": [CHAT_MODEL, SMALL_MODEL]},
}
DISPLAY_NAMES = {"lite": "YUDO Lite", "core": "YUDO Core"}

DEFAULT_DEADLINE_S = 30.0   # inside the 42 s request budget the frontend allows
PER_CALL_TIMEOUT_S = 20.0
MAX_RETRY_WAIT_S = 3.0
MIN_TIME_FOR_CALL_S = 1.0   # never start a call with less than this left
MAX_OUTPUT_TOKENS = 1200

_sleep = asyncio.sleep  # tests replace this so retries do not really wait


class AllModelsFailed(Exception):
    """No model in the chain produced an answer before the deadline."""


@dataclass
class Attempt:
    model: str
    step: int        # position in the chain, 0 = preferred model
    try_no: int      # 0 = first try, 1 = retry
    status: object   # 200, an HTTP status, or "skipped" / "timeout" / "network" / "deadline"
    latency_ms: int = 0
    error: str = ""


def _parse_duration(value) -> float | None:
    """Groq reset headers look like "7.66s", "1m26.4s" or "250ms"; Retry-After is plain seconds."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        pass
    parts = re.findall(r"([\d.]+)\s*(ms|h|m|s)", str(value))
    return sum(float(n) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[u] for n, u in parts) if parts else None


class RateLimitTracker:
    """What Groq last told us about each model's per-minute token window (in-process)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._state: dict[str, dict] = {}

    def _get(self, model: str) -> dict:
        return self._state.setdefault(model, {"remaining": None, "reset_at": 0.0, "cooldown_until": 0.0})

    def update(self, model: str, headers) -> None:
        remaining = headers.get("x-ratelimit-remaining-tokens") if headers else None
        if remaining is None:
            return
        reset = _parse_duration(headers.get("x-ratelimit-reset-tokens"))
        with self._lock:
            state = self._get(model)
            try:
                state["remaining"] = int(float(remaining))
            except ValueError:
                return
            state["reset_at"] = time.monotonic() + (reset if reset is not None else 60.0)

    def cool_down(self, model: str, seconds: float) -> None:
        with self._lock:
            state = self._get(model)
            state["cooldown_until"] = max(state["cooldown_until"], time.monotonic() + max(1.0, seconds))

    def skip_reason(self, model: str, tokens_needed: int) -> str | None:
        now = time.monotonic()
        with self._lock:
            state = self._state.get(model)
            if not state:
                return None
            if now < state["cooldown_until"]:
                return f"cooling down {state['cooldown_until'] - now:.1f}s after a rate limit"
            if state["remaining"] is not None and now < state["reset_at"] and state["remaining"] < tokens_needed:
                return f"near token limit ({state['remaining']} left, ~{tokens_needed} needed)"
        return None

    def reset(self) -> None:
        with self._lock:
            self._state.clear()


rate_limits = RateLimitTracker()


def model_chain(yudo_model: str, purpose: str) -> list[str]:
    """Real models to try, in order, without duplicates."""
    chain = MODELS.get(yudo_model, MODELS["lite"])[purpose]
    return list(dict.fromkeys(chain))


def pick_model(yudo_model: str, purpose: str) -> str:
    """The preferred real model for a YUDO model name and purpose."""
    return model_chain(yudo_model, purpose)[0]


def _tool_calls_for_log(reply) -> list[dict]:
    """The tools the model asked for, in the shape agent_logs stores."""
    calls = []
    for call in reply.tool_calls or []:
        try:
            arguments = json.loads(call.function.arguments) or {}
        except Exception:
            arguments = {}
        calls.append({"name": call.function.name, "arguments": arguments})
    return calls


def _estimate_tokens(messages: list[dict], tools: list[dict] | None) -> int:
    text = json.dumps(messages, default=str) + (json.dumps(tools) if tools else "")
    return len(text) // 4 + MAX_OUTPUT_TOKENS


def _log_attempt(a: Attempt, purpose: str, tokens_in: int = 0, tokens_out: int = 0) -> None:
    level = logging.INFO if a.status in (200, "skipped") else logging.WARNING
    logger.log(level, "llm_call", extra={"fields": {
        "purpose": purpose, "model": a.model, "fallback_step": a.step, "try": a.try_no, "status": a.status,
        "latency_ms": a.latency_ms, "tokens_in": tokens_in, "tokens_out": tokens_out, "error": a.error[:200],
    }})


def _retry_wait(err: APIStatusError) -> float:
    headers = getattr(getattr(err, "response", None), "headers", None) or {}
    wait = _parse_duration(headers.get("retry-after"))
    return min(wait if wait is not None else 1.0, MAX_RETRY_WAIT_S)


def _call_groq(request: dict, timeout: float):
    """One raw HTTP call. Returns (parsed_response, headers)."""
    raw = groq_client.chat.completions.with_raw_response.create(**request, timeout=timeout)
    return raw.parse(), raw.headers


async def complete(
    user_id: str,
    yudo_model: str,
    purpose: str,
    messages: list[dict],
    turn: str,
    iteration: int = 1,
    tools: list[dict] | None = None,
    temperature: float | None = None,
    deadline_at: float | None = None,
):
    """
    Get one reply from the first model in the chain that answers in time.

    Inputs:  user_id (for agent_logs), yudo_model ("lite" | "core"), purpose
             ("chat" | "rerank"), messages (OpenAI chat format), turn (the
             user's question, for the log), iteration (agent round), optional
             tools, temperature, and deadline_at (time.monotonic() value; the
             default is now + 30 s).
    Outputs: the model's reply message (has .content and .tool_calls).
             Raises AllModelsFailed if every model failed or was skipped.
    Model:   Groq chain. chat: GROQ_MODEL (openai/gpt-oss-120b) -> openai/gpt-oss-20b
             -> qwen/qwen3.8-27b. rerank on Lite: gpt-oss-20b -> gpt-oss-120b.
    Cost:    chat ~1,500-2,500 input + ~150 output tokens, about $0.0003-0.0005;
             rerank ~600-900 input + ~150 output, about $0.0001. A retry or a
             fallback adds one more call. Every real call goes to agent_logs.
    """
    deadline_at = deadline_at or (time.monotonic() + DEFAULT_DEADLINE_S)
    tokens_needed = _estimate_tokens(messages, tools)
    errors = []

    for step, model in enumerate(model_chain(yudo_model, purpose)):
        reason = rate_limits.skip_reason(model, tokens_needed)
        if reason:
            _log_attempt(Attempt(model, step, 0, "skipped", error=reason), purpose)
            errors.append(f"{model}: {reason}")
            continue

        request = {"model": model, "messages": messages, "max_completion_tokens": MAX_OUTPUT_TOKENS}
        if tools:
            request.update(tools=tools, tool_choice="auto")
        if temperature is not None:
            request["temperature"] = temperature

        for try_no in range(2):
            remaining = deadline_at - time.monotonic()
            if remaining < MIN_TIME_FOR_CALL_S:
                _log_attempt(Attempt(model, step, try_no, "deadline"), purpose)
                raise AllModelsFailed("deadline reached: " + "; ".join(errors))

            started = time.monotonic()
            status, error, retry_after = None, "", None
            try:
                response, headers = await asyncio.to_thread(_call_groq, request, min(PER_CALL_TIMEOUT_S, remaining))
            except APIStatusError as err:
                status, error = err.status_code, str(err)[:300]
                rate_limits.update(model, getattr(err.response, "headers", None))
                if status == 429:
                    rate_limits.cool_down(model, _retry_wait(err))
                if status == 429 or status >= 500:
                    retry_after = _retry_wait(err)
            except APITimeoutError:
                status, error = "timeout", "timed out"
            except APIConnectionError as err:
                status, error = "network", str(err)[:300]

            latency = int((time.monotonic() - started) * 1000)
            if status is None:  # success
                rate_limits.update(model, headers)
                usage = getattr(response, "usage", None)
                t_in, t_out = getattr(usage, "prompt_tokens", 0), getattr(usage, "completion_tokens", 0)
                reply = response.choices[0].message
                _log_attempt(Attempt(model, step, try_no, 200, latency), purpose, t_in, t_out)
                await log_agent_call(
                    user_id=user_id, conversation_turn=turn, iteration=iteration, model=model, purpose=purpose,
                    latency_ms=latency, status="success", tools_called=_tool_calls_for_log(reply),
                    input_tokens=t_in, output_tokens=t_out,
                )
                return reply

            _log_attempt(Attempt(model, step, try_no, status, latency, error), purpose)
            await log_agent_call(
                user_id=user_id, conversation_turn=turn, iteration=iteration, model=model, purpose=purpose,
                latency_ms=latency, status="error", error_message=f"{status}: {error}",
            )
            errors.append(f"{model}: {status}")
            can_retry = try_no == 0 and retry_after is not None
            if not can_retry or deadline_at - time.monotonic() < retry_after + MIN_TIME_FOR_CALL_S:
                break  # next model
            await _sleep(retry_after)

    raise AllModelsFailed("all models failed: " + "; ".join(errors))
