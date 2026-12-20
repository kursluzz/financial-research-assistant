"""`index_filing` on Apple's 10-K with a stand-in embedder: no model download."""

from collections.abc import Sequence
from pathlib import Path

import psycopg

from fin_assist.indexing import index_filing
from fin_assist.ingest.models import Chunk
from fin_assist.ingest.pipeline import ingest

from .fakes import FakeEmbedder

FILING = Path(__file__).parents[2] / "fixtures" / "aapl-20260926.htm"


def words_of(chunks: Sequence[Chunk]) -> list[str]:
    return sorted(word for c in chunks if c.kind == "text" for word in c.text.split())


def test_index_stores_every_chunk_with_an_input_that_fits(connection: psycopg.Connection) -> None:
    embedder = FakeEmbedder()
    result = index_filing(FILING, connection, embedder)
    assert embedder.passage_calls == [len(result.filing.chunks)]
    rows = connection.execute("SELECT id, kind, embed_input FROM chunks").fetchall()
    assert len(rows) == len(result.filing.chunks)
    assert all(embedder.count_tokens(text) <= 512 for _, _, text in rows)
    assert result.over_limit == {}
    model = connection.execute("SELECT embedding_model FROM filings").fetchone()
    assert model == ("fake-embedder",)


def test_tables_are_embedded_as_descriptions_and_searched_in_full(
    connection: psycopg.Connection,
) -> None:
    index_filing(FILING, connection, FakeEmbedder())
    row = connection.execute(
        """
        SELECT c.embed_input, c.tsv @@ to_tsquery('simple', '45,765')
        FROM chunks c JOIN doc_tables t ON (t.filing_id, t.id) = (c.filing_id, c.table_id)
        WHERE t.title = 'CONSOLIDATED STATEMENTS OF OPERATIONS'
        """
    ).fetchone()
    assert row is not None
    embed_input, values_searchable = row
    assert "Rows: Net sales" in embed_input or "Research and development" in embed_input
    assert "45,765" not in embed_input
    assert values_searchable


def test_inputs_over_the_window_are_recorded_and_no_text_is_dropped(
    connection: psycopg.Connection,
) -> None:
    small = FakeEmbedder(max_tokens=60)
    result = index_filing(FILING, connection, small)
    assert result.over_limit  # long tables and long sentences cannot fit 60 tokens
    assert all(n > 60 for n in result.over_limit.values())
    row = connection.execute("SELECT diagnostics FROM filings").fetchone()
    assert row is not None
    recorded = " ".join(row[0])
    assert all(
        f"chunk {cid}: embedding input is {n} tokens" in recorded
        for cid, n in result.over_limit.items()
    )
    # Splitting to fit moves text between chunks but never drops it.
    default = ingest(FILING)
    assert words_of(result.filing.chunks) == words_of(default.chunks)


def test_indexing_again_replaces_the_filing(connection: psycopg.Connection) -> None:
    first = index_filing(FILING, connection, FakeEmbedder())
    second = index_filing(FILING, connection, FakeEmbedder())
    assert second.filing_id != first.filing_id
    counts = connection.execute(
        "SELECT (SELECT count(*) FROM filings), (SELECT count(*) FROM chunks)"
    ).fetchone()
    assert counts == (1, len(second.filing.chunks))
