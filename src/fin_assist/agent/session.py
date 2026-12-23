# CompiledStateGraph.stream has a parameter typed `Command[Unknown]` in LangGraph 1.3, so strict
# mode reports calls to it; only that rule is relaxed, in this file.
# pyright: reportUnknownMemberType=false
"""A conversation with the agent: one LangGraph thread, one turn per question.

The CLI keeps one `Session` for its whole run. The graph's checkpointer (in memory) holds the
thread, so each question sees the earlier turns; nothing is kept after the process ends.
"""

import logging
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.runnables import RunnableConfig

from fin_assist.agent.citations import cited_ids
from fin_assist.agent.graph import Graph
from fin_assist.agent.state import Calculation, Plan, Source, Status, new_turn
from fin_assist.agent.tracing import NoTracer, Tracer
from fin_assist.agent.usage import ModelCalls, Usage

log = logging.getLogger(__name__)

# Called with each node's name and its state update while a turn runs (for progress output).
OnUpdate = Callable[[str, Any], None]


@dataclass(frozen=True)
class TurnResult:
    status: Status
    answer: str | None
    warnings: tuple[str, ...] = ()
    plan: Plan | None = None
    sources: Mapping[str, Source] = field(default_factory=dict[str, Source])
    calculations: Mapping[str, Calculation] = field(default_factory=dict[str, Calculation])
    trace_url: str | None = None  # the question's trace in Langfuse, when tracing is on
    usage: Usage = field(default_factory=Usage)  # the turn's model calls and tokens

    def cited_sources(self) -> list[Source]:
        """The sources the answer cites, in order of first citation."""
        return [self.sources[i] for i in cited_ids(self.answer or "") if i in self.sources]

    def cited_calculations(self) -> list[Calculation]:
        ids = cited_ids(self.answer or "")
        return [self.calculations[i] for i in ids if i in self.calculations]


class Session:
    def __init__(
        self,
        graph: Graph,
        *,
        tool_rounds: int,
        thread_id: str | None = None,
        tracer: Tracer | None = None,
    ) -> None:
        self.graph = graph
        self.tool_rounds = tool_rounds
        self.thread_id = thread_id or str(uuid.uuid4())
        self.tracer: Tracer = tracer or NoTracer()
        self.config: RunnableConfig = {
            "configurable": {"thread_id": self.thread_id},
            # Each tool round is two steps (agent, tools); the rest is a fixed handful.
            "recursion_limit": 2 * tool_rounds + 20,
            # The tool calls of one model turn run one after another, in the order asked, so the
            # same calls always get the same [S#] ids. Run in parallel they finish in any order.
            "max_concurrency": 1,
        }

    def ask(
        self,
        question: str,
        on_update: OnUpdate | None = None,
        *,
        callbacks: Sequence[BaseCallbackHandler] = (),
    ) -> TurnResult:
        """Run one turn and return how it ended.

        `callbacks` are LangChain callback handlers for this turn, next to the tracer's and the
        one that logs each model call and adds up the turn's tokens.
        """
        calls = ModelCalls()
        start = time.monotonic()
        with self.tracer.turn(question, self.thread_id) as trace:
            handlers = [*trace.callbacks, calls, *callbacks]
            config: RunnableConfig = {**self.config, "callbacks": handlers}
            for chunk in self.graph.stream(new_turn(question), config, stream_mode="updates"):
                if on_update is not None:
                    for node, update in chunk.items():
                        on_update(node, update)
            values = self.graph.get_state(self.config).values
            result = TurnResult(
                status=values["status"],
                answer=values["answer"],
                warnings=tuple(values["warnings"]),
                plan=values["plan"],
                sources=values["sources"],
                calculations=values["calculations"],
                trace_url=trace.url,
                usage=Usage(
                    calls.calls,
                    calls.input_tokens,
                    calls.output_tokens,
                    round(time.monotonic() - start, 1),
                ),
            )
            log.info("usage: %s", result.usage.describe())
            trace.finish(result.status, result.answer, result.warnings)
        return result
