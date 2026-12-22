"""The tools as the graph runs them: a ToolMessage for the model, records for the state."""

from dataclasses import replace
from typing import Any, cast

from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool
from langgraph.types import Command
from pydantic import BaseModel

from fin_assist.agent.state import Calculation, Source
from fin_assist.agent.tools import Ledger, build_tools, render_table

from ...agent_fakes import (
    INCOME_STATEMENT,
    INCOME_STATEMENT_HIT,
    MICROSOFT_MARGIN,
    RISK_HITS,
    FakeFiling,
    FakeWeb,
)

FILING = FakeFiling({"risks": RISK_HITS, "income statement": [INCOME_STATEMENT_HIT]})


def tools(web: FakeWeb | None = None, ledger: Ledger | None = None) -> dict[str, BaseTool]:
    return {t.name: t for t in build_tools(FILING, web, ledger or Ledger())}


def run(tool: BaseTool, **args: Any) -> tuple[ToolMessage, dict[str, Any]]:
    """Call the tool as ToolNode does; its message and the rest of its state update."""
    result = tool.invoke({"type": "tool_call", "name": tool.name, "args": args, "id": "call-1"})
    assert isinstance(result, Command)
    update = dict(cast(dict[str, Any], result.update))
    [message] = update.pop("messages")
    assert isinstance(message, ToolMessage) and message.tool_call_id == "call-1"
    return message, update


def test_the_model_sees_only_the_arguments_it_should_fill() -> None:
    schemas: dict[str, dict[str, Any]] = {}
    for name, tool in tools().items():
        schema = tool.tool_call_schema
        assert isinstance(schema, type) and issubclass(schema, BaseModel)
        schemas[name] = schema.model_json_schema()
    assert set(schemas["document_qa"]["properties"]) == {"query", "items", "kind"}
    assert set(schemas["web_search"]["properties"]) == {"query"}
    assert set(schemas["calculate"]["properties"]) == {"operation", "inputs", "description"}
    assert all(tool.description for tool in tools().values())


def test_document_qa_returns_cited_passages_and_records_their_sources() -> None:
    message, update = run(tools()["document_qa"], query="risks", items=["1A"], kind="text")
    sources: dict[str, Source] = update["sources"]
    assert list(sources) == ["S1", "S2", "S3"]
    assert message.status == "success"
    assert "[S1] Part I > Item 1A. Risk Factors > Macroeconomic and Industry Risks, p. 5" in (
        message.text
    )
    assert "(risk factor 1)" in message.text
    first = sources["S1"]
    assert (first.kind, first.chunk_id, first.table_id) == ("filing", "c0048", None)
    assert first.text in message.text  # the source records exactly what the model saw
    assert FILING.queries[-1] == ("risks", ("1A",), "text")


def test_a_table_comes_with_the_references_calculate_takes() -> None:
    message, update = run(tools()["document_qa"], query="income statement")
    [table_source] = update["sources"].values()
    assert table_source.table_id == "t00519"
    assert "r4 Research and development | c3: $ 45,765 (fact:f-91) | c9: $ 34,550" in message.text
    assert "Columns: c3 = Years Ended / September 26, 2026" in message.text
    assert "cell:t00519/r<row>/<column>" in message.text


def test_a_source_keeps_its_id_and_ids_are_never_reused() -> None:
    ledger = Ledger()
    first = tools(ledger=ledger)
    _, update = run(first["document_qa"], query="risks")
    _, again = run(first["document_qa"], query="risks")
    assert list(update["sources"]) == list(again["sources"]) == ["S1", "S2", "S3"]
    _, table = run(first["document_qa"], query="income statement")
    assert list(table["sources"]) == ["S4"]


def test_document_qa_errors_and_empty_results_go_back_to_the_model() -> None:
    message, update = run(tools()["document_qa"], query="risks", items=["99"])
    assert message.status == "error" and "no Item 99" in message.text
    assert "sources" not in update
    message, update = run(tools()["document_qa"], query="nothing matches this")
    assert message.status == "success" and "No results" in message.text
    assert update["sources"] == {}


def test_web_search_records_web_sources() -> None:
    web = FakeWeb({"microsoft gross margin": [MICROSOFT_MARGIN]})
    message, update = run(tools(web)["web_search"], query="microsoft gross margin")
    [source] = update["sources"].values()
    assert (source.id, source.kind, source.url) == ("S1", "web", MICROSOFT_MARGIN.url)
    assert "not verified" in message.text
    assert "68.8%" in message.text


def test_another_excerpt_of_the_same_page_is_another_source() -> None:
    other = replace(MICROSOFT_MARGIN, content="Microsoft's revenue was $245.1 billion.")
    ledger = Ledger()
    web = FakeWeb({"margin": [MICROSOFT_MARGIN], "revenue": [other]})
    _, first = run(tools(web, ledger)["web_search"], query="margin")
    _, second = run(tools(web, ledger)["web_search"], query="revenue")
    _, again = run(tools(web, ledger)["web_search"], query="margin")
    assert list(first["sources"]) == ["S1"] and list(again["sources"]) == ["S1"]
    assert list(second["sources"]) == ["S2"]  # S1 keeps the text a quote was checked against
    assert "68.8%" in first["sources"]["S1"].text


def test_calculate_takes_a_figure_quoted_from_a_web_source_only_as_the_page_states_it() -> None:
    web = FakeWeb({"microsoft gross margin": [MICROSOFT_MARGIN]})
    ledger = Ledger()
    _, filing = run(tools(web, ledger)["document_qa"], query="income statement")
    _, found = run(tools(web, ledger)["web_search"], query="microsoft gross margin")
    sources = {**filing["sources"], **found["sources"]}
    web_id = next(i for i, s in sources.items() if s.kind == "web")
    message, update = run(
        tools(web, ledger)["calculate"],
        operation="difference",
        inputs=[f"quote:{web_id}/68.8%", "cell:t00519/r1/c3"],
        description="mixed units",
        sources=sources,
        calculations={},
    )
    assert message.status == "error" and "inputs must be in one unit" in message.text
    message, update = run(
        tools(web, ledger)["calculate"],
        operation="difference",
        inputs=[f"quote:{web_id}/70.0%", f"quote:{web_id}/68.8%"],
        description="a figure the page does not state",
        sources=sources,
        calculations={},
    )
    assert message.status == "error" and f"{web_id} does not state 70.0%" in message.text
    assert "calculations" not in update


def test_web_search_reports_a_missing_key_and_a_failed_search() -> None:
    message, _ = run(tools(None)["web_search"], query="anything")
    assert message.status == "error" and "TAVILY_API_KEY" in message.text
    message, _ = run(
        tools(FakeWeb(error="Tavily: UsageLimitExceededError"))["web_search"], query="x"
    )
    assert message.status == "error" and "UsageLimitExceededError" in message.text


def test_calculate_records_a_calculation_with_its_inputs() -> None:
    _, shown = run(tools()["document_qa"], query="income statement")
    message, update = run(
        tools()["calculate"],
        operation="percentage",
        inputs=["fact:f-91", "cell:t00519/r1/c3"],
        description="R&D as a percentage of total net sales, 2026",
        sources=shown["sources"],
        calculations={},
    )
    [calculation] = update["calculations"].values()
    assert isinstance(calculation, Calculation)
    assert (calculation.id, calculation.display, calculation.formula) == (
        "C1",
        "9.56%",
        "a / b * 100",
    )
    assert [i.reference for i in calculation.inputs] == ["fact:f-91", "cell:t00519/r1/c3"]
    assert {i.source_id for i in calculation.inputs} == {"S1"}
    assert message.text.startswith("[C1] R&D as a percentage of total net sales, 2026 = 9.56%")
    assert "Cite it as [C1]" in message.text


def test_calculate_refuses_numbers_and_tables_not_retrieved() -> None:
    message, update = run(
        tools()["calculate"],
        operation="percentage",
        inputs=["45765", "cell:t00519/r1/c3"],
        description="R&D share",
        sources={},
        calculations={},
    )
    assert message.status == "error"
    assert "'45765' is not a reference" in message.text
    assert "was not retrieved in this turn" in message.text
    assert "calculations" not in update


def test_render_table_marks_heading_rows_and_cells() -> None:
    text = render_table(INCOME_STATEMENT)
    assert "r0 Net sales:" in text.splitlines()
    assert "(In millions" in text
