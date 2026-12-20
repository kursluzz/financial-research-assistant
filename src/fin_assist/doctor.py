"""`fin-assist doctor`: check that every external dependency is configured and reachable."""

from dataclasses import dataclass
from pathlib import Path

import anthropic
import psycopg

from fin_assist.config import Settings
from fin_assist.embedding import MODEL, EmbeddingError, load_embedder
from fin_assist.errors import ConfigError
from fin_assist.llm import LLMClient, make_client


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def check_llm(client: LLMClient, model: str) -> CheckResult:
    """Send the smallest possible request to the model."""
    name = "LLM"
    try:
        client.messages.create(
            model=model,
            max_tokens=64,
            messages=[{"role": "user", "content": "Reply with the single word: ok"}],
        )
    except anthropic.APIStatusError as error:
        return CheckResult(name, False, f"{model}: HTTP {error.status_code}: {error.message}")
    except anthropic.APIConnectionError as error:
        return CheckResult(name, False, f"{model}: cannot connect: {error}")
    return CheckResult(name, True, f"{model} answered")


def check_database(url: str) -> CheckResult:
    """Connect to Postgres and confirm the pgvector extension can be installed."""
    name = "Database"
    try:
        with psycopg.connect(url, connect_timeout=3) as connection:
            row = connection.execute(
                "SELECT default_version FROM pg_available_extensions WHERE name = 'vector'"
            ).fetchone()
    except psycopg.OperationalError as error:
        first_line = str(error).strip().splitlines()[0] if str(error).strip() else "no answer"
        return CheckResult(
            name,
            False,
            f"{first_line} (check DATABASE_URL; for the bundled database run docker compose up -d)",
        )
    if row is None:
        return CheckResult(name, False, "Postgres is up but has no pgvector extension")
    return CheckResult(name, True, f"Postgres is up, pgvector {row[0]} available")


def check_tavily(settings: Settings) -> CheckResult:
    """Tavily is needed only for questions the 10-K cannot answer; check the key is set."""
    if settings.tavily_api_key is None:
        return CheckResult("Tavily", False, "TAVILY_API_KEY is not set; web search is off")
    return CheckResult("Tavily", True, "API key is set")


def check_embedding_model(cache_dir: Path) -> CheckResult:
    """The local embedding model must be in its cache folder; this never downloads it."""
    name = "Embedding model"
    try:
        load_embedder(cache_dir, query_instruction=False, local_files_only=True)
    except EmbeddingError:
        return CheckResult(
            name, False, f"{MODEL} is not in {cache_dir}; `fin-assist index` downloads it (67 MB)"
        )
    return CheckResult(name, True, f"{MODEL} in {cache_dir}")


def run_checks(settings: Settings) -> list[CheckResult]:
    results: list[CheckResult] = []
    try:
        results.append(check_llm(make_client(settings), settings.model))
    except ConfigError as error:
        results.append(CheckResult("LLM", False, str(error)))
    results.append(check_database(settings.database_url))
    results.append(check_embedding_model(settings.embedding_cache_dir))
    results.append(check_tavily(settings))
    return results


def format_report(results: list[CheckResult]) -> str:
    return "\n".join(
        f"[{' OK ' if result.ok else 'FAIL'}] {result.name}: {result.detail}" for result in results
    )
