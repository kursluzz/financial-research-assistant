r"""Hybrid search over one indexed filing: full text and vectors, fused by reciprocal rank.

One SQL query returns two candidate lists over the same filtered chunks: full-text matches ranked
by `ts_rank_cd`, and the nearest embeddings by cosine distance. They are fused in Python
(`fusion.rrf`), which keeps the ranks of each list on every hit so a ranking can be explained.

Full text uses OR, not AND: `websearch_to_tsquery` and `plainto_tsquery` require every term, which
finds nothing for most questions. The question goes through the same `english` configuration as
the chunks; each lexeme is quoted (a quote doubled, a backslash escaped) and the lexemes are
joined with `|` into a tsquery. A question of stop words gives no query, and then only the vector
list ranks.

The search is exact: no approximate index. At a few hundred chunks a scan is fast, and filters
cannot lower recall the way they do after an approximate search.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import psycopg

from fin_assist.embedding import Embedder
from fin_assist.errors import FinAssistError
from fin_assist.ingest.models import CrossRef, PageSpan
from fin_assist.retrieval.fusion import rrf

Mode = Literal["hybrid", "fts", "vector"]

# The question as an OR of its lexemes; NULL when it has none. Uses the %(question)s parameter.
OR_QUERY = r"""
(SELECT string_agg('''' || replace(replace(lexeme, '\', '\\'), '''', '''''') || '''', ' | ')
        ::tsquery
 FROM unnest(tsvector_to_array(to_tsvector('english', %(question)s))) AS lexeme)
"""

CANDIDATE_QUERY = (
    """
WITH q AS (
    SELECT """
    + OR_QUERY
    + """ AS tsq, %(vector)s::vector AS vec
),
scope AS (
    SELECT c.id, c.tsv, c.embedding
    FROM chunks c
    WHERE c.filing_id = %(filing_id)s
      AND (cardinality(%(sections)s::text[]) = 0 OR c.section_id = ANY(%(sections)s::text[]))
      AND (%(kind)s::text IS NULL OR c.kind = %(kind)s::text)
      AND (cardinality(%(prefix)s::text[]) = 0
           OR c.section_path[1:cardinality(%(prefix)s::text[])] = %(prefix)s::text[])
),
fts AS (
    SELECT s.id, row_number() OVER (ORDER BY ts_rank_cd(s.tsv, q.tsq) DESC, s.id) AS rank
    FROM scope s, q
    WHERE q.tsq IS NOT NULL AND s.tsv @@ q.tsq
    ORDER BY rank
    LIMIT %(candidates)s
),
vec AS (
    SELECT s.id, row_number() OVER (ORDER BY s.embedding <=> q.vec, s.id) AS rank
    FROM scope s, q
    ORDER BY rank
    LIMIT %(candidates)s
)
SELECT c.id, c.kind, c.text, c.section_id, c.section_path, c.page_start, c.page_end,
       c.risk_index, c.table_id, t.data, c.xrefs, f.rank, v.rank
FROM (SELECT id FROM fts UNION SELECT id FROM vec) AS ids
JOIN chunks c ON c.filing_id = %(filing_id)s AND c.id = ids.id
LEFT JOIN fts f ON f.id = ids.id
LEFT JOIN vec v ON v.id = ids.id
LEFT JOIN doc_tables t ON t.filing_id = c.filing_id AND t.id = c.table_id
"""
)


class SearchError(FinAssistError):
    """Search cannot run on the index as it is; the message says what to do."""


@dataclass(frozen=True)
class Filters:
    section_ids: tuple[str, ...] = ()
    kind: Literal["text", "table"] | None = None
    path_prefix: tuple[str, ...] = ()  # e.g. ("Part II", "Item 8. ...", "Note 8 – Income Taxes")


@dataclass(frozen=True)
class SearchSettings:
    top_k: int = 8
    candidates: int = 40
    rrf_k: int = 60


@dataclass(frozen=True)
class Via:
    """How an expanded hit was reached: the hit that refers to it and the reference's text."""

    chunk: str
    reference: str


@dataclass(frozen=True)
class Hit:
    chunk_id: str
    kind: str
    text: str
    section_id: str | None
    section_path: tuple[str, ...]
    pages: PageSpan
    risk_index: int | None
    table_id: str | None
    table: dict[str, Any] | None  # the stored table JSON, for a table chunk
    xrefs: tuple[CrossRef, ...]
    fts_rank: int | None  # rank in the full-text list, None if not in it
    vector_rank: int | None
    score: float  # fused score; for a single-list mode, 1 / (k + rank) in that list
    via: tuple[Via, ...] = field(default=())


def resolve_filing(connection: psycopg.Connection, model: str, filing_id: int | None) -> int:
    """The filing to search: the given one, or the only one indexed. Checks the model."""
    rows = connection.execute("SELECT id, embedding_model FROM filings ORDER BY id").fetchall()
    indexed: dict[int, str] = {row[0]: row[1] for row in rows}
    if not indexed:
        raise SearchError("no filing is indexed; run `fin-assist index FILE` first")
    if filing_id is None:
        if len(indexed) > 1:
            raise SearchError(f"{len(indexed)} filings are indexed ({sorted(indexed)}); pick one")
        filing_id = next(iter(indexed))
    if filing_id not in indexed:
        raise SearchError(f"filing {filing_id} is not indexed")
    if indexed[filing_id] != model:
        raise SearchError(
            f"filing {filing_id} was embedded with {indexed[filing_id]}, search uses {model}; "
            "run `fin-assist index FILE` again"
        )
    return filing_id


def search(
    connection: psycopg.Connection,
    embedder: Embedder,
    question: str,
    *,
    filing_id: int | None = None,
    filters: Filters = Filters(),
    settings: SearchSettings = SearchSettings(),
    mode: Mode = "hybrid",
) -> list[Hit]:
    """The top `settings.top_k` chunks for the question, best first."""
    filing_id = resolve_filing(connection, embedder.model, filing_id)
    vector = embedder.embed_query(question)
    return search_with_vector(
        connection, filing_id, question, vector, filters=filters, settings=settings, mode=mode
    )


def search_with_vector(
    connection: psycopg.Connection,
    filing_id: int,
    question: str,
    vector: Sequence[float],
    *,
    filters: Filters,
    settings: SearchSettings,
    mode: Mode = "hybrid",
) -> list[Hit]:
    """`search` with the question already embedded, so a caller can reuse its vector."""
    params = candidate_params(filing_id, question, vector, filters, settings)
    rows = connection.execute(CANDIDATE_QUERY, params).fetchall()
    by_id = {row[0]: row for row in rows}
    fts = _ranked(rows, 11)
    vec = _ranked(rows, 12)
    lists = {"hybrid": [fts, vec], "fts": [fts], "vector": [vec]}[mode]
    fused = rrf(lists, settings.rrf_k)[: settings.top_k]
    return [_hit(by_id[chunk_id], score) for chunk_id, score in fused]


def candidate_params(
    filing_id: int,
    question: str,
    vector: Sequence[float],
    filters: Filters,
    settings: SearchSettings,
) -> dict[str, Any]:
    """The parameters of the candidate query, `CANDIDATE_QUERY`."""
    return {
        "question": question,
        "vector": "[" + ",".join(repr(float(v)) for v in vector) + "]",
        "filing_id": filing_id,
        "sections": list(filters.section_ids),
        "kind": filters.kind,
        "prefix": list(filters.path_prefix),
        "candidates": settings.candidates,
    }


def _ranked(rows: Sequence[tuple[Any, ...]], column: int) -> list[str]:
    """The chunk ids that have a rank in `column`, in rank order."""
    ranked: list[tuple[int, str]] = [
        (row[column], row[0]) for row in rows if row[column] is not None
    ]
    return [chunk_id for _, chunk_id in sorted(ranked)]


def _hit(row: tuple[Any, ...], score: float) -> Hit:
    return Hit(
        chunk_id=row[0],
        kind=row[1],
        text=row[2],
        section_id=row[3],
        section_path=tuple(row[4]),
        pages=PageSpan(row[5], row[6]),
        risk_index=row[7],
        table_id=row[8],
        table=row[9],
        xrefs=tuple(CrossRef(**xref) for xref in row[10]),
        fts_rank=row[11],
        vector_rank=row[12],
        score=score,
    )


def note_scope(
    connection: psycopg.Connection, filing_id: int, section_id: str, note: str
) -> tuple[str, ...] | None:
    """The section path prefix of a Note ("Note 8") inside a section, if the filing has it."""
    row = connection.execute(
        """
        SELECT DISTINCT section_path[1:3] FROM chunks
        WHERE filing_id = %s AND section_id = %s AND section_path[3] ~ %s
        """,
        (filing_id, section_id, "^" + re.escape(note) + r"\M"),
    ).fetchone()
    return tuple(row[0]) if row is not None else None
