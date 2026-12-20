"""A stand-in embedding model for tests: no download, deterministic vectors."""

import hashlib
from collections.abc import Sequence

from fin_assist.embedding import DIMENSIONS


class FakeEmbedder:
    """One token per word plus two special tokens; a deterministic vector per text."""

    model = "fake-embedder"

    def __init__(self, max_tokens: int = 512) -> None:
        self.max_tokens = max_tokens
        self.passage_calls: list[int] = []

    def count_tokens(self, text: str) -> int:
        return len(text.split()) + 2

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        self.passage_calls.append(len(texts))
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    @staticmethod
    def _vector(text: str) -> list[float]:
        vector = [0.0] * DIMENSIONS
        vector[int(hashlib.sha1(text.encode()).hexdigest(), 16) % DIMENSIONS] = 1.0
        return vector
