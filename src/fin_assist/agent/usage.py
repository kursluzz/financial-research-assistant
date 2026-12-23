"""The model calls of a turn: one log line each, and the tokens they used in all.

A LangChain callback handler, so it sees every call the graph makes (the scope check, the
planner and the agent) with any provider: the token counts come from LangChain's
`usage_metadata`, which every chat model fills in the same way. The prompts themselves are not
logged; with tracing on, Langfuse keeps them.
"""

import logging
import threading
import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, LLMResult

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Usage:
    """What a turn's model calls used."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0

    def describe(self) -> str:
        calls = f"{self.calls} model call{'' if self.calls == 1 else 's'}"
        tokens = f"{self.input_tokens:,} input / {self.output_tokens:,} output tokens"
        return f"{calls}, {tokens}, {self.seconds:.1f} s"


class ModelCalls(BaseCallbackHandler):
    """Logs each model call with its graph node, model, tokens, time and outcome; adds them up."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started: dict[UUID, tuple[float, str, str]] = {}
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[BaseMessage]],
        *,
        run_id: UUID,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        meta: Mapping[str, Any] = metadata or {}
        node = str(meta.get("langgraph_node", "?"))
        model = str(meta.get("ls_model_name", "?"))
        with self._lock:
            self._started[run_id] = (time.monotonic(), node, model)

    def on_llm_end(self, response: LLMResult, *, run_id: UUID | None = None, **kwargs: Any) -> None:
        with self._lock:
            started = self._started.pop(run_id, None) if run_id is not None else None
        for generations in response.generations:
            for generation in generations:
                if not isinstance(generation, ChatGeneration):
                    continue
                message = generation.message
                usage = message.usage_metadata if isinstance(message, AIMessage) else None
                tokens_in = usage["input_tokens"] if usage else 0
                tokens_out = usage["output_tokens"] if usage else 0
                with self._lock:
                    self.calls += 1
                    self.input_tokens += tokens_in
                    self.output_tokens += tokens_out
                if started is not None and isinstance(message, AIMessage):
                    start, node, model = started
                    log.info(
                        "llm: %s %s %s in / %s out %.1f s -> %s",
                        node,
                        model,
                        f"{tokens_in:,}",
                        f"{tokens_out:,}",
                        time.monotonic() - start,
                        outcome(message),
                    )


def outcome(message: AIMessage) -> str:
    """What the model decided: the scope, the plan's length, the tools it called, or an answer."""
    calls = message.tool_calls
    if len(calls) == 1 and calls[0]["name"] == "ScopeCheck":
        return str(calls[0]["args"].get("scope", "?"))
    if len(calls) == 1 and calls[0]["name"] == "Plan":
        steps = len(calls[0]["args"].get("steps") or [])
        return f"{steps} step{'' if steps == 1 else 's'}"
    if calls:
        counts = Counter(call["name"] for call in calls)
        return ", ".join(name if n == 1 else f"{name} x{n}" for name, n in counts.items())
    return f"answer ({len(message.text):,} chars)"
