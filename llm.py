"""Ask Nitin — the only module that talks to an LLM provider.

Provider and model names come from .env (LLM_PROVIDER, CHAT_MODEL, FIT_MODEL), so another
provider can be added here without touching app.py.
"""

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv(Path(__file__).parent / ".env")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic")


# ── Model calls: the ONE place that talks to an LLM provider ──────────────────
# Provider and model names come from .env. Everything provider-specific (request
# shape, response blocks, tool-result format) stays in this section, so another
# provider can be added here without touching the chat loop below.

class ModelRefusal(Exception):
    def __init__(self, usage: dict | None = None):
        super().__init__("model declined")
        self.usage = usage or {}  # a declined call can still cost tokens


@dataclass
class ModelTurn:
    stop_reason: str            # "end_turn", "tool_use", "max_tokens", ...
    tool_calls: list[dict]      # [{"id", "name", "input"}]
    assistant_message: dict     # append to messages as-is (keeps thinking/tool blocks unchanged)
    usage: dict                 # {"model", "input", "output", "cache_write", "cache_read"} for cost tracking


def _usage(model: str, u) -> dict:
    return {"model": model, "input": u.input_tokens or 0, "output": u.output_tokens or 0,
            "cache_write": u.cache_creation_input_tokens or 0, "cache_read": u.cache_read_input_tokens or 0}


_client = None


async def stream_model(model: str, system: str, messages: list[dict], tools: list[dict] | None = None,
                       tool_choice: dict | None = None, max_tokens: int = 2048) -> AsyncIterator[tuple[str, object]]:
    """Yields ("text", str) while the reply streams, then one ("turn", ModelTurn)."""
    global _client
    if LLM_PROVIDER == "anthropic":
        import anthropic

        _client = _client or anthropic.AsyncAnthropic(timeout=20.0, max_retries=1)  # reads ANTHROPIC_API_KEY
        extra = {"tools": tools} if tools else {}
        if tool_choice:
            extra["tool_choice"] = tool_choice
        async with _client.messages.stream(
            model=model,
            max_tokens=max_tokens,  # includes adaptive-thinking tokens, so leave headroom
            output_config={"effort": "low"},
            # Cache tools + the frozen system prompt; per-request sources go in the user turn, after it.
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            **extra,
        ) as stream:
            async for text in stream.text_stream:
                yield "text", text
            final = await stream.get_final_message()
        usage = _usage(final.model, final.usage)
        if final.stop_reason == "refusal":
            raise ModelRefusal(usage)
        u = final.usage
        calls = [{"id": b.id, "name": b.name, "input": b.input} for b in final.content if b.type == "tool_use"]
        print(f"[llm] {model} in={u.input_tokens} out={u.output_tokens} cache_write={u.cache_creation_input_tokens} "
              f"cache_read={u.cache_read_input_tokens} stop={final.stop_reason} tools={[c['name'] for c in calls]}")
        yield "turn", ModelTurn(final.stop_reason, calls, {"role": "assistant", "content": final.content}, usage)
    else:
        raise RuntimeError(f"LLM_PROVIDER={LLM_PROVIDER!r} is not implemented yet")


async def structured_model(model: str, system: str, user: str, schema: type[BaseModel],
                           max_tokens: int = 16000) -> tuple[BaseModel, dict]:
    """One non-streaming call whose reply is validated against a Pydantic schema. Returns (parsed, usage)."""
    global _client
    if LLM_PROVIDER == "anthropic":
        import anthropic

        _client = _client or anthropic.AsyncAnthropic(timeout=20.0, max_retries=1)
        resp = await _client.with_options(timeout=20.0, max_retries=0).beta.messages.parse(
            model=model,
            max_tokens=max_tokens,  # includes adaptive-thinking tokens
            output_config={"effort": "medium"},
            output_format=schema,
            # Server-side fallback: if a safety classifier declines, the API retries on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
        )
        u = resp.usage
        print(f"[llm] {resp.model} in={u.input_tokens} out={u.output_tokens} cache_write={u.cache_creation_input_tokens} "
              f"cache_read={u.cache_read_input_tokens} stop={resp.stop_reason}")
        usage = _usage(resp.model, u)
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise ModelRefusal(usage)
        return resp.parsed_output, usage
    raise RuntimeError(f"LLM_PROVIDER={LLM_PROVIDER!r} is not implemented yet")


def tool_results_message(results: list[tuple[str, str, bool]]) -> dict:
    """All tool results for one assistant turn go back in a single user message."""
    return {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": call_id, "content": content, "is_error": is_error}
        for call_id, content, is_error in results
    ]}


def model_configured() -> bool:
    if LLM_PROVIDER == "anthropic":
        return bool(os.getenv("ANTHROPIC_API_KEY"))
    return False


async def provider_ok(timeout: float = 5.0) -> bool:
    """Does the provider accept our key right now? Uses the free models list, so it costs nothing."""
    if LLM_PROVIDER != "anthropic" or not model_configured():
        return False
    import anthropic

    try:
        async with anthropic.AsyncAnthropic(timeout=timeout, max_retries=0) as client:
            await client.models.list(limit=1)
        return True
    except Exception as exc:
        print(f"[health] model check failed: {type(exc).__name__}")  # the type only: the message may hold details
        return False
