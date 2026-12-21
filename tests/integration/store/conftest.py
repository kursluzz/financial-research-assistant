"""Fixtures for the store tests; they use the throwaway database of `database_url`."""

import hashlib
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from fin_assist.ingest.models import Filing
from fin_assist.ingest.pipeline import ingest
from fin_assist.store.repository import EMBEDDING_DIMENSIONS, Embedded, apply_schema

FILING = Path(__file__).parents[2] / "fixtures" / "aapl-20260926.htm"


@pytest.fixture
def connection(database_url: str) -> Iterator[psycopg.Connection]:
    """An empty index: the schema exists and holds no filing."""
    with psycopg.connect(database_url, autocommit=True) as conn:
        apply_schema(conn)
        conn.execute("TRUNCATE filings CASCADE")
        yield conn


@pytest.fixture(scope="session")
def filing() -> Filing:
    return ingest(FILING)


def fake_vector(text: str) -> list[float]:
    """A deterministic unit vector; store tests do not need meaningful embeddings."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[int(hashlib.sha1(text.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS] = 1.0
    return vector


@pytest.fixture(scope="session")
def embedded(filing: Filing) -> dict[str, Embedded]:
    return {c.id: Embedded(c.embed_text, fake_vector(c.embed_text)) for c in filing.chunks}
