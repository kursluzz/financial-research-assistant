"""The adapter's contract on a small inline XBRL file, through the real EdgarTools parser."""

from decimal import Decimal
from pathlib import Path

import pytest

from fin_assist.ingest.edgar_adapter import EdgarToolsParser
from fin_assist.ingest.models import RawBlock, RawFiling
from fin_assist.ingest.pages import insert_page_markers

FIXTURE = Path(__file__).parents[2] / "fixtures" / "mini-10k.htm"


@pytest.fixture(scope="module")
def raw() -> RawFiling:
    marked = insert_page_markers(FIXTURE.read_text(encoding="utf-8"))
    return EdgarToolsParser().parse(marked)


def find(raw: RawFiling, start: str) -> RawBlock:
    return next(b for b in raw.blocks if b.text.startswith(start))


def test_blocks_come_in_document_order_with_page_markers(raw: RawFiling) -> None:
    markers = [b.marker for b in raw.blocks if b.kind == "marker"]
    assert markers == [1, 2, 3]
    assert [b.walk_index for b in raw.blocks] == sorted(b.walk_index for b in raw.blocks)
    footer = find(raw, "Acme Corp. | 2026 Form 10-K | 1")
    first_marker = next(b for b in raw.blocks if b.marker == 2)
    assert footer.walk_index < first_marker.walk_index


def test_style_is_read_per_block(raw: RawFiling) -> None:
    risk = find(raw, "The Company depends on a few large customers")
    assert (risk.bold, risk.italic) == (True, True)
    body = find(raw, "Losing any of these customers")
    assert (body.bold, body.italic) == (False, False)


def test_text_runs_of_one_paragraph_form_one_block(raw: RawFiling) -> None:
    block = find(raw, "The iPhone")
    assert "®" in block.text
    assert "line is sold through carriers" in block.text


def test_tables_keep_cells_and_their_fact_ids(raw: RawFiling) -> None:
    (table,) = [b.table for b in raw.blocks if b.table is not None]
    cells = [cell for row in (*table.header_rows, *table.rows) for cell in row]
    tagged = next(cell for cell in cells if cell.fact_ids)
    assert (tagged.text, tagged.fact_ids) == ("45,765", ("f-1",))


def test_facts_are_decimals_with_scale_unit_and_period(raw: RawFiling) -> None:
    (fact,) = raw.facts
    assert fact.concept == "us-gaap:ResearchAndDevelopmentExpense"
    assert fact.value == Decimal("45765000000")
    assert (fact.ixbrl_scale, fact.unit) == (6, "USD")
    assert (fact.period_start, fact.period_end, fact.dimensions) == ("2025-09-28", "2026-09-26", {})


def test_sections_are_detected(raw: RawFiling) -> None:
    assert len(raw.sections) == 2
