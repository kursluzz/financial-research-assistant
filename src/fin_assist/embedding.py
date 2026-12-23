"""Local text embeddings with fastembed: no API key, no network after the first download.

The model is BAAI/bge-small-en-v1.5 (384 dimensions, a 512-token window). fastembed truncates
longer inputs without saying so; `count_tokens` gives the real length, so callers check it first.
"""

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Protocol, cast

from tokenizers import Tokenizer

from fin_assist.errors import FinAssistError

MODEL = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384
MAX_TOKENS = 512
BATCH_SIZE = 32
# BGE's instruction for short queries against passages. Passages are embedded without it.
# Provisional: the retrieval evaluation compares queries with and without it.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class EmbeddingError(FinAssistError):
    """The model cannot be loaded, or it returned something unexpected."""


class Embedder(Protocol):
    """What indexing and search need from an embedding model."""

    model: str
    max_tokens: int

    def count_tokens(self, text: str) -> int:
        """The number of tokens the model reads for `text`, special tokens included."""
        ...

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class TextModel(Protocol):
    """The part of fastembed's TextEmbedding that is used here."""

    def passage_embed(self, texts: Iterable[str], **kwargs: Any) -> Iterable[Any]: ...

    def query_embed(self, query: str | Iterable[str], **kwargs: Any) -> Iterable[Any]: ...


class FastEmbedder:
    def __init__(self, model: TextModel, tokenizer: Tokenizer, *, query_instruction: bool) -> None:
        self.model = MODEL
        self.max_tokens = MAX_TOKENS
        self._model = model
        # A copy without truncation, so a count is the real length, not at most the window.
        self._counter = Tokenizer.from_str(tokenizer.to_str())
        self._counter.no_truncation()
        self._counter.no_padding()
        self._prefix = QUERY_INSTRUCTION if query_instruction else ""

    def count_tokens(self, text: str) -> int:
        return len(self._counter.encode(text).ids)

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = [_checked(v) for v in self._model.passage_embed(texts, batch_size=BATCH_SIZE)]
        if len(vectors) != len(texts):
            raise EmbeddingError(f"asked for {len(texts)} embeddings, got {len(vectors)}")
        return vectors

    def embed_query(self, text: str) -> list[float]:
        query = self._prefix + text
        tokens = self.count_tokens(query)
        if tokens > self.max_tokens:
            raise EmbeddingError(
                f"the question is {tokens} tokens; the model reads at most {self.max_tokens}"
            )
        (vector,) = list(self._model.query_embed([query]))
        return _checked(vector)


def _checked(vector: Iterable[Any]) -> list[float]:
    values = [float(v) for v in vector]
    if len(values) != DIMENSIONS:
        raise EmbeddingError(f"the model returned {len(values)} dimensions, not {DIMENSIONS}")
    return values


def load_embedder(
    cache_dir: Path, *, query_instruction: bool, local_files_only: bool = False
) -> FastEmbedder:
    """Load the model from `cache_dir`, downloading it there first unless `local_files_only`."""
    from fastembed import TextEmbedding  # slow import; only commands that embed pay for it
    from loguru import logger  # fastembed's logger

    # Looking in the cache only, fastembed logs errors for a model that is simply not there yet;
    # the caller reports that itself.
    if local_files_only:
        logger.disable("fastembed")
    try:
        model = TextEmbedding(MODEL, cache_dir=str(cache_dir), local_files_only=local_files_only)
    except Exception as error:  # fastembed raises plain exceptions for download and load errors
        raise EmbeddingError(f"cannot load {MODEL} into {cache_dir}: {error}") from error
    finally:
        if local_files_only:
            logger.enable("fastembed")
    # fastembed keeps the tokenizer on its ONNX model object; it has no public accessor.
    tokenizer = cast(Tokenizer, model.model.tokenizer)  # type: ignore[attr-defined]
    return FastEmbedder(model, tokenizer, query_instruction=query_instruction)
