"""Write a parsed filing to Postgres: the filing, its sections, risk items, XBRL facts, tables and
chunks with their embeddings.

A filing is identified by the sha256 of its file. Writing it again replaces the earlier copy, in
one transaction: if anything fails, the earlier copy stays as it was.
"""

import dataclasses
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from importlib.metadata import version
from importlib.resources import files

import psycopg

from fin_assist.errors import IndexingError
from fin_assist.ingest.export import to_json
from fin_assist.ingest.models import Chunk, Filing, PageSpan, XbrlFact

# The dimension of `chunks.embedding` in schema.sql.
EMBEDDING_DIMENSIONS = 384

_SHOWN_PROBLEMS = 5


@dataclass(frozen=True)
class Embedded:
    """What was embedded for one chunk, and its vector."""

    input: str
    vector: Sequence[float]


@dataclass(frozen=True)
class FilingMetadata:
    company: str | None
    cik: str | None
    form: str | None
    period_end: date | None
    fiscal_year: int | None


def apply_schema(connection: psycopg.Connection) -> None:
    """Create the tables that do not exist yet. Does not change tables that exist."""
    connection.execute(files("fin_assist.store").joinpath("schema.sql").read_bytes())


def filing_metadata(facts: Iterable[XbrlFact]) -> FilingMetadata:
    """The filing's identity from its cover-page (dei) facts."""
    dei = {
        fact.concept.removeprefix("dei:"): fact.text_value.strip()
        for fact in facts
        if fact.concept.startswith("dei:") and not fact.dimensions
    }
    period_end = dei.get("DocumentPeriodEndDate")
    fiscal_year = dei.get("DocumentFiscalYearFocus")
    return FilingMetadata(
        company=dei.get("EntityRegistrantName"),
        cik=dei.get("EntityCentralIndexKey"),
        form=dei.get("DocumentType"),
        period_end=date.fromisoformat(period_end) if period_end else None,
        fiscal_year=int(fiscal_year) if fiscal_year and fiscal_year.isdigit() else None,
    )


def check_filing(filing: Filing, embedded: Mapping[str, Embedded]) -> None:
    """Refuse a filing that would be stored inconsistently.

    The foreign key from a chunk's `risk_index` only says that the risk item exists; this also
    checks that it is a risk factor, not a category heading.
    """
    kinds = {risk.index: risk.kind for risk in filing.risks}
    problems: list[str] = []
    for chunk in filing.chunks:
        if chunk.risk_index is not None and kinds.get(chunk.risk_index) != "risk":
            found = kinds.get(chunk.risk_index, "missing")
            problems.append(
                f"chunk {chunk.id}: risk_index {chunk.risk_index} is not a risk factor ({found})"
            )
        item = embedded.get(chunk.id)
        if item is None:
            problems.append(f"chunk {chunk.id}: no embedding")
        elif len(item.vector) != EMBEDDING_DIMENSIONS:
            problems.append(
                f"chunk {chunk.id}: embedding has {len(item.vector)} dimensions, "
                f"the index expects {EMBEDDING_DIMENSIONS}"
            )
    if problems:
        more = len(problems) - _SHOWN_PROBLEMS
        shown = "; ".join(problems[:_SHOWN_PROBLEMS]) + (f"; and {more} more" if more > 0 else "")
        raise IndexingError(f"{filing.source_name} was not indexed: {shown}")


def write_filing(
    connection: psycopg.Connection,
    filing: Filing,
    embedded: Mapping[str, Embedded],
    *,
    embedding_model: str,
) -> int:
    """Store the filing, replacing an earlier copy with the same sha256. Returns its id."""
    check_filing(filing, embedded)
    meta = filing_metadata(filing.facts)
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("DELETE FROM filings WHERE sha256 = %s", (filing.sha256,))
        cursor.execute(
            """
            INSERT INTO filings (sha256, source_name, company, cik, form, period_end,
                                 fiscal_year, parser, embedding_model, diagnostics)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
            RETURNING id
            """,
            (
                filing.sha256,
                filing.source_name,
                meta.company,
                meta.cik,
                meta.form,
                meta.period_end,
                meta.fiscal_year,
                f"edgartools {version('edgartools')}",
                embedding_model,
                json.dumps(list(filing.diagnostics)),
            ),
        )
        row = cursor.fetchone()
        assert row is not None
        filing_id: int = row[0]
        cursor.executemany(
            "INSERT INTO sections VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [(filing_id, s.id, s.part, s.item, s.title, *_pages(s.pages)) for s in filing.sections],
        )
        cursor.executemany(
            "INSERT INTO risk_items VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (filing_id, r.index, r.kind, r.text, r.category, r.block_id, *_pages(r.pages))
                for r in filing.risks
            ],
        )
        cursor.executemany(
            """
            INSERT INTO xbrl_facts VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                           %s::jsonb)
            """,
            [_fact_row(filing_id, fact) for fact in filing.facts],
        )
        cursor.executemany(
            "INSERT INTO doc_tables VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)",
            [
                (filing_id, t.id, t.section_id, t.title, t.units_note, *_pages(t.pages), to_json(t))
                for t in filing.tables
            ],
        )
        cursor.executemany(
            """
            INSERT INTO chunks (filing_id, id, kind, text, embed_input, section_id, section_path,
                                page_start, page_end, block_ids, risk_index, table_id, xrefs,
                                tsv, embedding)
            VALUES (%(filing_id)s, %(id)s, %(kind)s, %(text)s, %(embed_input)s, %(section_id)s,
                    %(section_path)s, %(page_start)s, %(page_end)s, %(block_ids)s,
                    %(risk_index)s, %(table_id)s, %(xrefs)s::jsonb,
                    to_tsvector('english', array_to_string(%(section_path)s::text[], ' ') || ' '
                                           || %(text)s),
                    %(embedding)s::vector)
            """,
            [_chunk_row(filing_id, chunk, embedded[chunk.id]) for chunk in filing.chunks],
        )
    return filing_id


def _pages(pages: PageSpan) -> tuple[int | None, int | None]:
    return pages.start, pages.end


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _fact_row(filing_id: int, fact: XbrlFact) -> tuple[object, ...]:
    return (
        filing_id,
        fact.id,
        fact.concept,
        fact.value,
        fact.text_value,
        fact.unit,
        fact.decimals,
        fact.ixbrl_scale,
        fact.sign,
        _date(fact.period_start),
        _date(fact.period_end),
        _date(fact.instant),
        json.dumps(fact.dimensions),
    )


def _chunk_row(filing_id: int, chunk: Chunk, item: Embedded) -> dict[str, object]:
    return {
        "filing_id": filing_id,
        "id": chunk.id,
        "kind": chunk.kind,
        "text": chunk.text,
        "embed_input": item.input,
        "section_id": chunk.section_id,
        "section_path": list(chunk.section_path),
        "page_start": chunk.pages.start,
        "page_end": chunk.pages.end,
        "block_ids": list(chunk.block_ids),
        "risk_index": chunk.risk_index,
        "table_id": chunk.table_id,
        "xrefs": json.dumps([dataclasses.asdict(xref) for xref in chunk.xrefs]),
        "embedding": _vector(item.vector),
    }


def _vector(values: Sequence[float]) -> str:
    """pgvector's text form, so no extra client library is needed."""
    return "[" + ",".join(repr(float(v)) for v in values) + "]"
