from decimal import Decimal

import pytest

from fin_assist.errors import IndexingError
from fin_assist.ingest.models import Chunk, Filing, PageSpan, RiskItem, XbrlFact
from fin_assist.store.repository import (
    EMBEDDING_DIMENSIONS,
    Embedded,
    check_filing,
    filing_metadata,
)

PAGE = PageSpan(6, 6)


def risk(index: int, kind: str) -> RiskItem:
    return RiskItem(index, kind, f"heading {index}", f"b{index:05d}", PAGE, ())  # type: ignore[arg-type]


def chunk(chunk_id: str, risk_index: int | None = None) -> Chunk:
    return Chunk(
        chunk_id,
        "text",
        "text",
        "path text",
        "part_i_item_1a",
        ("Part I",),
        PAGE,
        ("b00001",),
        risk_index,
    )


def filing(*chunks: Chunk) -> Filing:
    risks = (risk(0, "category"), risk(1, "risk"))
    return Filing("aapl.htm", "abc", (), (), risks, (), (), chunks)


def embedded(*chunk_ids: str, size: int = EMBEDDING_DIMENSIONS) -> dict[str, Embedded]:
    return {cid: Embedded("input", [0.0] * size) for cid in chunk_ids}


def test_a_consistent_filing_passes() -> None:
    check_filing(filing(chunk("c1", risk_index=1), chunk("c2")), embedded("c1", "c2"))


def test_risk_index_must_name_a_risk_factor_not_a_category() -> None:
    with pytest.raises(IndexingError, match="chunk c1: risk_index 0 is not a risk factor"):
        check_filing(filing(chunk("c1", risk_index=0)), embedded("c1"))


def test_risk_index_must_exist() -> None:
    with pytest.raises(IndexingError, match=r"risk_index 7 is not a risk factor \(missing\)"):
        check_filing(filing(chunk("c1", risk_index=7)), embedded("c1"))


def test_every_chunk_needs_an_embedding_of_the_index_size() -> None:
    with pytest.raises(IndexingError) as error:
        check_filing(filing(chunk("c1"), chunk("c2")), embedded("c1", size=3))
    assert "chunk c1: embedding has 3 dimensions, the index expects 384" in str(error.value)
    assert "chunk c2: no embedding" in str(error.value)


def fact(concept: str, text: str, dimensions: dict[str, str] | None = None) -> XbrlFact:
    return XbrlFact(
        f"f-{concept}",
        concept,
        None,
        text,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        dimensions or {},
    )


def test_metadata_comes_from_the_cover_page_facts() -> None:
    facts = [
        fact("dei:EntityRegistrantName", "Apple Inc."),
        fact("dei:EntityCentralIndexKey", "0000320193"),
        fact("dei:DocumentType", "10-K"),
        fact("dei:DocumentPeriodEndDate", "2026-09-26"),
        fact("dei:DocumentFiscalYearFocus", "2026"),
        fact("dei:EntityRegistrantName", "Other", {"dei:LegalEntityAxis": "x"}),  # ignored
        XbrlFact(
            "f-1", "us-gaap:Revenues", Decimal(1), "1", "USD", None, 6, None, None, None, None
        ),
    ]
    meta = filing_metadata(facts)
    assert (meta.company, meta.cik, meta.form, str(meta.period_end), meta.fiscal_year) == (
        "Apple Inc.",
        "0000320193",
        "10-K",
        "2026-09-26",
        2026,
    )


def test_missing_metadata_stays_none() -> None:
    meta = filing_metadata([])
    assert (meta.company, meta.period_end, meta.fiscal_year) == (None, None, None)
