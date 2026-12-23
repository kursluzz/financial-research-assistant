"""The graph with a scripted model and fake tools: routing, budget, validation and statuses."""

import itertools
import logging
import time
from collections.abc import Sequence
from datetime import date
from typing import Literal

import pytest
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from fin_assist.agent.graph import AgentSettings, build_graph, memory_checkpointer
from fin_assist.agent.history import FEEDBACK
from fin_assist.agent.session import Session
from fin_assist.agent.tools import Ledger, build_tools
from fin_assist.retrieval.search import Hit

from ...agent_fakes import INCOME_STATEMENT_HIT, RISK_HITS, FakeFiling, FakeWeb
from ...chat_fakes import ScriptedChatModel, asks, call, client_error, plan, says, scope

QUESTION = "What share of net sales did Apple spend on R&D?"
LOOKUP = "research and development total net sales"
ANSWER = "R&D was $45,765 million [S1], 9.56% of total net sales [C1]."


class SlowFiling(FakeFiling):
    """A filing whose search for one query takes a while."""

    def __init__(self, results: dict[str, list[Hit]], slow: str) -> None:
        super().__init__(results)
        self.slow = slow

    def search(
        self, query: str, *, items: Sequence[str] = (), kind: Literal["text", "table"] | None = None
    ) -> list[Hit]:
        if query == self.slow:
            time.sleep(0.2)
        return super().search(query, items=items, kind=kind)


def session(
    *script: AIMessage | BaseException,
    planning: bool = True,
    guard: bool = False,
    rounds: int = 6,
    filing: FakeFiling | None = None,
) -> tuple[ScriptedChatModel, Session, FakeFiling]:
    filing = filing or FakeFiling({LOOKUP: [INCOME_STATEMENT_HIT], "risks": RISK_HITS})
    model = ScriptedChatModel(script=list(script))
    tools = build_tools(filing, FakeWeb(), Ledger())
    settings = AgentSettings(planning=planning, guard=guard, tool_rounds=rounds)
    graph = build_graph(model, tools, settings, memory_checkpointer())
    return model, Session(graph, tool_rounds=rounds), filing


def lookup() -> AIMessage:
    return asks(call("document_qa", query=LOOKUP, kind="table"))


def share() -> AIMessage:
    return asks(
        call(
            "calculate",
            operation="percentage",
            inputs=["fact:f-91", "cell:t00519/r1/c3"],
            description="R&D as a percentage of total net sales, 2026",
        )
    )


def system_prompt(model: ScriptedChatModel, call_index: int) -> str:
    first = model.calls[call_index][0]
    assert isinstance(first, SystemMessage)
    return first.text


def test_with_planning_the_plan_comes_first_and_guides_the_agent() -> None:
    model, chat, _ = session(
        plan(("document_qa", "find R&D and net sales"), ("calculate", "R&D share")),
        lookup(),
        share(),
        says(ANSWER),
    )
    result = chat.ask(QUESTION)
    assert result.status == "answered"
    assert result.plan is not None and [s.tool for s in result.plan.steps] == [
        "document_qa",
        "calculate",
    ]
    assert model.structured_method == "function_calling"  # not json_schema, per the spike
    assert "Never plan a filing search for another company" in system_prompt(model, 0)
    assert "1. document_qa: find R&D and net sales" in system_prompt(model, 1)


def test_the_prompts_give_the_model_today_s_date() -> None:
    model = ScriptedChatModel(script=[plan(), says("Hello.")])
    tools = build_tools(FakeFiling({}), FakeWeb(), Ledger())
    settings = AgentSettings(guard=False, today=date(2026, 12, 22))
    chat = Session(build_graph(model, tools, settings, memory_checkpointer()), tool_rounds=6)
    chat.ask("Hi")
    assert "Today is December 22, 2026" in system_prompt(model, 0)  # the planner
    assert "Today is December 22, 2026" in system_prompt(model, 1)  # the agent


def test_without_planning_the_graph_starts_at_the_agent() -> None:
    model, chat, _ = session(lookup(), share(), says(ANSWER), planning=False)
    result = chat.ask(QUESTION)
    assert (result.status, result.plan) == ("answered", None)
    assert "You are a financial research assistant" in system_prompt(model, 0)
    assert "plan" not in chat.graph.get_graph().nodes


def test_the_tools_stay_bound_to_the_agent_model() -> None:
    model, _, _ = session()
    assert ["document_qa", "web_search", "calculate"] in model.bindings
    assert ["Plan"] in model.bindings  # the planner's structured output


def test_several_tool_rounds_and_parallel_calls_in_one_round() -> None:
    both = asks(
        call("document_qa", query="risks", items=["1A"]),
        call("document_qa", query=LOOKUP, kind="table"),
    )
    answer = "Apple must keep introducing products [S2]. R&D was 9.56% of net sales [C1]."
    # The first search is the slow one: run in parallel, the second would take S1 to S1.
    filing = SlowFiling({LOOKUP: [INCOME_STATEMENT_HIT], "risks": RISK_HITS}, slow="risks")
    _, chat, _ = session(both, share(), says(answer), planning=False, filing=filing)
    result = chat.ask(QUESTION)
    assert result.status == "answered"
    by_chunk = {source.chunk_id: source.id for source in result.sources.values()}
    assert by_chunk == {"c0048": "S1", "c0055": "S2", "c0089": "S3", "c0201": "S4"}  # call order
    assert len(filing.queries) == 2
    state = chat.graph.get_state(chat.config).values
    assert state["tool_rounds"] == 2


def test_after_the_budget_the_model_is_told_to_answer_from_what_it_has() -> None:
    model, chat, _ = session(lookup(), share(), says(ANSWER), planning=False, rounds=2)
    result = chat.ask(QUESTION)
    assert result.status == "answered"
    assert "Tool budget used" not in model.calls[1][-1].text
    assert "All 2 tool rounds for this question are used" in model.calls[2][-1].text


def test_each_model_call_of_a_turn_extends_the_one_before() -> None:
    # Claude 5 models bind their thinking blocks to the conversation before them: a call that
    # changes the system prompt or an earlier message is refused (HTTP 400). So the budget note
    # and the correction are appended, never written into what was sent before.
    wrong = "R&D was about 9.6% of total net sales."
    model, chat, _ = session(lookup(), share(), says(wrong), says(ANSWER), planning=False, rounds=2)
    assert chat.ask(QUESTION).status == "answered"

    def shown(messages: Sequence[BaseMessage]) -> list[tuple[str, str, str | None]]:
        return [(m.type, m.text, m.name) for m in messages]

    calls = [shown(messages) for messages in model.calls]
    assert len(calls) == 4  # two tool rounds, the uncited answer, the corrected one
    for before, after in itertools.pairwise(calls):
        assert after[: len(before)] == before
    assert "Tool budget used" in calls[2][-1][1]  # the note, once, at the end
    assert sum("Tool budget used" in text for _, text, _ in calls[3]) == 1


def test_a_tool_call_after_the_budget_is_not_run_and_the_turn_is_exhausted() -> None:
    model, chat, filing = session(lookup(), lookup(), lookup(), planning=False, rounds=2)
    result = chat.ask(QUESTION)
    assert (result.status, result.answer) == ("exhausted", None)
    assert "tool budget (2 rounds) was used up" in result.warnings[0]
    assert len(filing.queries) == 2  # the guard: the third call never ran
    assert model.script == []


def test_a_planner_provider_error_fails_the_turn() -> None:
    model, chat, _ = session(client_error("ThrottlingException", 429))
    result = chat.ask(QUESTION)
    assert (result.status, result.answer) == ("failed", None)
    assert "Planning failed: ThrottlingException (HTTP 429)" in result.warnings[0]
    assert len(model.calls) == 1  # no unplanned run after a planner failure


def test_an_invalid_plan_fails_the_turn() -> None:
    too_long = plan(*[("document_qa", f"step {n}") for n in range(6)])
    _, chat, _ = session(too_long)
    result = chat.ask(QUESTION)
    assert result.status == "failed"
    assert "the model's plan is not valid" in result.warnings[0]


@pytest.mark.parametrize(
    "reply",
    [
        asks(call("document_qa", query="net sales")),  # LangChain's parser refuses it
        KeyError("document_qa"),  # how the langchain-aws parser refuses it
    ],
)
def test_a_planner_reply_calling_a_tool_instead_of_planning_fails_the_turn(
    reply: AIMessage | Exception,
) -> None:
    model, chat, _ = session(reply)
    result = chat.ask(QUESTION)
    assert (result.status, result.answer) == ("failed", None)
    assert "the model's plan is not valid" in result.warnings[0]
    assert "document_qa" in result.warnings[0]
    assert len(model.calls) == 1


def test_a_planner_reply_without_a_plan_fails_the_turn() -> None:
    _, chat, _ = session(says("I would search the filing."))
    result = chat.ask(QUESTION)
    assert result.status == "failed"
    assert "returned no plan" in result.warnings[0]


def test_an_agent_provider_error_fails_the_turn() -> None:
    _, chat, _ = session(lookup(), client_error("AccessDeniedException", 403), planning=False)
    result = chat.ask(QUESTION)
    assert (result.status, result.answer) == ("failed", None)
    assert "AccessDeniedException (HTTP 403)" in result.warnings[0]


def test_a_tool_error_goes_back_to_the_model() -> None:
    bad = asks(call("document_qa", query="risks", items=["99"]))
    _, chat, _ = session(
        bad,
        asks(call("document_qa", query="risks")),
        says("Apple faces risks [S1]."),
        planning=False,
    )
    result = chat.ask("What risks?")
    assert result.status == "answered"
    messages = chat.graph.get_state(chat.config).values["messages"]
    errors = [m for m in messages if isinstance(m, ToolMessage) and m.status == "error"]
    assert len(errors) == 1 and "no Item 99" in errors[0].text


def test_a_tool_error_is_logged_as_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    bad = asks(call("document_qa", query="risks", items=["99"]))
    _, chat, _ = session(bad, says("I could not search the filing."), planning=False)
    with caplog.at_level(logging.INFO, logger="fin_assist"):
        chat.ask("What risks?")
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1 and "no Item 99" in warnings[0].getMessage()
    assert any("turn answered" in r.getMessage() for r in caplog.records)


def test_information_not_in_the_filing_or_on_the_web_is_answered_as_not_found() -> None:
    model, chat, _ = session(
        asks(
            call("document_qa", query="revenue from Antarctica"),
            call("web_search", query="Apple revenue Antarctica"),
        ),
        says("Neither Apple's 10-K nor the web search reports revenue from Antarctica."),
        planning=False,
    )
    result = chat.ask("How much revenue did Apple make in Antarctica?")
    assert (result.status, result.warnings) == ("answered", ())
    assert len(model.calls) == 2  # no correction: an answer without sources or figures passes


def test_an_answer_that_fails_validation_is_corrected_once() -> None:
    uncited = "R&D was $45,765 million [S1], about 9.6% of total net sales."
    model, chat, _ = session(lookup(), says(uncited), share(), says(ANSWER), planning=False)
    result = chat.ask(QUESTION)
    assert result.status == "answered"
    assert result.answer == ANSWER
    messages = chat.graph.get_state(chat.config).values["messages"]
    feedback = [m for m in messages if isinstance(m, HumanMessage) and m.name == FEEDBACK]
    assert len(feedback) == 1
    assert "'9.6%' is not stated in [S1]" in feedback[0].text
    assert "1 tool rounds left" not in feedback[0].text and "5 tool rounds left" in feedback[0].text
    assert feedback[0] in model.calls[2]  # the correction call saw the feedback


def test_an_answer_still_wrong_after_correction_is_partial_with_warnings() -> None:
    wrong = "R&D was about 9.6% of total net sales [S1]."
    model, chat, _ = session(lookup(), says(wrong), says(wrong), planning=False)
    result = chat.ask(QUESTION)
    assert (result.status, result.answer) == ("partial", wrong)
    assert any("'9.6%' is not stated in [S1]" in warning for warning in result.warnings)
    assert len(model.calls) == 3  # one correction, no loop
    assert model.script == []


def test_no_answer_even_after_the_correction_fails_the_turn() -> None:
    model, chat, _ = session(lookup(), says(""), says(" "), planning=False)
    result = chat.ask(QUESTION)
    assert (result.status, result.answer) == ("failed", None)
    assert result.warnings == ("The model gave no answer, also when asked again.",)
    assert len(model.calls) == 3


def test_a_budget_spent_while_correcting_keeps_the_earlier_answer_as_partial() -> None:
    wrong = "R&D was about 9.6% of total net sales [S1]."
    _, chat, _ = session(lookup(), says(wrong), lookup(), planning=False, rounds=1)
    result = chat.ask(QUESTION)
    assert (result.status, result.answer) == ("partial", wrong)
    assert "while the answer was being corrected" in result.warnings[-1]


def test_a_session_keeps_earlier_turns_in_short_and_starts_each_turn_clean() -> None:
    model, chat, _ = session(
        lookup(),
        share(),
        says(ANSWER),
        asks(call("document_qa", query="risks")),
        says("Apple must keep introducing new products [S3]."),
        planning=False,
    )
    first = chat.ask(QUESTION)
    second = chat.ask("And its main risks?")
    assert (first.status, second.status) == ("answered", "answered")
    assert sorted(second.sources) == ["S2", "S3", "S4"]  # this turn's only; ids continue
    assert second.calculations == {}
    sent = model.calls[3]  # the second turn's first call
    assert [type(m).__name__ for m in sent] == [
        "SystemMessage",
        "HumanMessage",
        "AIMessage",
        "HumanMessage",
    ]
    assert sent[2].text == ANSWER  # the earlier answer, without its tool calls


def test_an_earlier_turn_s_citation_is_not_valid_in_a_new_turn() -> None:
    repeated = "As said, R&D was $45,765 million [S1]."
    _, chat, _ = session(
        lookup(), share(), says(ANSWER), says(repeated), says(repeated), planning=False
    )
    chat.ask(QUESTION)
    result = chat.ask("Repeat the R&D figure.")
    assert result.status == "partial"
    assert any("[S1] is not a source of this turn" in w for w in result.warnings)


def test_a_turn_stopped_with_ctrl_c_leaves_the_session_usable() -> None:
    _, chat, _ = session(
        lookup(), KeyboardInterrupt(), lookup(), share(), says(ANSWER), planning=False
    )
    with pytest.raises(KeyboardInterrupt):
        chat.ask(QUESTION)
    result = chat.ask(QUESTION)
    assert result.status == "answered"


# The scope check (guard): what the assistant answers at all.

DECLINED = "I can only help with questions about companies"


def test_an_out_of_scope_question_is_declined_with_one_model_call() -> None:
    model, chat, filing = session(scope("out_of_scope"), guard=True)
    result = chat.ask("How do I bake a chocolate cake?")
    assert result.status == "declined"
    assert result.answer is not None and result.answer.startswith(DECLINED)
    assert result.plan is None and result.warnings == ()
    assert len(model.calls) == 1 and filing.queries == []
    assert "out_of_scope" in system_prompt(model, 0)
    assert model.structured_method == "function_calling"


def test_a_greeting_goes_to_the_agent_without_a_plan() -> None:
    hello = "Hello! I answer questions about Apple's 10-K for fiscal 2026."
    model, chat, _ = session(scope("conversation"), says(hello), guard=True)
    result = chat.ask("Hi!")
    assert (result.status, result.answer, result.plan) == ("answered", hello, None)
    assert "You are a financial research assistant" in system_prompt(model, 1)


def test_an_in_scope_question_is_planned_and_answered() -> None:
    model, chat, _ = session(
        scope("in_scope"),
        plan(("document_qa", "find R&D")),
        lookup(),
        share(),
        says(ANSWER),
        guard=True,
    )
    result = chat.ask(QUESTION)
    assert result.status == "answered" and result.plan is not None
    assert "Never plan a filing search for another company" in system_prompt(model, 1)


def test_without_planning_an_in_scope_question_goes_to_the_agent() -> None:
    model, chat, _ = session(
        scope("in_scope"), lookup(), share(), says(ANSWER), guard=True, planning=False
    )
    assert chat.ask(QUESTION).status == "answered"
    assert "You are a financial research assistant" in system_prompt(model, 1)


def test_the_scope_check_reads_the_earlier_turns() -> None:
    model, chat, _ = session(
        scope("in_scope"),
        lookup(),
        share(),
        says(ANSWER),
        scope("in_scope"),
        says("Microsoft is not in the filing."),
        guard=True,
        planning=False,
    )
    chat.ask(QUESTION)
    chat.ask("And Microsoft's?")
    guard_call = model.calls[4]
    assert [m.text for m in guard_call[1:]] == [QUESTION, ANSWER, "And Microsoft's?"]


def test_a_declined_turn_is_part_of_the_conversation() -> None:
    model, chat, _ = session(
        scope("out_of_scope"), scope("in_scope"), says("Hello again."), guard=True, planning=False
    )
    chat.ask("Write me a poem.")
    chat.ask("Hi")
    agent_call = model.calls[2]
    assert agent_call[1].text == "Write me a poem."
    assert agent_call[2].text.startswith(DECLINED)


def test_a_failed_scope_check_lets_the_question_through(caplog: pytest.LogCaptureFixture) -> None:
    _, chat, _ = session(
        client_error("ThrottlingException", 429), says("Hello."), guard=True, planning=False
    )
    with caplog.at_level(logging.WARNING):
        result = chat.ask("Hi")
    assert result.status == "answered"
    assert "scope check failed" in caplog.text


def test_an_invalid_scope_reply_lets_the_question_through() -> None:
    _, chat, _ = session(
        asks(call("ScopeCheck", scope="maybe")), says("Hello."), guard=True, planning=False
    )
    assert chat.ask("Hi").status == "answered"


def test_without_the_guard_there_is_no_scope_check() -> None:
    _, chat, _ = session(plan(), says("Hello."))
    assert "guard" not in chat.graph.get_graph().nodes
    _, chat, _ = session(says("Hello."), guard=True)
    assert "guard" in chat.graph.get_graph().nodes
