"""Retrieval as the agent will use it: hybrid search, then cross-reference expansion."""

import dataclasses

import psycopg

from fin_assist.embedding import Embedder
from fin_assist.ingest.models import CrossRef
from fin_assist.retrieval.expand import PER_REFERENCE, Scope, expand
from fin_assist.retrieval.search import (
    Filters,
    Hit,
    Mode,
    SearchSettings,
    note_scope,
    resolve_filing,
    search_with_vector,
)


def scope_of(connection: psycopg.Connection, filing_id: int, xref: CrossRef) -> Scope | None:
    """A note reference points at the chunks under the note's heading, an Item reference at
    the Item. An unresolved reference points nowhere."""
    if xref.section_id is None:
        return None
    if xref.kind == "note":
        prefix = note_scope(connection, filing_id, xref.section_id, xref.target)
        return Scope(path_prefix=prefix) if prefix is not None else None
    return Scope(section_ids=(xref.section_id,))


def retrieve(
    connection: psycopg.Connection,
    embedder: Embedder,
    question: str,
    *,
    filing_id: int | None = None,
    filters: Filters = Filters(),  # noqa: B008 (frozen, so a shared default is safe)
    settings: SearchSettings = SearchSettings(),  # noqa: B008
    mode: Mode = "hybrid",
    expand_references: bool = True,
) -> list[Hit]:
    """The top hits for the question, then up to four chunks their references lead to.

    The question is embedded once. Inside a reference's scope the caller's filters do not apply:
    the reference decides where to look.
    """
    filing_id = resolve_filing(connection, embedder.model, filing_id)
    vector = embedder.embed_query(question)
    hits = search_with_vector(
        connection, filing_id, question, vector, filters=filters, settings=settings, mode=mode
    )
    if not expand_references:
        return hits
    inner = dataclasses.replace(settings, top_k=len(hits) + PER_REFERENCE)

    def search_in(scope: Scope) -> list[Hit]:
        scoped = Filters(section_ids=scope.section_ids, path_prefix=scope.path_prefix)
        return search_with_vector(
            connection, filing_id, question, vector, filters=scoped, settings=inner, mode=mode
        )

    return expand(hits, lambda xref: scope_of(connection, filing_id, xref), search_in)
