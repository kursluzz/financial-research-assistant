from pathlib import Path

import pytest

from fin_assist.config import Settings
from fin_assist.doctor import (
    CheckResult,
    check_embedding_model,
    check_langfuse,
    check_llm,
    check_tavily,
    format_report,
)

from ..chat_fakes import ScriptedChatModel, client_error, says


def make(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


def test_llm_check_passes_when_the_model_answers() -> None:
    model = ScriptedChatModel(script=[says("ok")])
    result = check_llm(model, "global.anthropic.claude-sonnet-4-6")
    assert result.ok
    assert "global.anthropic.claude-sonnet-4-6" in result.detail
    assert len(model.calls) == 1


def test_llm_check_reports_access_denied_with_the_reason() -> None:
    model = ScriptedChatModel(
        script=[client_error("AccessDeniedException", 403, "not available for this account")]
    )
    result = check_llm(model, "global.anthropic.claude-sonnet-4-6")
    assert not result.ok
    assert "AccessDeniedException (HTTP 403)" in result.detail
    assert "not available for this account" in result.detail


def test_tavily_check_needs_a_key(clean_env: pytest.MonkeyPatch) -> None:
    assert not check_tavily(make()).ok
    assert check_tavily(make(tavily_api_key="tvly-x")).ok


def test_langfuse_is_optional(clean_env: pytest.MonkeyPatch) -> None:
    result = check_langfuse(make())
    assert result.ok and "tracing is off" in result.detail


def test_langfuse_keys_that_cannot_be_checked_fail(clean_env: pytest.MonkeyPatch) -> None:
    settings = make(
        langfuse_public_key="pk-lf-x",
        langfuse_secret_key="sk-lf-x",
        langfuse_base_url="http://127.0.0.1:9",  # nothing listens on port 9
    )
    result = check_langfuse(settings)
    assert not result.ok and "127.0.0.1:9" in result.detail


def test_report_marks_each_check_and_never_shows_secrets() -> None:
    results = [
        check_tavily(make(tavily_api_key="tvly-x")),
        CheckResult("Database", False, "cannot connect"),
    ]
    report = format_report(results)
    assert "[ OK ] Tavily" in report
    assert "[FAIL] Database" in report
    assert "tvly-x" not in report


def test_embedding_check_reports_a_missing_model_without_downloading(tmp_path: Path) -> None:
    result = check_embedding_model(tmp_path)
    assert not result.ok
    assert "fin-assist index` downloads it" in result.detail
    assert list(tmp_path.iterdir()) == []  # nothing was downloaded
