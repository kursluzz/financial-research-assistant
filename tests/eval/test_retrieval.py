"""Retrieval quality on Apple's 10-K with the real embedding model (no LLM calls, no cost).

Indexes the pinned filing into the throwaway test database, then runs the question set.
Skipped when the embedding model is not in the local cache; `fin-assist index` downloads it.
"""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from fin_assist.config import Settings
from fin_assist.embedding import EmbeddingError, FastEmbedder, load_embedder
from fin_assist.evals.retrieval import CONFIGS, TOP_K, Outcome, load_questions, metrics, run
from fin_assist.indexing import index_filing

FILING = Path(__file__).parents[1] / "fixtures" / "aapl-20260926.htm"
QUESTIONS = Path(__file__).parent / "retrieval_questions.toml"
# Hybrid search finds 26 of 27 targets (0.96); two more misses fail the test.
MIN_RECALL_AT_8 = 0.90
# Example targets that search alone does not reach; the agent finds them with a second search
# (docs/research/retrieval-eval.md, Decisions). A fix shows up here as well as a new miss.
KNOWN_MISSES = ["margin-pressure: MD&A explanation of the Products gross margin"]


def embedder(query_instruction: bool) -> FastEmbedder:
    try:
        return load_embedder(
            Settings().embedding_cache_dir,
            query_instruction=query_instruction,
            local_files_only=True,
        )
    except EmbeddingError:
        pytest.skip("the embedding model is not in the local cache")


@pytest.fixture(scope="module")
def hybrid(database_url: str) -> Iterator[list[Outcome]]:
    """Hybrid search with expansion, the configuration the agent will use."""
    embedders = {flag: embedder(flag) for flag in (True, False)}
    with psycopg.connect(database_url, autocommit=True) as connection:
        index_filing(FILING, connection, embedders[True])
        config = next(c for c in CONFIGS if c.name == "hybrid + expansion")
        yield run(connection, embedders, load_questions(QUESTIONS), [config])[config.name]


def test_the_targets_of_the_example_queries_are_in_the_top_8_but_the_known_miss(
    hybrid: list[Outcome],
) -> None:
    missed = [
        f"{o.question.id}: {t.name}"
        for o in hybrid
        if o.question.example is not None
        for t, rank in zip(o.question.targets, o.ranks, strict=True)
        if rank is None or rank > TOP_K
    ]
    assert missed == KNOWN_MISSES


def test_recall_at_8(hybrid: list[Outcome]) -> None:
    assert metrics(hybrid).recall_at_8 >= MIN_RECALL_AT_8
