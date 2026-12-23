"""The two questions of the assignment, end to end through `fin-assist ask`.

The model is scripted and the filing and the web are fakes, so nothing calls a provider; the
rest is the real path: CLI, session, graph (the scope check included), tools, `calculate` and the
citation check.
"""

from collections.abc import Generator, Iterator
from contextlib import contextmanager
from decimal import Decimal

import pytest

from fin_assist import cli
from fin_assist.agent import runtime
from fin_assist.agent.graph import AgentSettings, build_graph, memory_checkpointer
from fin_assist.agent.session import Session, TurnResult
from fin_assist.agent.tools import Ledger, build_tools
from fin_assist.config import Settings

from ..agent_fakes import (
    GROSS_MARGIN_HITS,
    INCOME_STATEMENT_HIT,
    MICROSOFT_MARGIN,
    RISK_HITS,
    FakeFiling,
    FakeWeb,
)
from ..chat_fakes import ScriptedChatModel, asks, call, plan, says, scope

QUESTION_1 = (
    "What are Apple's top 3 risk factors mentioned in their latest 10-K, and what percentage of "
    "total revenue did they spend on R&D?"
)
QUESTION_2 = (
    "How does Apple's gross margin compare to Microsoft's current gross margin, and what reasons "
    "does Apple cite in their 10-K for any margin pressure?"
)

OFF_TOPIC = "How do I bake a chocolate cake?"

FILING = {
    "risk factors": RISK_HITS,
    "research and development total net sales": [INCOME_STATEMENT_HIT],
    "gross margin total net sales": [INCOME_STATEMENT_HIT],
    "gross margin pressure": GROSS_MARGIN_HITS,
}
WEB = {"Microsoft gross margin fiscal 2026": [MICROSOFT_MARGIN]}

ANSWER_1 = """Apple's 10-K does not rank its risk factors. These three are chosen because the \
filing describes them as affecting the whole business:

1. International operations and supply chain: most net sales come from outside the U.S., and \
the supply chain depends on facilities abroad [S1].
2. Competition: Apple must keep introducing new products, services and technologies [S2].
3. Gross margin volatility: margins vary across products, services, segments and channels [S3].

Apple spent $45,765 million on research and development in fiscal 2026 [S4], which is 9.56% of \
total net sales of $478,834 million [C1]."""

ANSWER_2_UNCHECKED = """Apple's gross margin was 48.8% of net sales in fiscal 2026 [C1]. \
Microsoft's was 68.8% in its fiscal 2026 [S2], about 20 points higher.

Apple cites higher costs, including memory, as pressure on its Products gross margin, partly \
offset by product mix and tariff refunds [S4]."""

ANSWER_2 = """Apple's gross margin was 48.8% of total net sales in fiscal 2026 (year ended \
September 26, 2026) [C1]. According to a web source, Microsoft's gross margin was 68.8% in its \
fiscal 2026, which ended June 30, 2026 [S2]. Microsoft's margin is about 20 percentage points \
higher [C2]; that gap rests on the web figure, and the fiscal years end on different dates.

The reasons Apple's 10-K gives for margin pressure:

- Higher costs, including memory, which partly offset the gains in Products gross margin from \
product mix and tariff refunds [S4].
- Gross margins vary across products, services, segments and channels and can change over \
time [S3]."""


def scripts() -> dict[str, list[object]]:
    return {
        QUESTION_1: [
            scope("in_scope"),
            plan(
                ("document_qa", "Find the risk factors in Item 1A"),
                ("document_qa", "Find R&D expense and total net sales"),
                ("calculate", "R&D as a percentage of total net sales"),
            ),
            asks(
                call("document_qa", query="risk factors", items=["1A"]),
                call("document_qa", query="research and development total net sales", items=["8"]),
            ),
            asks(
                call(
                    "calculate",
                    operation="percentage",
                    inputs=["fact:f-91", "fact:f-76"],
                    description="R&D as a percentage of total net sales, fiscal 2026",
                )
            ),
            says(ANSWER_1),
        ],
        QUESTION_2: [
            scope("in_scope"),
            plan(
                ("document_qa", "Find Apple's gross margin and net sales"),
                ("web_search", "Find Microsoft's current gross margin"),
                ("document_qa", "Find the reasons Apple gives for margin pressure"),
                ("calculate", "Apple's gross margin percentage"),
            ),
            asks(
                call("document_qa", query="gross margin total net sales", items=["8"]),
                call("web_search", query="Microsoft gross margin fiscal 2026"),
                call("document_qa", query="gross margin pressure", items=["7"]),
            ),
            asks(
                call(
                    "calculate",
                    operation="percentage",
                    inputs=["cell:t00519/r3/c3", "cell:t00519/r1/c3"],
                    description="Apple gross margin percentage, fiscal 2026",
                )
            ),
            says(ANSWER_2_UNCHECKED),  # the gap to Microsoft is not computed: sent back
            asks(
                call(
                    "calculate",
                    operation="difference",
                    inputs=["quote:S2/68.8%", "calc:C1"],
                    description="Microsoft gross margin minus Apple gross margin, fiscal 2026",
                )
            ),
            says(ANSWER_2),
        ],
        OFF_TOPIC: [scope("out_of_scope")],
    }


class Run:
    """What one CLI run left behind: the model's calls, the fakes' queries, the result."""

    def __init__(self) -> None:
        self.model = ScriptedChatModel()
        self.filing = FakeFiling(FILING)
        self.web = FakeWeb(WEB)
        self.results: list[TurnResult] = []


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch) -> Iterator[Run]:
    """`fin-assist ask` with the scripted model and the fakes in place of Bedrock and Postgres."""
    state = Run()

    @contextmanager
    def fake_session(
        settings: Settings, *, planning: bool | None = None, command: str = "ask"
    ) -> Generator[Session]:
        config = AgentSettings(planning=True if planning is None else planning)
        tools = build_tools(state.filing, state.web, Ledger())
        graph = build_graph(state.model, tools, config, memory_checkpointer())
        session = Session(graph, tool_rounds=config.tool_rounds)
        ask = session.ask

        def recording_ask(question: str, on_update: object = None) -> TurnResult:
            state.model.script = list(scripts()[question])
            result = ask(question, on_update)  # pyright: ignore[reportArgumentType]
            state.results.append(result)
            return result

        session.ask = recording_ask  # type: ignore[method-assign]
        yield session

    monkeypatch.setattr(runtime, "open_session", fake_session)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(_env_file=None))  # pyright: ignore[reportCallIssue]
    yield state


def test_question_1_risk_factors_and_r_and_d_share(
    run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["ask", QUESTION_1]) == 0
    out, err = capsys.readouterr()
    [result] = run.results

    assert result.status == "answered"
    assert result.answer == ANSWER_1
    assert [s.chunk_id for s in result.cited_sources()] == ["c0048", "c0055", "c0089", "c0201"]
    [calculation] = result.cited_calculations()
    assert calculation.result == Decimal(45765) / Decimal(478834) * 100
    assert calculation.display == "9.56%"
    assert [(i.reference, i.source_id, i.page) for i in calculation.inputs] == [
        ("fact:f-91", "S4", 32),
        ("fact:f-76", "S4", 32),
    ]
    # Both document searches ran, in Item 1A and in the financial statements; no web search.
    assert [(q, items) for q, items, _ in run.filing.queries] == [
        ("risk factors", ("1A",)),
        ("research and development total net sales", ("8",)),
    ]
    assert run.web.queries == []

    assert ANSWER_1 in out
    assert "[S4] Apple 10-K FY2026: Part II > Item 8. Financial Statements" in out
    assert "[C1] R&D as a percentage of total net sales, fiscal 2026 = 9.56% (a / b * 100)" in out
    assert "Status: answered" in out
    assert "-> calculate(" in err and "citation check: passed" in err


def test_question_2_gross_margin_against_microsoft_and_margin_pressure(
    run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["ask", QUESTION_2]) == 0
    out, err = capsys.readouterr()
    [result] = run.results

    assert result.status == "answered"
    assert result.answer == ANSWER_2
    cited = {s.id: s for s in result.cited_sources()}
    assert cited["S2"].kind == "web" and cited["S2"].url == MICROSOFT_MARGIN.url
    assert {cited["S3"].chunk_id, cited["S4"].chunk_id} == {"c0136", "c0137"}
    margin, gap = result.cited_calculations()
    assert margin.display == "48.79%"
    assert margin.result == Decimal(233602) / Decimal(478834) * 100
    assert gap.display == "20.01 percentage points"
    assert [(i.reference, i.source_id) for i in gap.inputs] == [
        ("quote:S2/68.8%", "S2"),
        ("calc:C1", "C1"),
    ]
    # Microsoft came from the web, never from the filing.
    assert run.web.queries == ["Microsoft gross margin fiscal 2026"]
    assert all("Microsoft" not in query for query, _, _ in run.filing.queries)

    # The first answer worked out the gap to Microsoft itself; the check sent it back once,
    # and the gap was computed from the quoted web figure and the filing's margin.
    assert "citation check: 1 problem(s), sent back for correction" in err
    assert "'20 points' is not stated" in err
    assert "a = Microsoft fiscal 2026 results (test page) (web, unverified): 68.8%" in out
    assert "web: Microsoft fiscal 2026 results (test page)" in out
    assert "Status: answered" in out


def test_a_question_outside_the_assistant_s_scope_is_declined(
    run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["ask", OFF_TOPIC]) == 0
    out, err = capsys.readouterr()
    assert run.results[0].status == "declined"
    assert len(run.model.calls) == 1
    assert run.filing.queries == [] and run.web.queries == []
    assert "I can only help with questions about companies" in out
    assert "Status: declined" in out
    assert "scope: out_of_scope" in err
