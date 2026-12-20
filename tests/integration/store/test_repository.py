"""Writing Apple's 10-K to Postgres: everything M1 builds is stored, exactly and consistently."""

import dataclasses
import json
from datetime import date
from decimal import Decimal

import psycopg
import pytest
from psycopg import sql

from fin_assist.errors import IndexingError
from fin_assist.ingest.export import to_json
from fin_assist.ingest.models import Filing
from fin_assist.store.repository import Embedded, apply_schema, write_filing

MODEL = "BAAI/bge-small-en-v1.5"


def count(connection: psycopg.Connection, table: str) -> int:
    query = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
    row = connection.execute(query).fetchone()
    assert row is not None
    total: int = row[0]
    return total


def test_schema_can_be_applied_again(connection: psycopg.Connection) -> None:
    apply_schema(connection)
    apply_schema(connection)


def test_the_filing_is_stored_with_its_identity_and_every_part(
    connection: psycopg.Connection, filing: Filing, embedded: dict[str, Embedded]
) -> None:
    write_filing(connection, filing, embedded, embedding_model=MODEL)
    row = connection.execute(
        "SELECT company, cik, form, period_end, fiscal_year, parser, embedding_model, sha256"
        " FROM filings"
    ).fetchone()
    assert row == (
        "Apple Inc.",
        "0000320193",
        "10-K",
        date(2026, 9, 26),
        2026,
        "edgartools 6.7.0",
        MODEL,
        filing.sha256,
    )
    counts = {
        t: count(connection, t)
        for t in ("sections", "risk_items", "xbrl_facts", "doc_tables", "chunks")
    }
    assert counts == {
        "sections": 23,
        "risk_items": 33,
        "xbrl_facts": 1242,
        "doc_tables": 68,
        "chunks": 306,
    }


def test_tables_are_stored_exactly_as_parse_writes_them(
    connection: psycopg.Connection, filing: Filing, embedded: dict[str, Embedded]
) -> None:
    write_filing(connection, filing, embedded, embedding_model=MODEL)
    stored = dict(connection.execute("SELECT id, data FROM doc_tables").fetchall())
    assert stored == {t.id: json.loads(to_json(t)) for t in filing.tables}
    cell = connection.execute(
        """
        SELECT cell FROM doc_tables, jsonb_array_elements(data->'rows') AS r,
                         jsonb_array_elements(r->'cells') AS cell
        WHERE cell->'xbrl_fact_ids' ? 'f-91'
        """
    ).fetchone()
    assert cell is not None
    assert cell[0]["normalized_value"] == "45765000000"


def test_facts_keep_their_exact_values(
    connection: psycopg.Connection, filing: Filing, embedded: dict[str, Embedded]
) -> None:
    write_filing(connection, filing, embedded, embedding_model=MODEL)
    stored = dict(connection.execute("SELECT id, value FROM xbrl_facts").fetchall())
    assert stored == {f.id: f.value for f in filing.facts}
    assert stored["f-91"] == Decimal("45765000000")


def test_chunks_keep_their_references_and_embedding_input(
    connection: psycopg.Connection, filing: Filing, embedded: dict[str, Embedded]
) -> None:
    write_filing(connection, filing, embedded, embedding_model=MODEL)
    kinds = connection.execute(
        "SELECT DISTINCT r.kind FROM chunks c JOIN risk_items r"
        " ON (r.filing_id, r.idx) = (c.filing_id, c.risk_index)"
    ).fetchall()
    assert kinds == [("risk",)]
    rows = connection.execute(
        "SELECT id, section_path, block_ids, table_id, xrefs, embed_input FROM chunks"
    ).fetchall()
    stored = {r[0]: r[1:] for r in rows}
    for c in filing.chunks:
        assert stored[c.id] == (
            list(c.section_path),
            list(c.block_ids),
            c.table_id,
            [dataclasses.asdict(x) for x in c.xrefs],
            c.embed_text,
        )
    matches = connection.execute(
        "SELECT count(*) FROM chunks WHERE tsv @@ to_tsquery('english', 'research & development')"
    ).fetchone()
    assert matches is not None and matches[0] > 0


def test_full_text_vector_is_the_section_path_and_text_of_every_chunk(
    connection: psycopg.Connection, filing: Filing, embedded: dict[str, Embedded]
) -> None:
    write_filing(connection, filing, embedded, embedding_model=MODEL)
    rows = connection.execute(
        """
        SELECT id FROM chunks
        WHERE tsv IS DISTINCT FROM
              to_tsvector('english', array_to_string(section_path, ' ') || ' ' || text)
        """
    ).fetchall()
    assert rows == []
    assert count(connection, "chunks") == len(filing.chunks)


def test_a_risk_index_that_names_a_category_is_refused_and_nothing_is_written(
    connection: psycopg.Connection, filing: Filing, embedded: dict[str, Embedded]
) -> None:
    category = next(r.index for r in filing.risks if r.kind == "category")
    chunks = list(filing.chunks)
    position = next(i for i, c in enumerate(chunks) if c.risk_index is not None)
    chunks[position] = dataclasses.replace(chunks[position], risk_index=category)
    broken = dataclasses.replace(filing, chunks=tuple(chunks))
    with pytest.raises(IndexingError, match=f"chunk {chunks[position].id}: risk_index"):
        write_filing(connection, broken, embedded, embedding_model=MODEL)
    assert count(connection, "filings") == 0


def test_writing_again_replaces_the_filing(
    connection: psycopg.Connection, filing: Filing, embedded: dict[str, Embedded]
) -> None:
    write_filing(connection, filing, embedded, embedding_model=MODEL)
    write_filing(connection, filing, embedded, embedding_model=MODEL)
    assert (count(connection, "filings"), count(connection, "chunks")) == (1, 306)


def test_a_failed_write_keeps_the_previous_copy(
    connection: psycopg.Connection, filing: Filing, embedded: dict[str, Embedded]
) -> None:
    first = write_filing(connection, filing, embedded, embedding_model=MODEL)
    chunks = list(filing.chunks)
    position = next(i for i, c in enumerate(chunks) if c.table_id is not None)
    chunks[position] = dataclasses.replace(chunks[position], table_id="t99999")
    broken = dataclasses.replace(filing, chunks=tuple(chunks))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        write_filing(connection, broken, embedded, embedding_model=MODEL)
    row = connection.execute("SELECT id FROM filings").fetchone()
    assert row == (first,)
    assert count(connection, "chunks") == 306
