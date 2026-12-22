"""Shared fixtures, and the rule that gives every test its category marker.

A test's category is the folder it lives in: tests/unit, tests/integration, tests/eval or
tests/e2e. The marker of the same name is added here, so `pytest -m unit` and the folder always
agree and no test can be left without a category.
"""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from fin_assist.config import Settings

CATEGORIES = ("unit", "integration", "eval", "e2e")

# Tests that need Postgres drop and create only this database, on the server of DATABASE_URL
# (the project's Compose Postgres by default), so they never touch the working index.
TEST_DATABASE = "fin_assist_test"

# Every variable Settings reads. Tests start from a clean environment so the developer's real
# .env or shell cannot change their outcome.
_SETTINGS_ENV = [
    "LLM_PROVIDER",
    "LLM_MODEL",
    "LLM_MAX_TOKENS",
    "AWS_REGION",
    "AWS_PROFILE",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "ANTHROPIC_API_KEY",
    "TAVILY_API_KEY",
    "DATABASE_URL",
    "EMBEDDING_CACHE_DIR",
    "EMBEDDING_QUERY_INSTRUCTION",
    "RETRIEVAL_TOP_K",
    "RETRIEVAL_CANDIDATES",
    "RRF_K",
    "PLANNING_ENABLED",
    "AGENT_TOOL_ROUNDS",
    "HISTORY_TURNS",
    "WEB_SEARCH_RESULTS",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "LANGFUSE_BASE_URL",
]


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[pytest.MonkeyPatch]:
    """Remove every setting from the environment; the test sets only what it needs."""
    for name in _SETTINGS_ENV:
        monkeypatch.delenv(name, raising=False)
    yield monkeypatch


@pytest.fixture(scope="session")
def database_url() -> str:
    """A new, empty test database; its URL."""
    url = Settings().database_url
    assert conninfo_to_dict(url).get("dbname") != TEST_DATABASE, "DATABASE_URL is the test DB"
    with psycopg.connect(url, autocommit=True) as admin:
        name = sql.Identifier(TEST_DATABASE)
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
    return make_conninfo(url, dbname=TEST_DATABASE)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Mark each test with the category of its folder; refuse tests outside the four folders."""
    tests_dir = Path(__file__).parent
    for item in items:
        category = item.path.relative_to(tests_dir).parts[0]
        if category not in CATEGORIES:
            raise pytest.UsageError(
                f"{item.nodeid}: put the test under tests/{{{','.join(CATEGORIES)}}}/"
            )
        item.add_marker(getattr(pytest.mark, category))
