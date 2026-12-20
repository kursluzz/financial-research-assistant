"""A throwaway database for the store tests, so they never touch the working index.

The tests drop and create only the database named in TEST_DATABASE, on the server of
DATABASE_URL (the project's Compose Postgres by default).
"""

import hashlib
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from fin_assist.config import Settings
from fin_assist.ingest.models import Filing
from fin_assist.ingest.pipeline import ingest
from fin_assist.store.repository import EMBEDDING_DIMENSIONS, Embedded, apply_schema

TEST_DATABASE = "fin_assist_test"
FILING = Path(__file__).parents[2] / "fixtures" / "aapl-20260926.htm"


@pytest.fixture(scope="session")
def database_url() -> str:
    url = Settings().database_url
    assert conninfo_to_dict(url).get("dbname") != TEST_DATABASE, "DATABASE_URL is the test DB"
    with psycopg.connect(url, autocommit=True) as admin:
        name = sql.Identifier(TEST_DATABASE)
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
    return make_conninfo(url, dbname=TEST_DATABASE)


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
