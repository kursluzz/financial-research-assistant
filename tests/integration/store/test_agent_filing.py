"""The agent's tools on Apple's 10-K indexed in Postgres: the M2 search, real tables and facts.

The embedder is the stand-in, so ranking is by full text; what is checked here is the wiring:
Item filters, stored tables with their cell references, XBRL facts, and `calculate` on them.
"""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from fin_assist.agent.filing import PostgresFiling, ToolInputError
from fin_assist.agent.tools import Ledger, build_tools
from fin_assist.indexing import index_filing
from fin_assist.retrieval.search import SearchSettings
from fin_assist.store.repository import apply_schema

from .fakes import FakeEmbedder

FILING = Path(__file__).parents[2] / "fixtures" / "aapl-20260926.htm"


@pytest.fixture(scope="module")
def filing(database_url: str) -> Iterator[PostgresFiling]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        apply_schema(connection)
        connection.execute("TRUNCATE filings CASCADE")
        embedder = FakeEmbedder()
        index_filing(FILING, connection, embedder)
        yield PostgresFiling(connection, embedder, SearchSettings())


def run(tool: Any, **args: Any) -> tuple[ToolMessage, dict[str, Any]]:
    result = tool.invoke({"type": "tool_call", "name": tool.name, "args": args, "id": "call-1"})
    assert isinstance(result, Command)
    update = dict(cast(dict[str, Any], result.update))
    [message] = update.pop("messages")
    return message, update


def test_an_item_filter_keeps_the_search_inside_that_item(filing: PostgresFiling) -> None:
    hits = filing.search("risks competition supply chain", items=["1A"])
    assert hits
    assert {hit.section_id for hit in hits if not hit.via} == {"part_i_item_1a"}
    assert any(hit.risk_index is not None for hit in hits)


def test_an_unknown_item_is_refused_with_the_valid_ones(filing: PostgresFiling) -> None:
    with pytest.raises(ToolInputError, match=r"no Item 99; Items: 1, 1A, 1B"):
        filing.search("anything", items=["99"])


def test_the_r_and_d_fact_and_its_table_are_read_from_the_index(filing: PostgresFiling) -> None:
    fact = filing.fact("f-91")
    assert fact is not None and fact.value == Decimal("45765000000")
    table = filing.table("t00519")
    assert table is not None and table["title"] == "CONSOLIDATED STATEMENTS OF OPERATIONS"
    assert filing.table("t99999") is None and filing.fact("f-99999") is None


def test_document_qa_then_calculate_on_the_indexed_filing(filing: PostgresFiling) -> None:
    tools = {t.name: t for t in build_tools(filing, None, Ledger())}
    message, update = run(
        tools["document_qa"],
        query="CONSOLIDATED STATEMENTS OF OPERATIONS research and development total net sales",
        items=["8"],
        kind="table",
    )
    tables = {s.table_id: s for s in update["sources"].values()}
    assert "t00519" in tables
    assert "r10 Research and development | c3: 45,765 (fact:f-91)" in message.text
    assert "r3 Total net sales | c3: 478,834 (fact:f-76)" in message.text

    message, update = run(
        tools["calculate"],
        operation="percentage",
        inputs=["fact:f-91", "cell:t00519/r3/c3"],
        description="R&D as a percentage of total net sales, fiscal 2026",
        sources=update["sources"],
        calculations={},
    )
    [calculation] = update["calculations"].values()
    assert calculation.result == Decimal(45765) / Decimal(478834) * 100
    assert calculation.display == "9.56%"
    assert {i.source_id for i in calculation.inputs} == {tables["t00519"].id}
    assert {i.page for i in calculation.inputs} == {32}
