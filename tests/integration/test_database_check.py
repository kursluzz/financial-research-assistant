"""`doctor`'s database check against a real Postgres (`docker compose up -d`)."""

from fin_assist.config import Settings
from fin_assist.doctor import check_database


def test_database_check_finds_pgvector() -> None:
    result = check_database(Settings().database_url)
    assert result.ok, result.detail
    assert "pgvector" in result.detail


def test_database_check_fails_cleanly_when_postgres_is_down() -> None:
    result = check_database("postgresql://fin:fin@127.0.0.1:1/fin_assist")
    assert not result.ok
    assert "DATABASE_URL" in result.detail
    assert "docker compose up -d" in result.detail
