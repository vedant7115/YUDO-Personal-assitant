"""
The one place YUDO talks to a language model.

Users see our own model names: "YUDO Lite" and "YUDO Core". This file maps
each name to a real provider model, per purpose:

    purpose "chat"    the agent's answer (needs tool calling, so the bigger model)
    purpose "rerank"  scoring search snippets 0-10 (a small model is enough)

Swapping the real model behind a name is a one-line change in MODELS and needs
no change anywhere else. Every call made here is logged to agent_logs with
its tokens, cost, latency and purpose.
"""
import json
import logging
import os
import time

from dotenv import load_dotenv
from groq import Groq

from services.cost_tracker import log_agent_call

load_dotenv()
logger = logging.getLogger(__name__)

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY must be set in .env")

groq_client = Groq(api_key=GROQ_API_KEY)

# Real provider models. Both can be changed from .env without touching code.
CHAT_MODEL = (os.getenv("GROQ_MODEL") or "").strip() or "openai/gpt-oss-120b"
SMALL_MODEL = (os.getenv("GROQ_SMALL_MODEL") or "").strip() or "openai/gpt-oss-20b"

# YUDO model name -> purpose -> real model.
MODELS = {
    "lite": {"chat": CHAT_MODEL, "rerank": SMALL_MODEL},
    "core": {"chat": CHAT_MODEL, "rerank": CHAT_MODEL},
}

DISPLAY_NAMES = {"lite": "YUDO Lite", "core": "YUDO Core"}


def pick_model(yudo_model: str, purpose: str) -> str:
    """The real provider model for a YUDO model name and a purpose."""
    return MODELS.get(yudo_model, MODELS["lite"])[purpose]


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


async def complete(
    user_id: str,
    yudo_model: str,
    purpose: str,
    messages: list[dict],
    turn: str,
    iteration: int = 1,
    tools: list[dict] | None = None,
    temperature: float | None = None,
):
    """
    Send one request to the language model and log it.

    Inputs:  user_id (for the log), yudo_model ("lite" | "core"), purpose
             ("chat" | "rerank"), messages (OpenAI chat format), turn (the user's
             question, for the log), iteration (which agent round this is),
             optional tools and temperature.
    Outputs: the model's reply message (has .content and .tool_calls).
             Raises the provider's error after logging it, so the caller decides
             what the user sees.
    Model:   Groq. chat -> GROQ_MODEL (default openai/gpt-oss-120b);
             rerank on Lite -> GROQ_SMALL_MODEL (default openai/gpt-oss-20b).
    Cost:    chat ~1,500-2,500 input + ~150 output tokens, about $0.0003-0.0005;
             rerank ~600-900 input + ~150 output tokens, about $0.0001.
             Exact tokens and cost of every call are written to agent_logs.
    """
    model = pick_model(yudo_model, purpose)
    request = {"model": model, "messages": messages}
    if tools:
        request.update(tools=tools, tool_choice="auto")
    if temperature is not None:
        request["temperature"] = temperature

    started = time.time()
    try:
        response = groq_client.chat.completions.create(**request)
    except Exception as err:
        await log_agent_call(
            user_id=user_id, conversation_turn=turn, iteration=iteration, model=model, purpose=purpose,
            latency_ms=int((time.time() - started) * 1000), status="error", error_message=str(err),
        )
        raise

    reply = response.choices[0].message
    usage = getattr(response, "usage", None)
    await log_agent_call(
        user_id=user_id, conversation_turn=turn, iteration=iteration, model=model, purpose=purpose,
        latency_ms=int((time.time() - started) * 1000), status="success",
        tools_called=_tool_calls_for_log(reply),
        input_tokens=getattr(usage, "prompt_tokens", 0), output_tokens=getattr(usage, "completion_tokens", 0),
    )
    return reply
