"""The Tavily adapter: results mapped to WebResult, failures to WebSearchError."""

from typing import Any

import pytest
import requests
import tavily  # pyright: ignore[reportMissingTypeStubs]

from fin_assist.agent.web import TavilySearch, WebResult, WebSearchError


class FakeClient:
    def __init__(self, response: dict[str, Any] | None = None, error: Exception | None = None):
        self.response = response or {}
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def search(self, query: str, **options: Any) -> dict[str, Any]:
        self.calls.append({"query": query, **options})
        if self.error is not None:
            raise self.error
        return self.response


def adapter(client: FakeClient) -> TavilySearch:
    search = TavilySearch("tvly-test", max_results=3)
    search.client = client
    return search


def test_results_become_web_results() -> None:
    client = FakeClient(
        {
            "results": [
                {"title": "MSFT 10-K", "url": "https://a.example", "content": "68.8%"},
                {"url": "https://b.example", "content": "x", "published_date": "2026-07-30"},
            ]
        }
    )
    results = adapter(client).search("microsoft gross margin")
    assert results == [
        WebResult("MSFT 10-K", "https://a.example", "68.8%"),
        WebResult("https://b.example", "https://b.example", "x", "2026-07-30"),
    ]
    assert client.calls[0]["max_results"] == 3
    assert client.calls[0]["search_depth"] == "advanced"


@pytest.mark.parametrize(
    "error",
    [
        tavily.UsageLimitExceededError("limit"),
        tavily.InvalidAPIKeyError("bad key"),
        requests.ConnectionError("offline"),
    ],
)
def test_failures_become_web_search_errors(error: Exception) -> None:
    with pytest.raises(WebSearchError, match=type(error).__name__):
        adapter(FakeClient(error=error)).search("anything")
