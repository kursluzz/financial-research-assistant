from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import httpx2
import pytest

from fin_assist.config import Settings
from fin_assist.doctor import (
    CheckResult,
    check_embedding_model,
    check_llm,
    check_tavily,
    format_report,
)
from fin_assist.llm import LLMClient


def make(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


class FakeMessages:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def create(self, **request: Any) -> Any:
        self.calls.append(request)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")])


def fake_client(messages: FakeMessages) -> LLMClient:
    return cast(LLMClient, SimpleNamespace(messages=messages))


def status_error(status: int, message: str) -> anthropic.APIStatusError:
    request = httpx2.Request("POST", "https://bedrock.example/anthropic/v1/messages")
    response = httpx2.Response(status, request=request)
    return anthropic.APIStatusError(message, response=response, body=None)


def test_llm_check_passes_when_the_model_answers() -> None:
    messages = FakeMessages()
    result = check_llm(fake_client(messages), "global.anthropic.claude-sonnet-4-6")
    assert result.ok
    assert "global.anthropic.claude-sonnet-4-6" in result.detail
    assert messages.calls[0]["model"] == "global.anthropic.claude-sonnet-4-6"


def test_llm_check_reports_access_denied_with_the_reason() -> None:
    messages = FakeMessages(status_error(403, "not available for this account"))
    result = check_llm(fake_client(messages), "global.anthropic.claude-sonnet-4-6")
    assert not result.ok
    assert "403" in result.detail
    assert "not available for this account" in result.detail


def test_llm_check_reports_a_connection_failure() -> None:
    request = httpx2.Request("POST", "https://bedrock.example")
    messages = FakeMessages(anthropic.APIConnectionError(request=request))
    result = check_llm(fake_client(messages), "global.anthropic.claude-sonnet-4-6")
    assert not result.ok
    assert "connect" in result.detail.lower()


def test_tavily_check_needs_a_key(clean_env: pytest.MonkeyPatch) -> None:
    assert not check_tavily(make()).ok
    assert check_tavily(make(tavily_api_key="tvly-x")).ok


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
