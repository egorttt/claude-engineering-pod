"""
Thin wrapper around the Anthropic SDK.

All Claude calls in this repo go through this one module. If you want to
swap models, add retries, change the auth scheme, or instrument with
tracing — do it here, not in 12 places.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from anthropic import Anthropic, APIStatusError, RateLimitError
from dotenv import load_dotenv

load_dotenv()

_DEFAULT_MODEL = "claude-sonnet-4-6"
_MAX_RETRIES = 4
_RETRY_BASE_DELAY = 2.0


@dataclass
class ToolDef:
    """One tool the agent can call.

    `schema` is a JSON-schema dict (Anthropic format) describing the input.
    `impl` is the Python callable that runs when the model picks this tool.
    """
    name: str
    description: str
    schema: dict
    impl: Callable[[dict], str]

    def to_anthropic(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.schema,
        }


def _make_client() -> Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and put your key there."
        )
    return Anthropic(api_key=api_key)


def call_with_tools(
    *,
    system: str,
    user: str,
    tools: Iterable[ToolDef],
    model: str | None = None,
    max_tokens: int = 4096,
    max_steps: int = 10,
    on_step: Callable[[int, dict], None] | None = None,
) -> str:
    """Run a tool-use loop and return the final assistant text.

    The model is allowed at most `max_steps` tool calls. Most of our agents
    finish in 3-6 steps. `on_step` is a hook for logging / tracing — given
    the step index and the raw response, you can record what happened.
    """
    client = _make_client()
    model = model or _DEFAULT_MODEL
    tools = list(tools)
    by_name = {t.name: t for t in tools}
    messages: list[dict] = [{"role": "user", "content": user}]

    for step in range(max_steps):
        response = _call_with_retry(
            client,
            model=model,
            max_tokens=max_tokens,
            system=system,
            tools=[t.to_anthropic() for t in tools],
            messages=messages,
        )
        if on_step:
            on_step(step, response.model_dump())

        # Did the model finish or ask for a tool?
        if response.stop_reason == "end_turn":
            return _extract_text(response)

        if response.stop_reason != "tool_use":
            # Anthropic shouldn't return anything else here, but be defensive.
            return _extract_text(response)

        # The model wants tools. Run them and feed results back.
        messages.append({"role": "assistant", "content": response.content})
        tool_results: list[dict] = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            tool_def = by_name.get(block.name)
            if tool_def is None:
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": f"Unknown tool {block.name!r}.",
                    "is_error": True,
                })
                continue
            try:
                result = tool_def.impl(block.input)
            except Exception as e:  # noqa: BLE001 — surface tool errors to the model
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": f"Tool {block.name} raised {type(e).__name__}: {e}",
                    "is_error": True,
                })
                continue
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result,
            })
        messages.append({"role": "user", "content": tool_results})

    return f"[loop exceeded {max_steps} steps without finishing]"


def _call_with_retry(client: Anthropic, **kwargs: Any) -> Any:
    """Retry on rate limits and transient 5xx with exponential backoff."""
    last_exc: Exception | None = None
    for attempt in range(_MAX_RETRIES):
        try:
            return client.messages.create(**kwargs)
        except (RateLimitError,) as e:
            last_exc = e
        except APIStatusError as e:
            if e.status_code is None or e.status_code < 500:
                raise
            last_exc = e
        delay = _RETRY_BASE_DELAY * (2 ** attempt)
        time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def _extract_text(response: Any) -> str:
    parts: list[str] = []
    for block in response.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "\n".join(parts).strip()
