"""Hybrid search on Apple's 10-K, indexed with the stand-in embedder.

Full text is real here; the stand-in vectors only match a text identical to an embedded input.
"""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from fin_assist.indexing import index_filing
from fin_assist.retrieval.retrieve import retrieve
from fin_assist.retrieval.search import (
    CANDIDATE_QUERY,
    OR_QUERY,
    Filters,
    SearchError,
    SearchSettings,
    candidate_params,
    note_scope,
    resolve_filing,
    search,
)
from fin_assist.store.debug import render_sql

from .fakes import FakeEmbedder

FILING = Path(__file__).parents[2] / "fixtures" / "aapl-20260926.htm"
NOTE_8 = ("Part II", "Item 8. Financial Statements and Supplementary Data", "Note 8 – Income Taxes")


@pytest.fixture(scope="module")
def db(database_url: str) -> Iterator[psycopg.Connection]:
    """The filing indexed once for the module; the tests only read."""
    with psycopg.connect(database_url, autocommit=True) as connection:
        from fin_assist.store.repository import apply_schema

        apply_schema(connection)
        connection.execute("TRUNCATE filings CASCADE")
        index_filing(FILING, connection, FakeEmbedder())
        yield connection


def or_query(db: psycopg.Connection, question: str) -> str | None:
    row = db.execute("SELECT " + OR_QUERY + "::text", {"question": question}).fetchone()  # type: ignore[operator]
    assert row is not None
    return row[0]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (
            "What share of net sales did Apple spend on R&D?",
            "'appl' | 'd' | 'net' | 'r' | 'sale' | 'share' | 'spend'",
        ),
        ("income taxes", "'incom' | 'tax'"),  # stemmed like the chunks
        ("per-share amounts", "'amount' | 'per' | 'per-shar' | 'share'"),  # one lexeme, no phrase
        ('Apple\'s "R&D" spend: 10%? (y) <z> a|b !c d*', None),  # checked below: no error
        ("O'Neil it's a\\b", None),
    ],
)
def test_the_question_becomes_an_or_of_its_lexemes(
    db: psycopg.Connection, question: str, expected: str | None
) -> None:
    query = or_query(db, question)
    assert query is not None
    assert " & " not in query and "<->" not in query
    if expected is not None:
        assert query == expected


@pytest.mark.parametrize("question", ["", "   ", "the and of what is", "?!"])
def test_a_question_without_lexemes_gives_no_full_text_query(
    db: psycopg.Connection, question: str
) -> None:
    assert or_query(db, question) is None


def test_stop_words_only_still_return_vector_hits(db: psycopg.Connection) -> None:
    hits = search(db, FakeEmbedder(), "what is the")
    assert len(hits) == 8
    assert all(h.fts_rank is None and h.vector_rank is not None for h in hits)


def test_full_text_finds_a_figure_and_its_table(db: psycopg.Connection) -> None:
    hits = search(db, FakeEmbedder(), "research and development 45,765", mode="fts")
    tables = [h for h in hits if h.table is not None]
    assert tables, [h.chunk_id for h in hits]
    assert all(h.fts_rank is not None for h in hits)
    assert [h.fts_rank for h in hits] == sorted(h.fts_rank or 0 for h in hits)
    assert tables[0].table is not None and tables[0].table["id"] == tables[0].table_id


def test_hybrid_score_is_the_sum_over_both_lists(db: psycopg.Connection) -> None:
    hits = search(db, FakeEmbedder(), "gross margin percentage")
    for hit in hits:
        expected = sum(1 / (60 + r) for r in (hit.fts_rank, hit.vector_rank) if r is not None)
        assert hit.score == pytest.approx(expected)
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_vector_mode_finds_the_identically_embedded_chunk_first(db: psycopg.Connection) -> None:
    row = db.execute("SELECT id, embed_input FROM chunks WHERE kind = 'table' LIMIT 1").fetchone()
    assert row is not None
    hits = search(db, FakeEmbedder(), row[1], mode="vector")
    assert hits[0].chunk_id == row[0]
    assert hits[0].vector_rank == 1


def test_filters_by_section_kind_and_path(db: psycopg.Connection) -> None:
    embedder = FakeEmbedder()
    in_1a = search(db, embedder, "supply chain", filters=Filters(section_ids=("part_i_item_1a",)))
    assert in_1a and {h.section_id for h in in_1a} == {"part_i_item_1a"}
    tables = search(db, embedder, "net sales", filters=Filters(kind="table"))
    assert tables and {h.kind for h in tables} == {"table"}
    note = search(db, embedder, "tax", filters=Filters(path_prefix=NOTE_8))
    assert note and all(h.section_path[:3] == NOTE_8 for h in note)


def test_top_k_and_candidates_are_respected(db: psycopg.Connection) -> None:
    hits = search(db, FakeEmbedder(), "iPhone net sales", settings=SearchSettings(top_k=3))
    assert len(hits) == 3


def test_a_filing_embedded_with_another_model_is_refused(db: psycopg.Connection) -> None:
    other = FakeEmbedder()
    other.model = "another-model"
    with pytest.raises(SearchError, match="run `fin-assist index FILE` again"):
        resolve_filing(db, other.model, None)
    with pytest.raises(SearchError, match="filing 999 is not indexed"):
        resolve_filing(db, FakeEmbedder.model, 999)


def chunk_with_reference(db: psycopg.Connection, kind: str) -> tuple[str, str, dict[str, str]]:
    row = db.execute(
        """
        SELECT c.id, c.embed_input, x FROM chunks c, jsonb_array_elements(c.xrefs) AS x
        WHERE x->>'kind' = %s AND x->>'section_id' IS NOT NULL ORDER BY c.id LIMIT 1
        """,
        (kind,),
    ).fetchone()
    assert row is not None
    return row[0], row[1], row[2]


@pytest.mark.parametrize("kind", ["note", "item"])
def test_each_added_chunk_lies_in_the_scope_of_a_reference_named_in_its_via(
    db: psycopg.Connection, kind: str
) -> None:
    source, text, _ = chunk_with_reference(db, kind)
    hits = retrieve(db, FakeEmbedder(), text, mode="vector", settings=SearchSettings(top_k=1))
    assert hits[0].chunk_id == source
    assert hits[0].via == ()
    references = {x.raw: x for x in hits[0].xrefs}
    added = hits[1:]
    assert 1 <= len(added) <= 4
    assert len({h.chunk_id for h in hits}) == len(hits)
    filing_id = resolve_filing(db, FakeEmbedder.model, None)
    for chunk in added:
        assert chunk.via
        for via in chunk.via:
            assert via.chunk == source
            xref = references[via.reference]
            assert xref.section_id is not None
            if xref.kind == "note":
                prefix = note_scope(db, filing_id, xref.section_id, xref.target)
                assert prefix is not None and chunk.section_path[:3] == prefix
            else:
                assert chunk.section_id == xref.section_id


def test_note_1_does_not_match_note_10_or_later(db: psycopg.Connection) -> None:
    filing_id = resolve_filing(db, FakeEmbedder.model, None)
    prefix = note_scope(db, filing_id, "part_ii_item_8", "Note 1")
    assert prefix is not None and prefix[2].startswith("Note 1 ")
    assert note_scope(db, filing_id, "part_ii_item_8", "Note 99") is None


def test_expansion_can_be_turned_off(db: psycopg.Connection) -> None:
    _, text, _ = chunk_with_reference(db, "note")
    hits = retrieve(
        db,
        FakeEmbedder(),
        text,
        mode="vector",
        settings=SearchSettings(top_k=1),
        expand_references=False,
    )
    assert len(hits) == 1


def test_the_rendered_candidate_query_runs_as_it_is(db: psycopg.Connection) -> None:
    filing_id = resolve_filing(db, FakeEmbedder.model, None)
    question = "Apple's \"R&D\" spend: O'Neil a\\b?"
    params = candidate_params(
        filing_id,
        question,
        FakeEmbedder().embed_query(question),
        Filters(kind="text", path_prefix=("Part II",)),
        SearchSettings(),
    )
    rendered = render_sql(db, CANDIDATE_QUERY, params)
    assert "%(" not in rendered
    expected = db.execute(CANDIDATE_QUERY, params).fetchall()
    assert expected
    assert db.execute(rendered.encode()).fetchall() == expected
