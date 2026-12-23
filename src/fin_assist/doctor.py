"""`fin-assist doctor`: check that every external dependency is configured and reachable."""

from dataclasses import dataclass
from pathlib import Path

import psycopg
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage

from fin_assist.config import Settings, secret
from fin_assist.embedding import MODEL, EmbeddingError, load_embedder
from fin_assist.errors import ConfigError
from fin_assist.llm import PROVIDER_ERRORS, describe_provider_error, make_chat_model


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str
    blocking: bool = True  # False: not ready yet, but a later command takes care of it


def check_llm(chat_model: BaseChatModel, model: str) -> CheckResult:
    """Send one short request to the model, through the chat model the agent uses."""
    name = "LLM"
    try:
        chat_model.invoke([HumanMessage("Reply with the single word: ok")])
    except PROVIDER_ERRORS as error:
        return CheckResult(name, False, f"{model}: {describe_provider_error(error)}")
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


def check_langfuse(settings: Settings) -> CheckResult:
    """Tracing is optional: off without keys; with keys, they must be accepted."""
    name = "Langfuse"
    public_key, secret_key = settings.langfuse_public_key, secret(settings.langfuse_secret_key)
    if public_key is None or secret_key is None:
        return CheckResult(name, True, "keys not set; tracing is off")
    # Imported here: the SDK sets up OpenTelemetry, which the other checks do not need.
    from langfuse import Langfuse

    client = Langfuse(
        public_key=public_key, secret_key=secret_key, base_url=settings.langfuse_base_url
    )
    try:
        accepted = client.auth_check()
    except Exception as error:  # the SDK raises its own HTTP and network errors
        return CheckResult(name, False, f"{settings.langfuse_base_url}: {error}")
    finally:
        client.shutdown()
    if not accepted:
        return CheckResult(name, False, f"{settings.langfuse_base_url} refused the keys")
    return CheckResult(name, True, f"keys accepted by {settings.langfuse_base_url}")


def check_embedding_model(cache_dir: Path) -> CheckResult:
    """The local embedding model must be in its cache folder; this never downloads it."""
    name = "Embedding model"
    try:
        load_embedder(cache_dir, query_instruction=False, local_files_only=True)
    except EmbeddingError:
        # Not a failure: every command that embeds (index, ask, chat) downloads it first.
        detail = f"{MODEL} is not downloaded yet; `fin-assist index` downloads it (67 MB)"
        return CheckResult(name, False, f"{detail} to {cache_dir}", blocking=False)
    return CheckResult(name, True, f"{MODEL} in {cache_dir}")


def run_checks(settings: Settings) -> list[CheckResult]:
    results: list[CheckResult] = []
    try:
        results.append(check_llm(make_chat_model(settings), settings.model))
    except ConfigError as error:
        results.append(CheckResult("LLM", False, str(error)))
    results.append(check_database(settings.database_url))
    results.append(check_embedding_model(settings.embedding_cache_dir))
    results.append(check_tavily(settings))
    results.append(check_langfuse(settings))
    return results


def passed(results: list[CheckResult]) -> bool:
    """Whether nothing blocks: every check passed or will be taken care of later."""
    return all(result.ok or not result.blocking for result in results)


def format_report(results: list[CheckResult]) -> str:
    def mark(result: CheckResult) -> str:
        return " OK " if result.ok else "FAIL" if result.blocking else " -- "

    return "\n".join(f"[{mark(r)}] {r.name}: {r.detail}" for r in results)
