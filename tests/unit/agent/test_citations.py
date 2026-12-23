"""The citation check: ids of this turn, figures with support, and ordinary prose left alone."""

from decimal import Decimal

import pytest

from fin_assist.agent.citations import check_answer, cited_ids, claims, figures, supports
from fin_assist.agent.state import Calculation, CalculationInput, Source

TABLE = Source(
    id="S2",
    kind="filing",
    title="CONSOLIDATED STATEMENTS OF OPERATIONS",
    location="Part II > Item 8, p. 32",
    text="r1 Total net sales | c3: $ 478,834 (fact:f-76)\n"
    "r4 Research and development | c3: $ 45,765",
    table_id="t00519",
)
RISKS = Source(
    id="S1",
    kind="filing",
    title="Business Risks",
    location="Part I > Item 1A, p. 8",
    text="The Company must continually introduce new products.",
)
WEB = Source(
    id="S7",
    kind="web",
    title="Microsoft results",
    location="https://example.com",
    text="Gross margin percentage was 68.8% in fiscal year 2026.",
    url="https://example.com",
)
SOURCES = {s.id: s for s in (RISKS, TABLE, WEB)}


def _input(reference: str, value: str, shown: str, source_id: str = "S2") -> CalculationInput:
    return CalculationInput(reference, "label", Decimal(value), shown, "USD", source_id, 32)


R_AND_D_SHARE = Calculation(
    id="C1",
    description="R&D as a percentage of total net sales, 2026",
    operation="percentage",
    formula="a / b * 100",
    inputs=(
        _input("fact:f-91", "45765000000", "$ 45,765"),
        _input("cell:t00519/r1/c3", "478834000000", "$ 478,834"),
    ),
    result=Decimal(45765) / Decimal(478834) * 100,
    display="9.56%",
    unit="percent",
)
CALCULATIONS = {"C1": R_AND_D_SHARE}


def kinds(answer: str) -> list[str]:
    return [issue.kind for issue in check_answer(answer, SOURCES, CALCULATIONS)]


def test_an_answer_with_valid_citations_passes() -> None:
    answer = (
        "Apple must keep introducing new products [S1].\n"
        "R&D was $45,765 million [S2], or 9.56% of total net sales [C1]."
    )
    assert check_answer(answer, SOURCES, CALCULATIONS) == []


def test_an_unknown_source_id_is_reported() -> None:
    issues = check_answer("Apple must keep innovating [S1][S9].", SOURCES, CALCULATIONS)
    assert [(i.kind, "[S9]" in i.message) for i in issues] == [("unknown_source", True)]


def test_an_unknown_calculation_id_is_reported() -> None:
    assert kinds("R&D was 9.56% of net sales [C4].") == [
        "unknown_calculation",
        "unsupported_figure",
    ]


def test_a_valid_calculation_citation_passes() -> None:
    assert kinds("R&D was 9.6% of total net sales [C1].") == []


def test_other_citation_forms_are_reported_as_fabricated() -> None:
    assert kinds("Apple must keep innovating [S1] [1].") == ["malformed_citation"]
    assert kinds("Apple must keep innovating [S1] [Source 2].") == ["malformed_citation"]


def test_a_figure_without_any_citation_is_reported() -> None:
    """The spike's failure: the model worked out 9.6% itself and cited nothing."""
    issues = check_answer(
        "Apple's risks are broad [S1]. R&D was about 9.6% of revenue.", SOURCES, CALCULATIONS
    )
    assert [i.kind for i in issues] == ["uncited_figure"]
    assert "'9.6%'" in issues[0].message


def test_a_derived_figure_cited_only_to_the_table_is_reported() -> None:
    """The table states 45,765 and 478,834, not 9.6%: the percentage needs calculate."""
    issues = check_answer("R&D was 9.6% of total net sales [S2].", SOURCES, CALCULATIONS)
    assert [i.kind for i in issues] == ["unsupported_figure"]
    assert "'9.6%' is not stated in [S2]" in issues[0].message


def test_a_figure_that_differs_from_the_cited_calculation_is_reported() -> None:
    assert kinds("R&D was 12.3% of total net sales [C1].") == ["unsupported_figure"]


def test_basis_points_are_hundredths_of_a_percentage_point() -> None:
    gap = Calculation(
        id="C2",
        description="Change in gross margin",
        operation="difference",
        formula="a - b",
        inputs=(),
        result=Decimal("0.25"),
        display="0.25 percentage points",
        unit="percent",
    )
    calculations = {"C2": gap}
    assert check_answer("The margin rose 25 bps [C2].", SOURCES, calculations) == []
    [issue] = check_answer("The margin rose 25 points [C2].", SOURCES, calculations)
    assert issue.kind == "unsupported_figure"


def test_a_claim_without_a_figure_is_checked_only_for_its_citation() -> None:
    # A known limit: the check reads figures, not meaning; a wrong reason with a valid
    # citation passes.
    assert kinds("Apple cites falling memory prices as a margin benefit [S1].") == []


def test_a_gap_in_points_worked_out_by_the_model_is_reported() -> None:
    answer = "Microsoft's margin was 68.8% [S7], about 20 points above Apple's 48.8% [C1]."
    assert kinds(answer) == ["unsupported_figure", "unsupported_figure"]
    assert [f.text for f in figures("up 1.9 percentage points, 25 bps, 3 pp")] == [
        "1.9 percentage points",
        "25 bps",
        "3 pp",
    ]


@pytest.mark.parametrize(
    "answer",
    [
        "Total net sales were $478,834 million [S2].",
        "Total net sales were $478.8 billion [S2].",  # rounded, in a larger unit
        "Total net sales were $479 billion [S2].",
        "Total net sales were $478,834M [S2].",
        "R&D was 45,765 [S2] of 478,834 [S2].",
        "Microsoft's gross margin was 68.8% [S7].",  # a web source, as stated there
        "R&D was $45.8B, 9.56% of sales [C1].",  # the calculation's input and result
        "R&D was 10% of total net sales [C1].",  # rounded result
    ],
)
def test_a_figure_stated_by_what_it_cites_passes(answer: str) -> None:
    assert kinds(answer) == []


@pytest.mark.parametrize(
    "answer",
    [
        "Total net sales were $480 billion [S2].",  # wrong rounding
        "Microsoft's gross margin was 70% [S7].",
        "Net sales were $478,834 million [S1].",  # true, but not in the cited source
    ],
)
def test_a_figure_not_stated_by_what_it_cites_is_reported(answer: str) -> None:
    assert kinds(answer) == ["unsupported_figure"]


@pytest.mark.parametrize(
    "answer",
    [
        "Apple lists 28 risk factors in 5 categories in Item 1A [S1].",
        "See Note 8 and Item 7 of the Form 10-K, page 32 [S1].",
        "In fiscal 2026 (ended September 26, 2026) Apple kept innovating [S1].",
        "The top 3 risks are below [S1].",
    ],
)
def test_ordinary_numbers_in_prose_are_not_figures(answer: str) -> None:
    assert kinds(answer) == []


def test_each_sentence_and_line_needs_its_own_citation() -> None:
    answer = "R&D was $45,765 million. Net sales were $478,834 million [S2]."
    issues = check_answer(answer, SOURCES, CALCULATIONS)
    assert [i.kind for i in issues] == ["uncited_figure"]
    assert "$45,765 million" in issues[0].message
    table = "| Metric | 2026 |\n|---|---|\n| R&D | $45,765M [S2] |\n| Net sales | $478,834M |"
    assert kinds(table) == ["uncited_figure"]


def test_an_answer_that_cites_no_source_found_is_reported() -> None:
    assert kinds("Apple faces many risks.") == ["no_citation"]
    assert check_answer("I can only answer about Apple's 10-K.", {}, {}) == []


def test_an_empty_answer_is_reported() -> None:
    assert kinds("   ") == ["empty"]


def test_a_calculation_with_inputs_from_another_turn_is_reported() -> None:
    stale = Calculation(
        id="C2",
        description="from an earlier turn",
        operation="ratio",
        formula="a / b",
        inputs=(_input("cell:t00519/r1/c3", "478834000000", "$ 478,834", source_id="S40"),),
        result=Decimal("0.5"),
        display="0.5000",
        unit=None,
    )
    issues = check_answer("The ratio is 0.5000 [C2].", SOURCES, {"C2": stale})
    assert [i.kind for i in issues] == ["invalid_calculation"]


def test_a_calculation_on_an_earlier_result_is_valid() -> None:
    chained = Calculation(
        id="C2",
        description="change in points",
        operation="difference",
        formula="a - b",
        inputs=(_input("calc:C1", "9.5575", "9.56%", source_id="C1"),),
        result=Decimal("1.56"),
        display="1.56 percentage points",
        unit="percent",
    )
    answer = "The share rose by 1.56 percentage points [C2]."
    assert check_answer(answer, SOURCES, {**CALCULATIONS, "C2": chained}) == []


def test_figures_are_read_with_their_unit_and_scale() -> None:
    found = {f.text: (f.value, f.scale, f.percent) for f in figures("$45.8 billion, 9.6%, $4.2B")}
    assert found == {
        "$45.8 billion": (Decimal("45.8"), Decimal(10) ** 9, False),
        "9.6%": (Decimal("9.6"), Decimal(1), True),
        "$4.2B": (Decimal("4.2"), Decimal(10) ** 9, False),
    }
    assert figures("Form 10-K, FY2026, Item 1A, the year 2025, 3 risks") == []


def test_support_rounds_or_cuts_to_the_figure_s_precision() -> None:
    [figure] = figures("9.5%")
    assert supports(figure, [Decimal("9.5575")])  # cut
    [figure] = figures("9.6%")
    assert supports(figure, [Decimal("9.5575")])  # rounded
    assert not supports(figure, [Decimal("0.095575")])  # a percentage is not rescaled


def test_claims_split_lines_and_sentences_but_keep_citations_attached() -> None:
    text = "First $1.5 million [S1]. Second 2.5% [S2].\n- Third item [S3]"
    assert claims(text) == ["First $1.5 million [S1].", "Second 2.5% [S2].", "- Third item [S3]"]
    assert cited_ids("[S2][C1] and [S2, S3]") == ["S2", "C1", "S3"]


def _ratio(id: str, a: str, b: str) -> Calculation:
    result = Decimal(a) / Decimal(b)
    return Calculation(
        id=id,
        description="gross margin over net sales",
        operation="ratio",
        formula="a / b",
        inputs=(_input("cell:t00439/r3/c3", a, a), _input("cell:t00422/r5/c3", b, b)),
        result=result,
        display=f"{result:.4f}",
        unit=None,
    )


APPLE = _ratio("C2", "233602000000", "478834000000")  # 0.4879
MICROSOFT = _ratio("C6", "225465000000", "331839000000")  # 0.6794
GAP = Calculation(
    id="C7",
    description="Microsoft's gross margin minus Apple's",
    operation="difference",
    formula="a - b",
    inputs=(
        CalculationInput("calc:C6", "C6", MICROSOFT.result, "0.6794", None, "C6", None),
        CalculationInput("calc:C2", "C2", APPLE.result, "0.4879", None, "C2", None),
    ),
    result=MICROSOFT.result - APPLE.result,  # 0.1915
    display="0.1915",
    unit=None,
)
RATIOS = {c.id: c for c in (APPLE, MICROSOFT, GAP)}


@pytest.mark.parametrize(
    "answer",
    [
        "Apple's gross margin was 48.8% [C2].",
        "Microsoft's was 67.9% [C6].",
        "The gap is 19.2 percentage points [C7].",
    ],
)
def test_a_ratio_supports_the_same_figure_written_as_a_percentage(answer: str) -> None:
    assert check_answer(answer, SOURCES, RATIOS) == []


@pytest.mark.parametrize(
    ("answer", "sources"),
    [
        ("Apple's gross margin was 52.0% [C2].", {}),  # another figure
        ("The gap is 25.0 percentage points [C7].", {}),
        # a fraction printed in a source is not read as a percentage
        (
            "Apple's gross margin was 48.8% [S9].",
            {"S9": Source("S9", "web", "t", "https://x", "Gross margin ratio 0.488.")},
        ),
    ],
)
def test_a_ratio_does_not_support_a_different_percentage(
    answer: str, sources: dict[str, Source]
) -> None:
    [issue] = check_answer(answer, {**SOURCES, **sources}, RATIOS)
    assert issue.kind == "unsupported_figure"
