"""Thin wrapper over LiteLLM to call any supported provider with one interface."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import litellm


@dataclass(frozen=True)
class ModelCall:
    """One round-trip to the model. Stored verbatim in the trajectory log."""

    role: str
    content: str
    tool_calls: list[dict[str, Any]] | None = None
    latency_s: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class ModelClient:
    """Provider-agnostic chat client.

    Model strings follow LiteLLM conventions:
        openai/gpt-4o
        anthropic/claude-sonnet-4-6
        ollama/llama3.1:70b
    """

    def __init__(self, model: str, *, temperature: float = 0.0, max_tokens: int = 2048):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelCall:
        """Send a chat completion. Returns the assistant turn as a ModelCall."""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if tools:
            kwargs["tools"] = tools

        import time
        t0 = time.perf_counter()
        resp = litellm.completion(**kwargs)
        latency = time.perf_counter() - t0

        choice = resp.choices[0].message
        usage = getattr(resp, "usage", None)
        return ModelCall(
            role="assistant",
            content=choice.content or "",
            tool_calls=getattr(choice, "tool_calls", None),
            latency_s=latency,
            prompt_tokens=getattr(usage, "prompt_tokens", None) if usage else None,
            completion_tokens=getattr(usage, "completion_tokens", None) if usage else None,
        )
