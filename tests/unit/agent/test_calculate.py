"""`calculate`'s references and arithmetic: resolved against the filing, exact in Decimal."""

from decimal import Decimal
from typing import Any

import pytest

from fin_assist.agent.calculate import compute, formula, resolve
from fin_assist.agent.filing import ToolInputError
from fin_assist.agent.state import Calculation, CalculationInput, Operation, Source

from ...agent_fakes import INCOME_STATEMENT, FakeFiling

RETRIEVED = {"t00519": "S2"}  # the income statement was shown as [S2] in this turn
SOURCES = {
    "S2": Source("S2", "filing", "Statements of operations", "Item 8, p. 32", "...", "c0201"),
    "S7": Source(
        "S7",
        "web",
        "Microsoft fiscal 2026 results (test page)",
        "https://example.com/microsoft-fy2026",
        "Gross margin was 68.8% of revenue; revenue was $245.1 billion and 2,450 stores.",
        url="https://example.com/microsoft-fy2026",
    ),
}


def resolved(
    reference: str, calculations: dict[str, Calculation] | None = None
) -> CalculationInput:
    return resolve(reference, FakeFiling(), RETRIEVED, calculations or {}, SOURCES)


def test_a_cell_resolves_to_its_value_with_provenance() -> None:
    item = resolved("cell:t00519/r1/c3")
    assert item.value == Decimal("478834000000")  # millions, with the multiplier applied
    assert item.shown == "$ 478,834"
    assert item.label == "Total net sales | Years Ended / September 26, 2026"
    assert item.unit == "USD"
    assert (item.source_id, item.page) == ("S2", 32)


def test_a_fact_resolves_to_its_xbrl_value_and_the_cell_that_shows_it() -> None:
    item = resolved("fact:f-91")
    assert item.value == Decimal("45765000000")
    assert item.shown == "$ 45,765"
    assert "Research and development" in item.label
    assert "us-gaap:ResearchAndDevelopmentExpense" in item.label
    assert item.source_id == "S2"


def test_an_earlier_calculation_resolves_to_its_result() -> None:
    earlier = Calculation(
        id="C1",
        description="Gross margin percentage, 2026",
        operation="percentage",
        formula="a / b * 100",
        inputs=(),
        result=Decimal("48.78559"),
        display="48.79%",
        unit="percent",
    )
    item = resolved("calc:C1", {"C1": earlier})
    assert (item.value, item.unit, item.source_id) == (Decimal("48.78559"), "percent", "C1")


def test_a_web_figure_is_quoted_from_the_text_of_its_source() -> None:
    percent = resolved("quote:S7/68.8%")
    assert (percent.value, percent.unit, percent.shown) == (Decimal("68.8"), "percent", "68.8%")
    assert (percent.source_id, percent.page) == ("S7", None)
    assert percent.label == "Microsoft fiscal 2026 results (test page) (web, unverified)"
    money = resolved("quote:S7/$245.1 billion")
    assert (money.value, money.unit) == (Decimal("245100000000"), "USD")
    assert resolved("quote:S7/2,450").unit is None


def test_a_gap_between_a_web_figure_and_a_filing_result_is_in_points() -> None:
    margin = Calculation(
        id="C1",
        description="Apple gross margin percentage, 2026",
        operation="percentage",
        formula="a / b * 100",
        inputs=(),
        result=Decimal("48.78559"),
        display="48.79%",
        unit="percent",
    )
    inputs = [resolved("quote:S7/68.8%"), resolved("calc:C1", {"C1": margin})]
    assert compute("difference", inputs).display == "20.01 percentage points"


@pytest.mark.parametrize(
    ("reference", "message"),
    [
        ("45765", "is not a reference"),
        ("cell:t00519/r1", "is not a reference"),
        ("cell:t09999/r1/c3", "was not retrieved in this turn"),
        ("cell:t00519/r99/c3", "has rows r0 to r5"),
        ("cell:t00519/r1/c15", "no value in column c15; columns with values: c3, c9"),
        ("cell:t00519/r0/c3", "no value in column c3"),  # a heading row
        ("fact:f-999", "no XBRL fact f-999"),
        ("fact:f-200", "is not numeric"),
        ("calc:C7", "no calculation C7"),
        ("quote:S9/68.8%", "no source S9 in this turn"),
        ("quote:S2/48.8%", "S2 is from the filing; use the cells or facts"),
        ("quote:S7/68.9%", "S7 does not state 68.9%"),
        ("quote:S7/68.8% and 70%", "is not one figure"),
        ("quote:S7/about 68.8%", "is not one figure"),
        ("quote:S7/$245.1 million", "S7 does not state \\$245.1 million"),
        ("quote:S7/245.1 billion", "S7 does not state 245.1 billion"),  # the page has "$"
        ("quote:S7/68.8 points", "quote a percentage or an amount"),
        ("quote:S7/$68.8", "S7 does not state \\$68.8"),
    ],
)
def test_a_bad_reference_is_refused_with_a_reason(reference: str, message: str) -> None:
    with pytest.raises(ToolInputError, match=message):
        resolved(reference)


def test_a_cell_in_a_column_without_a_header_resolves() -> None:
    # The MD&A's gross margin percentages are stored under g-columns: no header above them.
    table: dict[str, Any] = {
        "id": "t00440",
        "title": "Gross margin percentage",
        "units_note": None,
        "section_id": "part_ii_item_7",
        "pages": {"start": 25, "end": 25},
        "columns": [{"key": "g3", "header_path": []}],
        "rows": [
            {
                "label": "Total gross margin percentage",
                "cells": [
                    {
                        "col": "g3",
                        "raw": "48.8 %",
                        "value": "48.8",
                        "display_multiplier": "1",
                        "normalized_value": "48.8",
                        "unit": "percent",
                        "xbrl_fact_ids": [],
                    }
                ],
            }
        ],
    }
    filing = FakeFiling()
    filing.tables["t00440"] = table
    item = resolve("cell:t00440/r0/g3", filing, {"t00440": "S3"}, {})
    assert (item.value, item.unit, item.source_id) == (Decimal("48.8"), "percent", "S3")


def test_a_table_not_retrieved_in_this_turn_cannot_be_used() -> None:
    filing = FakeFiling()
    with pytest.raises(ToolInputError, match="not retrieved in this turn"):
        resolve("cell:t00519/r1/c3", filing, {}, {})
    with pytest.raises(ToolInputError, match="in no table retrieved in this turn"):
        resolve("fact:f-91", filing, {}, {})


def test_percentage_is_exact_decimal_arithmetic() -> None:
    result = compute("percentage", [resolved("fact:f-91"), resolved("cell:t00519/r1/c3")])
    assert result.value == Decimal(45765) / Decimal(478834) * 100  # no float anywhere
    assert str(result.value).startswith("9.5575")
    assert (result.display, result.unit) == ("9.56%", "percent")


def test_difference_of_money_is_shown_in_millions() -> None:
    result = compute("difference", [resolved("cell:t00519/r1/c3"), resolved("cell:t00519/r2/c3")])
    assert result.value == Decimal("233602000000")
    assert result.display == "$233,602 million"


def test_sum_ratio_and_percent_change() -> None:
    sales_2026, sales_2025 = resolved("cell:t00519/r1/c3"), resolved("cell:t00519/r1/c9")
    total = compute("sum", [resolved("cell:t00519/r3/c3"), resolved("cell:t00519/r2/c3")])
    assert total.value == sales_2026.value
    assert compute("ratio", [resolved("cell:t00519/r3/c3"), sales_2026]).display == "0.4879"
    change = compute("percent_change", [sales_2026, sales_2025])
    assert change.value == (Decimal(478834) - Decimal(416161)) / Decimal(416161) * 100
    assert change.display == "+15.06%"


def test_percentages_are_in_points_so_their_difference_is_in_points() -> None:
    earlier = Calculation("C1", "2026", "percentage", "", (), Decimal("48.79"), "48.79%", "percent")
    later = Calculation("C2", "2025", "percentage", "", (), Decimal("46.91"), "46.91%", "percent")
    calculations = {"C1": earlier, "C2": later}
    result = compute(
        "difference", [resolved("calc:C1", calculations), resolved("calc:C2", calculations)]
    )
    assert result.value == Decimal("1.88")
    assert result.display == "1.88 percentage points"


@pytest.mark.parametrize(
    ("operation", "references", "message"),
    [
        ("percentage", ["cell:t00519/r1/c3"], "takes 2 inputs, got 1"),
        ("difference", ["cell:t00519/r1/c3"] * 3, "takes 2 inputs, got 3"),
        ("difference", ["cell:t00519/r1/c3", "cell:t00519/r5/c3"], "must be in one unit"),
    ],
)
def test_wrong_inputs_for_an_operation_are_refused(
    operation: Operation, references: list[str], message: str
) -> None:
    with pytest.raises(ToolInputError, match=message):
        compute(operation, [resolved(r) for r in references])


def per_share(value: str) -> CalculationInput:
    return CalculationInput(
        "fact:f-423", "Diluted EPS | 2026", Decimal(value), "$ 8.98", "USD/shares", "S2", 39
    )


def test_a_share_price_over_earnings_per_share_is_a_p_e_ratio() -> None:
    price = resolve(
        "quote:S9/$337.76",
        FakeFiling(),
        RETRIEVED,
        {},
        {
            **SOURCES,
            "S9": Source(
                "S9",
                "web",
                "AAPL quote (test page)",
                "https://example.com/aapl",
                "AAPL closed at $337.76.",
                url="https://example.com/aapl",
            ),
        },
    )
    result = compute("ratio", [price, per_share("8.98")])
    assert (result.display, result.unit) == ("37.6125", None)


@pytest.mark.parametrize("operation", ["sum", "difference", "percentage"])
def test_per_share_amounts_mix_with_amounts_only_in_a_ratio(operation: Operation) -> None:
    with pytest.raises(ToolInputError, match="one unit"):
        compute(operation, [resolved("cell:t00519/r1/c3"), per_share("8.98")])


def test_a_per_share_amount_over_an_amount_is_refused() -> None:
    with pytest.raises(ToolInputError, match="one unit"):
        compute("ratio", [per_share("8.98"), resolved("cell:t00519/r1/c3")])


def test_division_by_zero_is_refused() -> None:
    zero = Calculation("C1", "zero", "difference", "", (), Decimal(0), "$0", "USD")
    inputs = [resolved("cell:t00519/r1/c3"), resolved("calc:C1", {"C1": zero})]
    with pytest.raises(ToolInputError, match="is zero"):
        compute("percentage", inputs)


def test_formula_names_one_letter_per_input() -> None:
    assert formula("sum", 3) == "a + b + c"
    assert formula("percentage", 2) == "a / b * 100"


def test_the_fake_table_matches_the_filing_totals() -> None:
    """The test table is internally consistent: net sales - cost of sales = gross margin."""
    rows = {row["label"]: row["cells"] for row in INCOME_STATEMENT["rows"] if row["cells"]}
    value = {label: Decimal(cells[0]["value"]) for label, cells in rows.items()}
    assert value["Total net sales"] - value["Total cost of sales"] == value["Gross margin"]
