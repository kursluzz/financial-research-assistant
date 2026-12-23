"""Each model call logged with its node, tokens and outcome; the turn's usage added up."""

import logging

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from fin_assist.agent.graph import AgentSettings, build_graph, memory_checkpointer
from fin_assist.agent.session import Session, TurnResult
from fin_assist.agent.tools import Ledger, build_tools
from fin_assist.agent.usage import ModelCalls, outcome

from ...agent_fakes import INCOME_STATEMENT_HIT, FakeFiling, FakeWeb
from ...chat_fakes import ScriptedChatModel, asks, call, plan, says, scope

LOOKUP = "research and development total net sales"


def used(message: AIMessage, tokens_in: int, tokens_out: int) -> AIMessage:
    usage = {
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "total_tokens": tokens_in + tokens_out,
    }
    return message.model_copy(update={"usage_metadata": usage})


def ask(*script: AIMessage, question: str = "What did Apple spend on R&D?") -> TurnResult:
    model = ScriptedChatModel(script=list(script))
    tools = build_tools(FakeFiling({LOOKUP: [INCOME_STATEMENT_HIT]}), FakeWeb(), Ledger())
    graph = build_graph(model, tools, AgentSettings(), memory_checkpointer())
    return Session(graph, tool_rounds=6).ask(question)


def test_each_model_call_is_logged_with_its_node_tokens_and_outcome(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="fin_assist"):
        ask(
            used(scope("in_scope"), 1210, 18),
            used(plan(("document_qa", "find R&D")), 2540, 160),
            used(
                asks(call("document_qa", query=LOOKUP), call("document_qa", query=LOOKUP)),
                6880,
                210,
            ),
            used(says("R&D was $45,765 million [S1]."), 14300, 520),
        )
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("llm: ")]
    assert [line.split()[1] for line in lines] == ["guard", "plan", "agent", "agent"]
    assert "1,210 in / 18 out" in lines[0] and lines[0].endswith("-> in_scope")
    assert lines[1].endswith("-> 1 step")
    assert lines[2].endswith("-> document_qa x2")
    assert lines[3].endswith("-> answer (29 chars)")


def test_a_turn_adds_up_its_usage(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="fin_assist"):
        usage = ask(used(scope("out_of_scope"), 1000, 20), question="Bake a cake?").usage
    assert (usage.calls, usage.input_tokens, usage.output_tokens) == (1, 1000, 20)
    assert usage.seconds >= 0
    assert any(
        r.getMessage().startswith("usage: 1 model call, 1,000 input / 20 output tokens, ")
        for r in caplog.records
    )


def test_a_call_without_usage_counts_no_tokens() -> None:
    calls = ModelCalls()
    for message in (used(says("x"), 1000, 50), says("no usage")):
        calls.on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]))
    assert (calls.calls, calls.input_tokens, calls.output_tokens) == (2, 1000, 50)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (scope("conversation"), "conversation"),
        (plan(("document_qa", "a"), ("calculate", "b")), "2 steps"),
        (
            asks(call("web_search", query="x"), call("document_qa", query="y")),
            "web_search, document_qa",
        ),
        (says("Hello."), "answer (6 chars)"),
    ],
)
def test_the_outcome_of_a_call(message: AIMessage, expected: str) -> None:
    assert outcome(message) == expected
