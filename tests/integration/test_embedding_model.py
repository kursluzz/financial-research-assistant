"""The real embedding model, when it is already in the local cache. Never downloads it.

CI has no cached model, so these tests are skipped there; `fin-assist index` downloads it.
"""

from pathlib import Path

import pytest

from fin_assist.config import Settings
from fin_assist.embedding import DIMENSIONS, MAX_TOKENS, EmbeddingError, FastEmbedder, load_embedder
from fin_assist.indexing import embedding_input
from fin_assist.ingest.chunking import tokens
from fin_assist.ingest.pipeline import ingest

FILING = Path(__file__).parents[1] / "fixtures" / "aapl-20260926.htm"


@pytest.fixture(scope="module")
def model() -> FastEmbedder:
    try:
        return load_embedder(
            Settings().embedding_cache_dir, query_instruction=True, local_files_only=True
        )
    except EmbeddingError:
        pytest.skip("the embedding model is not in the local cache")


def test_token_count_includes_the_special_tokens_and_is_not_truncated(model: FastEmbedder) -> None:
    assert model.count_tokens("hello") == 3  # [CLS] hello [SEP]
    assert model.count_tokens(" ".join(["word"] * 600)) == 602


def test_more_than_one_batch_of_passages(model: FastEmbedder) -> None:
    vectors = model.embed_passages([f"passage {i}" for i in range(33)])
    assert len(vectors) == 33
    assert {len(v) for v in vectors} == {DIMENSIONS}


def test_every_embedding_input_of_the_filing_fits_the_window(model: FastEmbedder) -> None:
    filing = ingest(FILING, size=tokens(model.count_tokens, MAX_TOKENS))
    tables = {t.id: t for t in filing.tables}
    counts = {c.id: model.count_tokens(embedding_input(c, tables)) for c in filing.chunks}
    assert max(counts.values()) <= MAX_TOKENS
