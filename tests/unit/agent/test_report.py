from decimal import Decimal

from fin_assist.agent.report import format_result
from fin_assist.agent.session import TurnResult
from fin_assist.agent.state import Calculation, CalculationInput, Source

FILING = Source("S1", "filing", "Statements", "Part II > Item 8, p. 32", "...", table_id="t00519")
UNCITED = Source("S2", "filing", "Other", "Part I > Item 1, p. 1", "...")
WEB = Source("S3", "web", "MSFT results", "https://example.com", "...", url="https://example.com")
SHARE = Calculation(
    id="C1",
    description="R&D share",
    operation="percentage",
    formula="a / b * 100",
    inputs=(
        CalculationInput("fact:f-91", "R&D | 2026", Decimal(45765), "$ 45,765", "USD", "S1", 32),
        CalculationInput(
            "cell:t00519/r3/c3", "Sales | 2026", Decimal(478834), "478,834", "USD", "S1", 32
        ),
    ),
    result=Decimal("9.5575"),
    display="9.56%",
    unit="percent",
)


def test_an_answer_lists_what_it_cites_and_its_status() -> None:
    result = TurnResult(
        status="answered",
        answer="R&D was 9.56% [C1] of sales [S1]; Microsoft's margin is higher [S3].",
        sources={s.id: s for s in (FILING, UNCITED, WEB)},
        calculations={"C1": SHARE},
    )
    text = format_result(result)
    assert "[S1] Apple 10-K FY2026: Part II > Item 8, p. 32" in text
    assert "[S3] web: MSFT results, https://example.com" in text
    assert "[S2]" not in text  # found but not cited
    assert "[C1] R&D share = 9.56% (a / b * 100)" in text
    assert "a = R&D | 2026: $ 45,765 (fact:f-91, [S1], p. 32)" in text
    assert text.endswith("Status: answered (the answer passed the citation check)")


def test_a_partial_answer_shows_its_warnings() -> None:
    text = format_result(TurnResult("partial", "R&D was 9.6% [S1].", ("'9.6%' is not stated",)))
    assert "Status: partial" in text
    assert "Warnings:\n  - '9.6%' is not stated" in text


def test_a_failed_turn_has_no_answer_and_gives_the_reason() -> None:
    text = format_result(TurnResult("failed", None, ("Planning failed: ThrottlingException",)))
    assert text == "Status: failed (no answer)\nReason:\n  - Planning failed: ThrottlingException"


def test_a_declined_question_says_so() -> None:
    text = format_result(TurnResult("declined", "I can only help with questions about companies."))
    assert text.endswith("Status: declined (the question is outside what this assistant answers)")
