"""Web search through Tavily, behind a small interface the `web_search` tool uses."""

from dataclasses import dataclass
from typing import Any, Protocol, cast

import requests
import tavily  # pyright: ignore[reportMissingTypeStubs]

from fin_assist.errors import FinAssistError

# Tavily's own errors, and what `requests` raises below it (connection, HTTP status).
_TAVILY_ERRORS: tuple[type[Exception], ...] = (
    tavily.UsageLimitExceededError,
    tavily.InvalidAPIKeyError,
    tavily.BadRequestError,
    tavily.MissingAPIKeyError,
    tavily.errors.ForbiddenError,
    tavily.errors.TimeoutError,
    requests.RequestException,
)


class WebSearchError(FinAssistError):
    """The web search failed; the message says why."""


@dataclass(frozen=True)
class WebResult:
    title: str
    url: str
    content: str
    published: str | None = None


class WebSearch(Protocol):
    def search(self, query: str) -> list[WebResult]:
        """The most relevant pages for the query. Raises `WebSearchError`."""
        ...


class TavilySearch:
    """Tavily's search API. `advanced` depth returns the passages of a page that match the
    query rather than its opening lines, which is where figures usually are."""

    def __init__(self, api_key: str, max_results: int = 5, timeout: float = 30) -> None:
        self.client: Any = tavily.TavilyClient(api_key=api_key)
        self.max_results = max_results
        self.timeout = timeout

    def search(self, query: str) -> list[WebResult]:
        try:
            response = cast(
                dict[str, Any],
                self.client.search(
                    query,
                    search_depth="advanced",
                    max_results=self.max_results,
                    timeout=self.timeout,
                ),
            )
        except _TAVILY_ERRORS as error:
            raise WebSearchError(f"Tavily: {type(error).__name__}: {error}") from error
        results = cast(list[dict[str, Any]], response.get("results", []))
        return [
            WebResult(
                title=str(item.get("title") or item.get("url", "")),
                url=str(item.get("url", "")),
                content=str(item.get("content", "")),
                published=str(item["published_date"]) if item.get("published_date") else None,
            )
            for item in results
        ]
