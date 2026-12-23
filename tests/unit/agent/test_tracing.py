"""Tracing: off without keys, one trace per question, and never a reason for a turn to fail."""

from collections.abc import Generator, Sequence
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langfuse import Langfuse
from pydantic import ValidationError

from fin_assist.agent.graph import AgentSettings, build_graph, memory_checkpointer
from fin_assist.agent.session import Session
from fin_assist.agent.state import Status
from fin_assist.agent.tools import Ledger, build_tools
from fin_assist.agent.tracing import LangfuseTracer, NoTracer, TurnTrace, make_tracer
from fin_assist.config import Settings

from ...agent_fakes import INCOME_STATEMENT_HIT, FakeFiling, FakeWeb
from ...chat_fakes import ScriptedChatModel, asks, call, says

LOOKUP = "research and development"


class NodeRecorder(BaseCallbackHandler):
    """Collects the names of the runs LangChain reports, as a tracing handler would see them."""

    def __init__(self) -> None:
        self.runs: list[str] = []

    def on_chain_start(
        self, serialized: dict[str, Any], inputs: dict[str, Any], *, run_id: UUID, **kwargs: Any
    ) -> None:
        name = kwargs.get("name")
        if name:
            self.runs.append(str(name))


class RecordedTurn:
    def __init__(self, handler: BaseCallbackHandler) -> None:
        self.callbacks: Sequence[BaseCallbackHandler] = (handler,)
        self.url: str | None = "https://langfuse.example/trace/1"
        self.finished: tuple[Status, str | None, tuple[str, ...]] | None = None

    def finish(self, status: Status, answer: str | None, warnings: Sequence[str]) -> None:
        self.finished = (status, answer, tuple(warnings))


class RecordingTracer:
    def __init__(self) -> None:
        self.handler = NodeRecorder()
        self.turns: list[tuple[str, str, RecordedTurn]] = []

    @contextmanager
    def turn(self, question: str, session_id: str) -> Generator[TurnTrace]:
        recorded = RecordedTurn(self.handler)
        self.turns.append((question, session_id, recorded))
        yield recorded

    def flush(self) -> None:
        pass


def chat_session(tracer: Any) -> Session:
    model = ScriptedChatModel(
        script=[
            asks(call("document_qa", query=LOOKUP)),
            says("R&D was $45,765 million [S1]."),
            asks(call("document_qa", query=LOOKUP)),
            says("Again, R&D was $45,765 million [S1]."),
        ]
    )
    tools = build_tools(FakeFiling({LOOKUP: [INCOME_STATEMENT_HIT]}), FakeWeb(), Ledger())
    graph = build_graph(
        model, tools, AgentSettings(planning=False, guard=False), memory_checkpointer()
    )
    return Session(graph, tool_rounds=6, tracer=tracer)


def test_without_keys_tracing_is_off(clean_env: pytest.MonkeyPatch) -> None:
    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]
    assert isinstance(make_tracer(settings, name="ask", metadata={}), NoTracer)


def test_one_langfuse_key_without_the_other_is_refused(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
    with pytest.raises(ValidationError, match="LANGFUSE_SECRET_KEY"):
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]


def test_each_question_is_one_trace_in_the_session_s_conversation() -> None:
    tracer = RecordingTracer()
    session = chat_session(tracer)
    first = session.ask("What was R&D?")
    session.ask("And again?")
    assert [(q, s) for q, s, _ in tracer.turns] == [
        ("What was R&D?", session.thread_id),
        ("And again?", session.thread_id),
    ]
    turn = tracer.turns[0][2]
    assert turn.finished == ("answered", "R&D was $45,765 million [S1].", ())
    assert first.trace_url == "https://langfuse.example/trace/1"
    # The graph run reports its nodes to the trace's handler.
    assert {"agent", "tools", "validate", "finalize"} <= set(tracer.handler.runs)


def test_a_session_runs_unchanged_with_the_langfuse_tracer() -> None:
    client = Langfuse(
        public_key="pk-lf-test",
        secret_key="sk-lf-test",
        base_url="http://127.0.0.1:9",
        tracing_enabled=False,
    )
    tracer = LangfuseTracer(client, "pk-lf-test", name="ask", metadata={"model": "scripted"})
    result = chat_session(tracer).ask("What was R&D?")
    assert (result.status, result.answer) == ("answered", "R&D was $45,765 million [S1].")


def test_extra_callbacks_see_the_turn_next_to_the_tracer_s() -> None:
    tracer = RecordingTracer()
    extra = NodeRecorder()
    chat_session(tracer).ask("What was R&D?", callbacks=[extra])
    assert {"agent", "tools", "validate", "finalize"} <= set(extra.runs)
    assert {"agent", "tools", "validate", "finalize"} <= set(tracer.handler.runs)


def test_without_tracing_a_turn_answers_and_has_no_trace_link() -> None:
    result = chat_session(None).ask("What was R&D?")
    assert (result.status, result.answer) == ("answered", "R&D was $45,765 million [S1].")
    assert result.trace_url is None
