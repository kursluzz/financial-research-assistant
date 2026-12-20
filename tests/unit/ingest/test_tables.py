from decimal import Decimal

from fin_assist.ingest.models import RawCell, RawTable, XbrlFact
from fin_assist.ingest.tables import normalize_table, parse_number, to_markdown


def c(text: str, colspan: int = 1, *facts: str) -> RawCell:
    return RawCell(text, colspan, tuple(facts))


def fact(fact_id: str, value: str, scale: int | None = 6, unit: str = "USD") -> XbrlFact:
    return XbrlFact(
        fact_id,
        "us-gaap:X",
        Decimal(value),
        value,
        unit,
        "-6",
        scale,
        None,
        "2025-09-28",
        "2026-09-26",
        None,
    )


# Income-statement layout: label over 3 grid columns, then "$", value, spacer for each year.
HEADERS = (
    (c("", 3), c("Years Ended", 6)),
    (c("", 3), c("September 26, 2026", 3), c("September 27, 2025", 3)),
)
ROWS = (
    (
        c("Research and development", 3),
        c("$"),
        c("45,765", 1, "f-1"),
        c(""),
        c("$"),
        c("34,550", 1, "f-2"),
        c(""),
    ),
    (c("Other income/(expense), net", 3), c("(321)", 2, "f-3"), c(""), c("(1,021)", 2), c("")),
)


def table(context: str = "", facts: dict[str, XbrlFact] | None = None):
    return normalize_table(
        RawTable(HEADERS, ROWS),
        table_id="t1",
        title="Income statement",
        context=context,
        facts=facts or {},
        section_id="part_ii_item_8",
        block_id="b00001",
    )


def test_numbers_are_parsed_as_decimals_without_float() -> None:
    assert parse_number("45,765") == Decimal("45765")
    assert parse_number("(1,021)") == Decimal("-1021")
    assert parse_number("9.56") == Decimal("9.56")
    assert parse_number("—") is None
    assert parse_number("-") is None
    assert parse_number("N/A") is None


def test_columns_carry_the_full_header_path() -> None:
    t = table()
    assert [col.header_path for col in t.columns] == [
        ("Years Ended", "September 26, 2026"),
        ("Years Ended", "September 27, 2025"),
    ]
    assert [len(row) for row in t.header_rows] == [2, 3]  # kept as filed, with colspan


def test_currency_sign_and_value_cells_are_merged() -> None:
    row = table().rows[0]
    assert row.label == "Research and development"
    first = row.cells[0]
    assert first.raw == "$ 45,765"
    assert first.value == Decimal("45765")
    assert first.col == table().columns[0].key


def test_tagged_cells_take_scale_and_unit_from_their_xbrl_fact() -> None:
    t = table(facts={"f-1": fact("f-1", "45765000000")})
    cell = t.rows[0].cells[0]
    assert cell.display_multiplier == Decimal("1000000")
    assert cell.normalized_value == Decimal("45765000000")
    assert cell.unit == "USD"
    assert cell.xbrl_fact_ids == ("f-1",)


def test_untagged_cells_take_the_multiplier_from_the_table_heading() -> None:
    t = table(context="(dollars in millions)")
    cell = t.rows[1].cells[1]
    assert cell.value == Decimal("-1021")
    assert cell.display_multiplier == Decimal("1000000")
    assert cell.normalized_value == Decimal("-1021000000")


def test_unknown_multiplier_is_not_guessed() -> None:
    t = table()
    cell = t.rows[1].cells[1]
    assert cell.display_multiplier is None
    assert cell.normalized_value is None
    assert any("multiplier" in d for d in t.diagnostics)


def test_percent_cells() -> None:
    raw = RawTable((), ((c("Gross margin percentage", 3), c("46.9"), c("%")),))
    t = normalize_table(
        raw,
        table_id="t2",
        title=None,
        context="in millions",
        facts={},
        section_id=None,
        block_id="b2",
    )
    cell = t.rows[0].cells[0]
    assert cell.raw == "46.9 %"
    assert cell.unit == "percent"
    assert cell.display_multiplier == Decimal("0.01")
    assert cell.normalized_value == Decimal("0.469")


def test_per_share_rows_are_an_exception_to_millions() -> None:
    raw = RawTable((), ((c("Diluted earnings per share", 3), c("$"), c("7.46")),))
    t = normalize_table(
        raw,
        table_id="t3",
        title=None,
        facts={},
        section_id=None,
        block_id="b3",
        context="(In millions, except number of shares and per-share amounts)",
    )
    assert t.rows[0].cells[0].display_multiplier == Decimal("1")


def test_markdown_keeps_title_headers_and_raw_values() -> None:
    text = to_markdown(table())
    assert text.splitlines()[0] == "Income statement"
    assert "Years Ended September 26, 2026" in text
    assert "| Research and development | $ 45,765 | $ 34,550 |" in text


def test_markdown_puts_the_units_note_under_the_title() -> None:
    raw = RawTable(HEADERS, ROWS)
    t = normalize_table(
        raw,
        table_id="t5",
        title="CONSOLIDATED STATEMENTS OF OPERATIONS",
        context="(In millions)",
        facts={},
        section_id="part_ii_item_8",
        block_id="b5",
        units_note="(In millions)",
    )
    lines = to_markdown(t).splitlines()
    assert lines[:2] == ["CONSOLIDATED STATEMENTS OF OPERATIONS", "(In millions)"]


def test_markdown_keeps_every_value_when_two_share_a_column() -> None:
    raw = RawTable((), ((c("Signed", 3), c("By:"), c("/s/ Jane Doe")),))
    t = normalize_table(
        raw, table_id="t4", title=None, context="", facts={}, section_id=None, block_id="b4"
    )
    text = to_markdown(t)
    assert "By:" in text
    assert "/s/ Jane Doe" in text


def test_linked_fact_without_scale_has_scale_zero_whatever_the_table_says() -> None:
    raw = RawTable((), ((c("Dividend declared", 3), c("$"), c("0.91", 1, "f-9")),))
    t = normalize_table(
        raw,
        table_id="t5",
        title=None,
        context="(In millions, except per share)",
        facts={"f-9": fact("f-9", "0.91", scale=None)},
        section_id=None,
        block_id="b5",
    )
    cell = t.rows[0].cells[0]
    assert cell.display_multiplier == Decimal("1")
    assert cell.normalized_value == Decimal("0.91")
    assert not t.diagnostics
