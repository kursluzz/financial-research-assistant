"""Answer evaluation: the checks, the cost and token count, saved runs and the report."""

from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from fin_assist.agent.graph import AgentSettings, build_graph, memory_checkpointer
from fin_assist.agent.session import Session, TurnResult
from fin_assist.agent.state import Source
from fin_assist.agent.tools import Ledger, build_tools
from fin_assist.evals import answers
from fin_assist.evals.answers import AnswerQuestion, Candidate, Run, Summary, UsageCounter

from ...agent_fakes import INCOME_STATEMENT_HIT, FakeFiling, FakeWeb
from ...chat_fakes import ScriptedChatModel, asks, call, says

LOOKUP = "research and development"
CHEAP = Candidate("cheap", "Cheap", "bedrock", "cheap-model", input_price=0.5, output_price=2.0)
BASE = Candidate(
    "base", "Base", "bedrock", "base-model", input_price=3, output_price=15, baseline=True
)
RND = AnswerQuestion(
    "rnd",
    "What was R&D?",
    figures=(r"45,765",),
    sections=("Item 8",),
    tools=("document_qa",),
)
FILING = Source("S1", "filing", "Income", "Part II > Item 8. Financial Statements, p. 32", "...")
WEB = Source("S2", "web", "Quote", "https://example.com/aapl", "...", url="https://example.com")


def session(*script: AIMessage) -> Session:
    model = ScriptedChatModel(script=list(script))
    tools = build_tools(FakeFiling({LOOKUP: [INCOME_STATEMENT_HIT]}), FakeWeb(), Ledger())
    graph = build_graph(
        model, tools, AgentSettings(planning=False, guard=False), memory_checkpointer()
    )
    return Session(graph, tool_rounds=6)


def result(answer: str, *sources: Source, status: str = "answered") -> TurnResult:
    return TurnResult(status=status, answer=answer, sources={s.id: s for s in sources})  # pyright: ignore[reportArgumentType]


def test_a_question_gets_only_the_checks_it_asks_for() -> None:
    assert RND.checks() == ("status", "figures", "sections", "tools")
    assert AnswerQuestion("x", "?", web_source=True, not_found=True).checks() == (
        "status",
        "web source",
        "not found",
    )


def test_every_check_passes_on_a_matching_answer() -> None:
    checks = answers.check(RND, result("R&D was $45,765 million [S1].", FILING), ["document_qa"])
    assert checks == {"status": True, "figures": True, "sections": True, "tools": True}


def test_each_check_fails_on_its_own() -> None:
    wrong = answers.check(RND, result("R&D was $45 billion [S2].", WEB, status="partial"), [])
    assert wrong == {"status": False, "figures": False, "sections": False, "tools": False}


def test_an_uncited_source_does_not_count_for_sections() -> None:
    checks = answers.check(RND, result("R&D was $45,765 million.", FILING), ["document_qa"])
    assert checks["sections"] is False


def test_web_source_and_not_found() -> None:
    question = AnswerQuestion("q", "?", web_source=True, not_found=True)
    checks = answers.check(
        question, result("The filing does not report Antarctica; see [S2].", WEB), []
    )
    assert checks == {"status": True, "web source": True, "not found": True}
    said = answers.check(question, result("Antarctica brought $5 billion [S1].", FILING), [])
    assert said == {"status": True, "web source": False, "not found": False}


def test_mentions_are_case_insensitive_patterns_that_must_all_match() -> None:
    question = AnswerQuestion("q", "?", mentions=(r"\bnot\b[^.]{0,40}\brank", "memory"))
    assert question.checks() == ("status", "mentions")
    said = result("The filing does not rank them. Memory costs rose [S1].", FILING)
    assert answers.check(question, said, []) == {"status": True, "mentions": True}
    half = result("Memory costs rose [S1].", FILING)
    assert answers.check(question, half, [])["mentions"] is False


def test_the_report_shows_only_the_questions_that_were_run() -> None:
    run = Run("rnd", "answered", "R&D [S1].", {"status": True}, 1, 1, 0.1, 1.0)
    summary = Summary(CHEAP, "2026-12-23", (run,))
    other = AnswerQuestion("other", "Never asked?")
    text = answers.report([summary], [RND, other])
    assert "`rnd`" in text
    assert "`other`" not in text


def test_cost_is_tokens_at_the_list_price() -> None:
    assert CHEAP.cost(1_000_000, 100_000) == pytest.approx(0.5 + 0.2)


def test_the_usage_counter_adds_every_model_call() -> None:
    counter = UsageCounter()
    for tokens in ((1000, 50), (2000, 70)):
        message = AIMessage(
            "x",
            usage_metadata={
                "input_tokens": tokens[0],
                "output_tokens": tokens[1],
                "total_tokens": sum(tokens),
            },
        )
        counter.on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]))
    counter.on_llm_end(LLMResult(generations=[[ChatGeneration(message=AIMessage("no usage"))]]))
    assert (counter.input_tokens, counter.output_tokens) == (3000, 120)


def test_ask_runs_the_agent_and_records_its_tool_calls() -> None:
    run = answers.ask(
        session(asks(call("document_qa", query=LOOKUP)), says("R&D was $45,765 million [S1].")),
        RND,
        CHEAP,
    )
    assert (run.status, run.passed, run.tool_calls, run.corrections) == (
        "answered",
        True,
        ["document_qa"],
        0,
    )


def test_a_failure_inside_the_run_is_recorded_not_raised() -> None:
    run = answers.ask(session(), RND, CHEAP)  # the model has nothing scripted: it raises
    assert run.status == "failed"
    assert run.passed is False
    assert run.warnings[0].startswith("error: AssertionError")


def test_a_throttled_answer_is_asked_again_after_a_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    throttled = Run(
        "rnd", "failed", None, {"status": False}, warnings=["ThrottlingException (HTTP 429)"]
    )
    good = Run("rnd", "answered", "R&D [S1].", {"status": True})
    other_failure = Run("rnd", "failed", None, {"status": False}, warnings=["no plan"])
    replies = [throttled, throttled, good, other_failure]
    monkeypatch.setattr(answers, "ask", lambda *args: replies.pop(0))  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    waits: list[float] = []
    runs = answers.run(lambda: session(), [RND, RND], CHEAP, pause=5, sleep=waits.append)
    assert [(r.status, r.throttled) for r in runs] == [("answered", 2), ("failed", 0)]
    assert waits == [60, 60, 5, 5]


def test_runs_are_saved_and_read_back(tmp_path: Path) -> None:
    runs = [Run("rnd", "answered", "R&D [S1].", {"status": True}, 10, 2, 0.01, 3.0)]
    answers.save(tmp_path / "cheap.json", CHEAP, runs, date="2026-12-23")
    assert answers.load_runs(tmp_path / "cheap.json") == ("2026-12-23", runs)
    found = answers.summaries([BASE, CHEAP], tmp_path)
    assert [s.candidate.name for s in found] == ["cheap"]


def test_the_report_ranks_by_pass_rate_then_cost_and_lists_failures() -> None:
    other = AnswerQuestion("other", "?")
    base = Summary(
        BASE,
        "2026-12-23",
        (
            Run("rnd", "answered", "a", {"status": True}, cost=0.40, seconds=40),
            Run("other", "answered", "a", {"status": True}, cost=0.20, seconds=20),
        ),
    )
    cheap = Summary(
        CHEAP,
        "2026-12-23",
        (
            Run("rnd", "answered", "a", {"status": True}, cost=0.02, seconds=10),
            Run(
                "other",
                "partial",
                "a",
                {"status": False},
                cost=0.04,
                seconds=30,
                warnings=["'5%' has no citation"],
            ),
        ),
    )
    text = answers.report([cheap, base], [RND, other], header="Header.\n")
    rows = [
        line
        for line in text.splitlines()
        if line.startswith("| Base") or line.startswith("| Cheap")
    ]
    assert rows[0].startswith("| Base (baseline) | bedrock | 3 / 15 | 2/2 | 100% | 2 / 0 / 0")
    assert "$0.3000 | 100% | 30 s" in rows[0]
    assert rows[1].startswith(
        "| Cheap | bedrock | 0.5 / 2 | 1/2 | 50% | 1 / 1 / 0 / 0 | $0.0300 | 10%"
    )
    assert "| `other` | pass | fail (status) |" in text
    assert "- Cheap, `other`: status (partial). '5%' has no citation" in text


def test_the_question_and_model_files_load() -> None:
    questions = answers.load_questions(Path("tests/eval/answer_questions.toml"))
    candidates = answers.load_candidates(Path("tests/eval/models.toml"))
    assert {q.example for q in questions} >= {1, 2}
    assert sum(c.baseline for c in candidates) == 1
    assert all(c.input_price > 0 and c.output_price > 0 for c in candidates)


def test_no_tools() -> None:
    question = AnswerQuestion("hi", "Hi!", statuses=("answered",), no_tools=True)
    assert question.checks() == ("status", "no tools")
    assert answers.check(question, result("Hello."), []) == {"status": True, "no tools": True}
    assert answers.check(question, result("Hello."), ["web_search"])["no tools"] is False


def test_a_declined_question() -> None:
    question = AnswerQuestion(
        "cake", "How do I bake a cake?", statuses=("declined",), no_tools=True
    )
    declined = result("I can only help with questions about companies.", status="declined")
    assert all(answers.check(question, declined, []).values())
