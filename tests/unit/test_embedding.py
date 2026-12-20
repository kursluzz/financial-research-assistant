"""FastEmbedder with a stand-in model and a small in-memory tokenizer: no download."""

from collections.abc import Iterable
from typing import Any

import pytest
from tokenizers import Tokenizer, models, pre_tokenizers

from fin_assist.embedding import (
    BATCH_SIZE,
    DIMENSIONS,
    QUERY_INSTRUCTION,
    EmbeddingError,
    FastEmbedder,
)


def tokenizer(truncate_at: int = 4) -> Tokenizer:
    """One token per word, truncated like fastembed's own tokenizer is."""
    tok = Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.WhitespaceSplit()  # type: ignore[assignment]
    tok.enable_truncation(truncate_at)  # pyright: ignore[reportUnknownMemberType]
    return tok


class StubModel:
    def __init__(self, dimensions: int = DIMENSIONS, drop: int = 0) -> None:
        self.dimensions = dimensions
        self.drop = drop
        self.batch_sizes: list[int] = []
        self.queries: list[str] = []

    def passage_embed(self, texts: Iterable[str], **kwargs: Any) -> Iterable[Any]:
        self.batch_sizes.append(kwargs["batch_size"])
        texts = list(texts)
        return [[0.5] * self.dimensions for _ in texts[: len(texts) - self.drop]]

    def query_embed(self, query: str | Iterable[str], **kwargs: Any) -> Iterable[Any]:
        self.queries += [query] if isinstance(query, str) else list(query)
        return [[0.25] * self.dimensions]


def embedder(model: StubModel, query_instruction: bool = True) -> FastEmbedder:
    return FastEmbedder(model, tokenizer(), query_instruction=query_instruction)


def test_token_count_is_the_real_length_not_the_truncated_one() -> None:
    assert embedder(StubModel()).count_tokens("one two three four five six") == 6


def test_passages_are_embedded_in_batches_of_32_with_the_index_dimension() -> None:
    model = StubModel()
    vectors = embedder(model).embed_passages(["a", "b", "c"])
    assert model.batch_sizes == [BATCH_SIZE] == [32]
    assert [len(v) for v in vectors] == [DIMENSIONS] * 3
    assert all(isinstance(x, float) for x in vectors[0])


def test_a_wrong_dimension_is_an_error() -> None:
    with pytest.raises(EmbeddingError, match="returned 768 dimensions, not 384"):
        embedder(StubModel(dimensions=768)).embed_passages(["a"])


def test_a_missing_vector_is_an_error() -> None:
    with pytest.raises(EmbeddingError, match="asked for 2 embeddings, got 1"):
        embedder(StubModel(drop=1)).embed_passages(["a", "b"])


def test_queries_get_the_instruction_and_passages_do_not() -> None:
    model = StubModel()
    embedder(model).embed_query("What is R&D?")
    assert model.queries == [QUERY_INSTRUCTION + "What is R&D?"]
    model = StubModel()
    embedder(model, query_instruction=False).embed_query("What is R&D?")
    assert model.queries == ["What is R&D?"]


def test_a_query_longer_than_the_window_is_refused_not_truncated() -> None:
    with pytest.raises(EmbeddingError, match=r"the question is 6\d\d tokens"):
        embedder(StubModel()).embed_query(" ".join(["word"] * 600))
