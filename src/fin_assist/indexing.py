"""Index a filing: parse it, embed its chunks, store everything in Postgres.

Text chunks are sized by the embedding model's own token count, so they fit its window. A table
is one chunk whatever its size; it is embedded as a description (section path, title, units,
column headers, row labels) and its numbers are left to full-text search. An input that is still
longer than the window is embedded truncated by the model; it is recorded in the filing's
diagnostics, never dropped silently.
"""

import dataclasses
from dataclasses import dataclass
from pathlib import Path

import psycopg

from fin_assist.embedding import Embedder
from fin_assist.ingest.chunking import tokens
from fin_assist.ingest.models import Chunk, Filing, Table
from fin_assist.ingest.pipeline import ingest
from fin_assist.store.repository import Embedded, apply_schema, write_filing


@dataclass(frozen=True)
class IndexResult:
    filing_id: int
    filing: Filing
    over_limit: dict[str, int]  # chunk id -> tokens, for inputs longer than the model's window


def table_description(chunk: Chunk, table: Table) -> str:
    """What a table chunk is embedded as: what the table is about, without its values."""
    columns = [" ".join(column.header_path) for column in table.columns if column.header_path]
    labels = [row.label for row in table.rows if row.label]
    lines = [" > ".join(chunk.section_path), table.title or "", table.units_note or ""]
    lines += [f"Columns: {' | '.join(columns)}", f"Rows: {' | '.join(labels)}"]
    return "\n".join(line for line in lines if line)


def embedding_input(chunk: Chunk, tables: dict[str, Table]) -> str:
    if chunk.table_id is not None:
        return table_description(chunk, tables[chunk.table_id])
    return chunk.embed_text


def index_filing(path: Path, connection: psycopg.Connection, embedder: Embedder) -> IndexResult:
    """Parse, embed and store the filing at `path`, replacing an earlier copy of it."""
    filing = ingest(path, size=tokens(embedder.count_tokens, embedder.max_tokens))
    tables = {table.id: table for table in filing.tables}
    inputs = {chunk.id: embedding_input(chunk, tables) for chunk in filing.chunks}
    counts = {chunk_id: embedder.count_tokens(text) for chunk_id, text in inputs.items()}
    over_limit = {cid: n for cid, n in counts.items() if n > embedder.max_tokens}
    notes = tuple(
        f"chunk {cid}: embedding input is {n} tokens, the model reads the first "
        f"{embedder.max_tokens}; full-text search covers all of it"
        for cid, n in over_limit.items()
    )
    filing = dataclasses.replace(filing, diagnostics=filing.diagnostics + notes)
    vectors = embedder.embed_passages(list(inputs.values()))
    embedded = {
        chunk_id: Embedded(text, vector)
        for (chunk_id, text), vector in zip(inputs.items(), vectors, strict=True)
    }
    apply_schema(connection)
    filing_id = write_filing(connection, filing, embedded, embedding_model=embedder.model)
    return IndexResult(filing_id, filing, over_limit)
