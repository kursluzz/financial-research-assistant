"""Acceptance tests on Apple's FY2026 10-K, pinned in tests/fixtures/ so that replacing the file
in data/ does not change them. The counts are facts of this filing, not rules for other filers."""

import hashlib
import socket
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest

from fin_assist.ingest.models import Filing
from fin_assist.ingest.pipeline import ingest

from .coverage import coverage, missing_numbers, visible_text

ROOT = Path(__file__).parents[3]
FIXTURES = ROOT / "tests" / "fixtures"
FILING = FIXTURES / "aapl-20260926.htm"
SHA256 = "13c3d5a46a897d1249f38987bdf300232d0fca9eb273d79dae5af64b6987e5b1"


def _no_network(*_args: object, **_kwargs: object) -> None:
    raise AssertionError("parsing tried to use the network")


@pytest.fixture(scope="module")
def filing() -> Iterator[Filing]:
    with pytest.MonkeyPatch.context() as patch:  # parsing must not touch the network
        patch.setattr(socket.socket, "connect", _no_network)
        patch.setattr(socket, "create_connection", _no_network)
        patch.setattr(socket, "getaddrinfo", _no_network)
        parsed = ingest(FILING)
    yield parsed


def test_the_source_file_is_the_edgar_original_and_stays_unchanged(filing: Filing) -> None:
    assert filing.sha256 == SHA256
    assert hashlib.sha256(FILING.read_bytes()).hexdigest() == SHA256


def test_all_items_in_order(filing: Filing) -> None:
    items = [s.item for s in filing.sections]
    assert items == [
        "1",
        "1A",
        "1B",
        "1C",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
        "7A",
        "8",
        "9",
        "9A",
        "9B",
        "9C",
        "10",
        "11",
        "12",
        "13",
        "14",
        "15",
        "16",
    ]
    assert [s.first_block for s in filing.sections] == sorted(
        s.first_block for s in filing.sections
    )


def test_printed_pages_run_from_1_to_63_and_item_1a_starts_on_page_5(filing: Filing) -> None:
    pages = [b.pages.start for b in filing.blocks if b.pages.start is not None]
    assert (min(pages), max(pages)) == (1, 63)
    assert pages == sorted(pages)
    item_1a = next(s for s in filing.sections if s.item == "1A")
    assert item_1a.pages.start == 5
    cover = filing.blocks[0]
    assert cover.pages.start is None  # the cover page is not numbered


def test_risk_factors_match_the_golden_list(filing: Filing) -> None:
    golden = (FIXTURES / "apple-2026-risk-factors.txt").read_text(encoding="utf-8").splitlines()
    risks = [r.text for r in filing.risks if r.kind == "risk"]
    assert risks == golden
    assert len(risks) == 28
    assert not [r for r in filing.risks if r.kind == "unclassified"]


def test_risk_categories_match_the_golden_list(filing: Filing) -> None:
    golden = (FIXTURES / "apple-2026-risk-categories.txt").read_text(encoding="utf-8").splitlines()
    assert [r.text for r in filing.risks if r.kind == "category"] == golden
    first = next(r for r in filing.risks if r.kind == "risk")
    assert first.category == golden[0]
    assert first.pages.start == 6  # page 5 holds the Item 1A heading and its introduction


def test_every_table_is_extracted_and_is_one_chunk(filing: Filing) -> None:
    assert len(filing.tables) == 68
    table_chunks = [c for c in filing.chunks if c.kind == "table"]
    assert sorted(c.table_id or "" for c in table_chunks) == sorted(t.id for t in filing.tables)


def test_research_and_development_fact(filing: Filing) -> None:
    facts = [
        f
        for f in filing.facts
        if f.concept == "us-gaap:ResearchAndDevelopmentExpense"
        and not f.dimensions
        and (f.period_start, f.period_end) == ("2025-09-28", "2026-09-26")
    ]
    assert facts  # the same fact is tagged in more than one place
    assert {f.value for f in facts} == {Decimal("45765000000")}
    assert {(f.unit, f.ixbrl_scale) for f in facts} == {("USD", 6)}


def test_income_statement_cell_links_to_the_fact(filing: Filing) -> None:
    fact = next(
        f
        for f in filing.facts
        if f.concept == "us-gaap:ResearchAndDevelopmentExpense"
        and not f.dimensions
        and f.period_end == "2026-09-26"
    )
    cells = [
        (table, cell)
        for table in filing.tables
        for row in table.rows
        if row.label == "Research and development"
        for cell in row.cells
        if fact.id in cell.xbrl_fact_ids
    ]
    ((table, cell),) = cells
    assert cell.raw == "45,765"
    assert cell.value == Decimal("45765")
    assert cell.display_multiplier == Decimal("1000000")
    assert cell.normalized_value == fact.value
    assert table.pages.start == 32
    assert ("Years Ended", "September 26, 2026") in [c.header_path for c in table.columns]


STATEMENTS = {
    32: (
        "CONSOLIDATED STATEMENTS OF OPERATIONS",
        "(In millions, except number of shares, "
        "which are reflected in thousands, and per-share amounts)",
    ),
    33: ("CONSOLIDATED STATEMENTS OF COMPREHENSIVE INCOME", "(In millions)"),
    34: (
        "CONSOLIDATED BALANCE SHEETS",
        "(In millions, except number of shares, which are reflected in thousands, and par value)",
    ),
    35: (
        "CONSOLIDATED STATEMENTS OF SHAREHOLDERS’ EQUITY",
        "(In millions, except per-share amounts)",
    ),
    36: ("CONSOLIDATED STATEMENTS OF CASH FLOWS", "(In millions)"),
}


def test_financial_statements_are_titled_by_name_not_by_their_units_line(filing: Filing) -> None:
    statements = {
        t.pages.start: (t.title, t.units_note)
        for t in filing.tables
        if t.section_id == "part_ii_item_8" and t.pages.start in STATEMENTS
    }
    assert statements == STATEMENTS


def test_statement_chunk_keeps_the_title_and_the_units_line(filing: Filing) -> None:
    table = next(t for t in filing.tables if t.title == "CONSOLIDATED STATEMENTS OF OPERATIONS")
    chunk = next(c for c in filing.chunks if c.table_id == table.id)
    assert chunk.text.splitlines()[:2] == [STATEMENTS[32][0], STATEMENTS[32][1]]


def test_a_table_is_titled_by_its_own_lead_in_not_by_the_table_before(filing: Filing) -> None:
    # The tax note: the provision table, then the reconciliations for 2026 and for 2025 and
    # 2024, each with a long lead-in of its own ("... is as follows (dollars in millions):").
    titles = [t.title or "" for t in filing.tables]
    assert sum(t.startswith("The provision for income taxes for 2026") for t in titles) == 1
    reconciliations = [t for t in titles if t.startswith("A reconciliation of the provision")]
    assert len(reconciliations) == 2
    assert all(t.endswith("as follows (dollars in millions):") for t in reconciliations)


def test_tables_with_no_text_between_them_share_the_lead_in_above_the_first(
    filing: Filing,
) -> None:
    segments = [
        t
        for t in filing.tables
        if t.title == "The following tables show information by reportable segment for 2026, "
        "2025 and 2024 (in millions):"
    ]
    assert len(segments) == 3  # one table per year


def test_mdna_operating_expense_table_has_values_from_its_heading(filing: Filing) -> None:
    row = next(
        row
        for table in filing.tables
        if table.title and "Operating expenses" in table.title
        for row in table.rows
        if row.label == "Research and development"
    )
    assert row.cells[0].normalized_value == Decimal(
        "45765000000"
    )  # untagged: "dollars in millions"
    assert row.cells[0].xbrl_fact_ids == ()


def test_risk_chunks_carry_the_full_section_path(filing: Filing) -> None:
    chunk = next(c for c in filing.chunks if c.risk_index is not None)
    assert chunk.section_path[:3] == (
        "Part I",
        "Item 1A. Risk Factors",
        "Macroeconomic and Industry Risks",
    )
    assert chunk.embed_text.startswith("Part I > Item 1A. Risk Factors > ")
    risk_titles = {r.index: r.text for r in filing.risks}
    for c in filing.chunks:
        if c.risk_index is not None:
            assert c.section_path[-1] == risk_titles[c.risk_index]


def test_the_auditor_s_reports_are_their_own_part_of_item_8_not_part_of_a_note(
    filing: Filing,
) -> None:
    report = "Report of Independent Registered Public Accounting Firm"
    chunks = [c for c in filing.chunks if report in c.section_path]
    assert len(chunks) >= 2  # the report on the statements and the one on internal control
    for chunk in chunks:
        assert chunk.section_path[:3] == (
            "Part II",
            "Item 8. Financial Statements and Supplementary Data",
            report,
        )


def test_footers_stay_out_of_the_chunks(filing: Filing) -> None:
    footers = [b for b in filing.blocks if b.role == "footer"]
    assert len(footers) == 63
    assert not [c.id for c in filing.chunks if "2026 Form 10-K |" in c.text]


def test_text_chunks_stay_under_the_size_guide(filing: Filing) -> None:
    assert max(len(c.text.split()) for c in filing.chunks if c.kind == "text") <= 380


def test_cross_references_to_notes_resolve(filing: Filing) -> None:
    notes = [x for c in filing.chunks for x in c.xrefs if x.kind == "note"]
    assert notes
    assert all(x.block_id is not None for x in notes)
    note_8 = next(x for x in notes if x.target == "Note 8")
    heading = next(b for b in filing.blocks if b.id == note_8.block_id)
    assert heading.text.startswith("Note 8")


def _block_texts(filing: Filing) -> list[str]:
    return [b.text for b in filing.blocks]


def test_text_coverage_of_the_blocks_is_at_least_98_percent(filing: Filing) -> None:
    # All blocks in document order, footers included, so shingles across block boundaries match
    # the source. That footers stay out of the chunks is tested above.
    share, missing = coverage(visible_text(FILING), _block_texts(filing))
    assert share >= 0.98, f"coverage {share:.2%}; missing: {missing[:10]}"


def test_every_content_block_reaches_a_chunk(filing: Filing) -> None:
    in_chunks = {block_id for c in filing.chunks for block_id in c.block_ids}
    in_paths = {r.block_id for r in filing.risks}
    lost = [
        b.text[:60]
        for b in filing.blocks
        if b.role == "body" and b.text.strip() and b.id not in in_chunks | in_paths
    ]
    assert not lost, f"content blocks in no chunk: {lost[:5]}"


def test_headings_reach_the_chunks_through_their_paths(filing: Filing) -> None:
    paths = {part for c in filing.chunks for part in c.section_path}
    headings = [r.text for r in filing.risks if r.kind != "unclassified"]
    assert set(headings) <= paths


def test_no_number_of_the_filing_is_lost(filing: Filing) -> None:
    lost = missing_numbers(visible_text(FILING), _block_texts(filing))
    assert not lost, f"numbers missing from the output: {sorted(lost)[:20]}"


def test_every_number_in_a_table_reaches_its_chunk(filing: Filing) -> None:
    chunks = {c.table_id: c.text for c in filing.chunks if c.kind == "table"}
    for table in filing.tables:
        for row in table.rows:
            for cell in row.cells:
                assert cell.raw in chunks[table.id], f"{table.id}: {cell.raw!r} missing"
