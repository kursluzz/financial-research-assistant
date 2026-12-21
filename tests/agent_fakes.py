"""Fakes for the agent tests: a filing index with Apple's figures, and a web search.

The scripted chat model is in `chat_fakes`.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Literal

from fin_assist.agent.filing import ToolInputError
from fin_assist.agent.web import WebResult, WebSearchError
from fin_assist.ingest.models import PageSpan, XbrlFact
from fin_assist.retrieval.search import Hit

# --- The filing --------------------------------------------------------------------------------


def _cell(
    col: str, raw: str, value: str, multiplier: str, unit: str, *facts: str
) -> dict[str, Any]:
    normalized = str(Decimal(value) * Decimal(multiplier))
    return {
        "col": col,
        "raw": raw,
        "value": value,
        "display_multiplier": multiplier,
        "normalized_value": normalized,
        "unit": unit,
        "xbrl_fact_ids": list(facts),
    }


def _usd(col: str, raw: str, *facts: str) -> dict[str, Any]:
    return _cell(col, raw, raw.strip("$ ").replace(",", ""), "1000000", "USD", *facts)


# Apple's statement of operations for 2026 and 2025, as stored (dollars in millions).
INCOME_STATEMENT: dict[str, Any] = {
    "id": "t00519",
    "title": "CONSOLIDATED STATEMENTS OF OPERATIONS",
    "units_note": "(In millions, except number of shares, which are reflected in thousands, and "
    "per-share amounts)",
    "section_id": "part_ii_item_8",
    "pages": {"start": 32, "end": 32},
    "columns": [
        {"key": "c3", "header_path": ["Years Ended", "September 26, 2026"]},
        {"key": "c9", "header_path": ["Years Ended", "September 27, 2025"]},
    ],
    "rows": [
        {"label": "Net sales:", "cells": None},
        {
            "label": "Total net sales",
            "cells": [_usd("c3", "$ 478,834", "f-76"), _usd("c9", "$ 416,161", "f-77")],
        },
        {
            "label": "Total cost of sales",
            "cells": [_usd("c3", "245,232", "f-85"), _usd("c9", "220,960", "f-86")],
        },
        {
            "label": "Gross margin",
            "cells": [_usd("c3", "233,602", "f-88"), _usd("c9", "195,201", "f-89")],
        },
        {
            "label": "Research and development",
            "cells": [_usd("c3", "$ 45,765", "f-91"), _usd("c9", "$ 34,550", "f-92")],
        },
        {"label": "Basic", "cells": [_cell("c3", "$ 7.95", "7.95", "1", "USD/shares")]},
    ],
}

FACTS = {
    "f-91": XbrlFact(
        id="f-91",
        concept="us-gaap:ResearchAndDevelopmentExpense",
        value=Decimal("45765000000"),
        text_value="45765000000",
        unit="USD",
        decimals="-6",
        ixbrl_scale=6,
        sign=None,
        period_start="2025-09-28",
        period_end="2026-09-26",
        instant=None,
    ),
    "f-76": XbrlFact(
        id="f-76",
        concept="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
        value=Decimal("478834000000"),
        text_value="478834000000",
        unit="USD",
        decimals="-6",
        ixbrl_scale=6,
        sign=None,
        period_start="2025-09-28",
        period_end="2026-09-26",
        instant=None,
    ),
    "f-200": XbrlFact(
        id="f-200",
        concept="dei:EntityRegistrantName",
        value=None,
        text_value="Apple Inc.",
        unit=None,
        decimals=None,
        ixbrl_scale=None,
        sign=None,
        period_start=None,
        period_end=None,
        instant=None,
    ),
}

ITEM_1A = ("Part I", "Item 1A. Risk Factors")
ITEM_7 = ("Part II", "Item 7. Management’s Discussion and Analysis")


def hit(
    chunk_id: str,
    text: str,
    path: tuple[str, ...],
    page: int,
    *,
    kind: Literal["text", "table"] = "text",
    risk_index: int | None = None,
    table: dict[str, Any] | None = None,
) -> Hit:
    return Hit(
        chunk_id=chunk_id,
        kind=kind,
        text=text,
        section_id=None,
        section_path=path,
        pages=PageSpan(page, page),
        risk_index=risk_index,
        table_id=table["id"] if table is not None else None,
        table=table,
        xrefs=(),
        fts_rank=1,
        vector_rank=1,
        score=0.03,
    )


INCOME_STATEMENT_HIT = hit(
    "c0201",
    "| CONSOLIDATED STATEMENTS OF OPERATIONS | ... |",
    ("Part II", "Item 8. Financial Statements and Supplementary Data"),
    32,
    kind="table",
    table=INCOME_STATEMENT,
)
RISK_HITS = [
    hit(
        "c0048",
        "Macroeconomic and Industry Risks. The Company has international operations with sales "
        "outside the U.S. representing a majority of the Company's total net sales.",
        (*ITEM_1A, "Macroeconomic and Industry Risks"),
        5,
        risk_index=1,
    ),
    hit(
        "c0055",
        "Business Risks. Due to the highly volatile and competitive nature of the markets and "
        "industries in which the Company competes, the Company must continually introduce new "
        "products, services and technologies.",
        (*ITEM_1A, "Business Risks"),
        8,
        risk_index=5,
    ),
    hit(
        "c0089",
        "Financial Risks. The Company's gross margins vary significantly across its products, "
        "services, geographic segments and distribution channels and can change over time.",
        (*ITEM_1A, "Financial Risks"),
        17,
        risk_index=26,
    ),
]
GROSS_MARGIN_HITS = [
    hit(
        "c0136",
        "Products and Services gross margin percentage: Products 39.3 %, 36.8 %; Services "
        "76.2 %, 75.4 %; Total gross margin percentage 48.8 %, 46.9 %.",
        (*ITEM_7, "Gross Margin"),
        27,
    ),
    hit(
        "c0137",
        "Products gross margin and gross margin percentage increased during 2026 compared to "
        "2025 primarily due to product mix and tariff refunds, partially offset by higher "
        "costs, including memory.",
        (*ITEM_7, "Products Gross Margin"),
        27,
    ),
]


class FakeFiling:
    """A filing index with fixed results per query; unknown queries find nothing."""

    def __init__(self, results: dict[str, list[Hit]] | None = None) -> None:
        self.results = results or {}
        self.queries: list[tuple[str, tuple[str, ...], str | None]] = []
        self.tables = {INCOME_STATEMENT["id"]: INCOME_STATEMENT}

    def search(
        self, query: str, *, items: Sequence[str] = (), kind: Literal["text", "table"] | None = None
    ) -> list[Hit]:
        self.queries.append((query, tuple(items), kind))
        if "99" in items:
            raise ToolInputError("the filing has no Item 99; Items: 1, 1A, 7, 8")
        return self.results.get(query, [])

    def table(self, table_id: str) -> dict[str, Any] | None:
        return self.tables.get(table_id)

    def fact(self, fact_id: str) -> XbrlFact | None:
        return FACTS.get(fact_id)


class FakeWeb:
    """A web search with fixed results per query, or an error for every query."""

    def __init__(
        self, results: dict[str, list[WebResult]] | None = None, error: str | None = None
    ) -> None:
        self.results = results or {}
        self.error = error
        self.queries: list[str] = []

    def search(self, query: str) -> list[WebResult]:
        self.queries.append(query)
        if self.error is not None:
            raise WebSearchError(self.error)
        return self.results.get(query, [])


# Test data in the shape of a search result; not taken from a real page.
MICROSOFT_MARGIN = WebResult(
    title="Microsoft fiscal 2026 results (test page)",
    url="https://example.com/microsoft-fy2026",
    content="Microsoft's gross margin percentage was 68.8% in fiscal year 2026, which ended "
    "June 30, 2026.",
    published="2026-07-29",
)
