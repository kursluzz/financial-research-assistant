"""The agent's tools: `document_qa`, `web_search` and `calculate`.

Each tool returns a `Command` that adds its `ToolMessage` and its records to the graph state:
the sources it showed (`[S#]`) or the calculation it made (`[C#]`). The citation check reads
them from there. Expected failures (bad input, a search that cannot run) come back to the model
as an error message it can act on; anything else is a bug and is raised.

Ids come from a `Ledger` shared by the session's tools. `ToolNode` gives every call of one model
turn the same state, from before the turn, so the ids cannot be counted from the state.
"""

import hashlib
import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from typing import Annotated, Any, Literal

import psycopg
from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, InjectedToolCallId, StructuredTool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command
from pydantic import BaseModel, Field

from fin_assist.agent import calculate as calc
from fin_assist.agent.filing import FilingIndex, ToolInputError
from fin_assist.agent.prompts import load
from fin_assist.agent.state import Calculation, CalculationInput, Operation, Source
from fin_assist.agent.web import WebResult, WebSearch, WebSearchError
from fin_assist.retrieval.search import Hit, SearchError

log = logging.getLogger(__name__)


class Ledger:
    """Citation ids for one session.

    A source keeps its id for the whole session (the same chunk or page is [S3] in every turn),
    and an id is never given to anything else, so a citation in an earlier answer cannot be
    taken for a different source now.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sources: dict[str, str] = {}
        self._calculations = 0

    def source_id(self, key: str) -> str:
        with self._lock:
            if key not in self._sources:
                self._sources[key] = f"S{len(self._sources) + 1}"
            return self._sources[key]

    def calculation_id(self) -> str:
        with self._lock:
            self._calculations += 1
            return f"C{self._calculations}"


class DocumentQaInput(BaseModel):
    query: str = Field(description="What to find, in the words the filing would use.")
    items: list[str] = Field(
        default_factory=list[str],
        description='Items to search in, such as ["1A"] or ["7", "8"]; empty for the whole filing.',
    )
    kind: Literal["text", "table"] | None = Field(
        default=None, description="Only text passages, or only tables."
    )
    tool_call_id: Annotated[str, InjectedToolCallId]


class WebSearchInput(BaseModel):
    query: str = Field(description="The search query.")
    tool_call_id: Annotated[str, InjectedToolCallId]


class CalculateInput(BaseModel):
    operation: Operation
    inputs: list[str] = Field(
        min_length=2,
        max_length=10,
        description="References, in order a, b, ...: cell:<table>/r<row>/<column>, fact:<id>, "
        "calc:<id> or quote:<web source id>/<figure as the page writes it>.",
    )
    description: str = Field(
        description="What is computed, e.g. 'R&D as a percentage of total net sales, 2026'."
    )
    sources: Annotated[Any, InjectedState("sources")]
    calculations: Annotated[Any, InjectedState("calculations")]
    tool_call_id: Annotated[str, InjectedToolCallId]


def build_tools(filing: FilingIndex, web: WebSearch | None, ledger: Ledger) -> list[BaseTool]:
    """The three tools over the given filing and web search; `web` None means not configured."""

    def document_qa(
        query: str,
        tool_call_id: str,
        items: Sequence[str] = (),
        kind: Literal["text", "table"] | None = None,
    ) -> Command[Any]:
        try:
            hits = filing.search(query, items=items, kind=kind)
        except (ToolInputError, SearchError) as error:
            return _error(tool_call_id, f"document_qa: {error}")
        except psycopg.Error as error:
            return _error(tool_call_id, f"document_qa: the index cannot be read: {error}")
        if not hits:
            log.info("document_qa %r: no results", query)
            return _reply(
                tool_call_id, f'No results in the filing for "{query}"; try other words.', {}
            )
        sources = {
            (s := _filing_source(ledger.source_id(f"filing:{hit.chunk_id}"), hit)).id: s
            for hit in hits
        }
        log.info("document_qa %r: %d results, %s", query, len(sources), " ".join(sources))
        header = (
            f'{len(hits)} results from Apple\'s fiscal 2026 Form 10-K for "{query}". '
            "Cite each by its id."
        )
        body = "\n\n".join(f"[{s.id}] {s.location}\n{s.text}" for s in sources.values())
        return _reply(tool_call_id, f"{header}\n\n{body}", sources)

    def web_search(query: str, tool_call_id: str) -> Command[Any]:
        if web is None:
            return _error(tool_call_id, "web_search: not configured (TAVILY_API_KEY is not set)")
        try:
            results = web.search(query)
        except WebSearchError as error:
            return _error(tool_call_id, f"web_search: {error}")
        if not results:
            log.info("web_search %r: no results", query)
            return _reply(tool_call_id, f'No web results for "{query}".', {})
        sources = {
            (s := _web_source(ledger.source_id(_web_key(result)), result)).id: s
            for result in results
        }
        log.info(
            "web_search %r: %s",
            query,
            ", ".join(f"{i} {src.location}" for i, src in sources.items()),
        )
        header = (
            f'{len(results)} web results for "{query}". These are third-party pages, not '
            "Apple's filing, and are not verified. Cite each by its id."
        )
        body = "\n\n".join(f"[{s.id}] {s.title}\n{s.location}\n{s.text}" for s in sources.values())
        return _reply(tool_call_id, f"{header}\n\n{body}", sources)

    def calculate(
        operation: Operation,
        inputs: list[str],
        description: str,
        sources: Mapping[str, Source],
        calculations: Mapping[str, Calculation],
        tool_call_id: str,
    ) -> Command[Any]:
        retrieved = {s.table_id: s.id for s in sources.values() if s.table_id is not None}
        resolved: list[CalculationInput] = []
        problems: list[str] = []
        for reference in inputs:
            try:
                resolved.append(calc.resolve(reference, filing, retrieved, calculations, sources))
            except ToolInputError as error:
                problems.append(str(error))
        if problems:
            return _error(tool_call_id, "calculate: " + "; ".join(problems))
        try:
            result = calc.compute(operation, resolved)
        except ToolInputError as error:
            return _error(tool_call_id, f"calculate: {error}")
        calculation = Calculation(
            id=ledger.calculation_id(),
            description=description,
            operation=operation,
            formula=calc.formula(operation, len(resolved)),
            inputs=tuple(resolved),
            result=result.value,
            display=result.display,
            unit=result.unit,
        )
        log.info("calculate %s: %s = %s", calculation.id, description, calculation.display)
        return Command(
            update={
                "calculations": {calculation.id: calculation},
                "messages": [
                    ToolMessage(describe_calculation(calculation), tool_call_id=tool_call_id)
                ],
            }
        )

    return [
        _tool(document_qa, "document_qa", DocumentQaInput),
        _tool(web_search, "web_search", WebSearchInput),
        _tool(calculate, "calculate", CalculateInput),
    ]


def describe_calculation(calculation: Calculation) -> str:
    """The calculation as the model and the reader see it."""
    letters = "abcdefghij"
    lines = [
        f"[{calculation.id}] {calculation.description} = {calculation.display}",
        f"Formula: {calculation.formula} ({calculation.operation})",
    ]
    for letter, item in zip(letters, calculation.inputs, strict=False):
        page = f", p. {item.page}" if item.page is not None else ""
        lines.append(
            f"  {letter} = {item.label}: {item.shown} = {item.value:,f} {item.unit or ''}".rstrip()
            + f" ({item.reference}, [{item.source_id}]{page})"
        )
    exact = calculation.result.quantize(Decimal("0.000001")).normalize()
    lines.append(f"Exact result: {exact:f}. Cite it as [{calculation.id}].")
    return "\n".join(lines)


def render_table(table: Mapping[str, Any]) -> str:
    """A stored table with the row and column keys and fact ids that calculate takes."""
    lines = [f"Table {table['id']}: {table.get('title') or '(untitled)'}"]
    if table.get("units_note"):
        lines.append(table["units_note"])
    columns: list[dict[str, Any]] = table["columns"]
    lines.append(
        "Columns: " + " | ".join(f"{c['key']} = {' / '.join(c['header_path'])}" for c in columns)
    )
    rows: list[dict[str, Any]] = table["rows"]
    for index, row in enumerate(rows):
        cells: list[dict[str, Any]] = row["cells"] or []
        values = [
            f"{cell['col']}: {cell['raw']}"
            + (
                f" ({', '.join('fact:' + f for f in cell['xbrl_fact_ids'])})"
                if cell["xbrl_fact_ids"]
                else ""
            )
            for cell in cells
        ]
        lines.append(" | ".join([f"r{index} {row['label']}", *values]))
    example = f"cell:{table['id']}/r1/{columns[0]['key']}" if columns else ""
    lines.append(
        f"Cells: cell:{table['id']}/r<row>/<column>" + (f", e.g. {example}" if example else "")
    )
    return "\n".join(lines)


def _filing_source(source_id: str, hit: Hit) -> Source:
    pages = ""
    if hit.pages.start is not None:
        end = hit.pages.end if hit.pages.end not in (None, hit.pages.start) else None
        pages = f", p. {hit.pages.start}" + (f"-{end}" if end is not None else "")
    location = " > ".join(hit.section_path) + pages
    if hit.risk_index is not None:
        location += f" (risk factor {hit.risk_index})"
    if hit.via:
        location += "; reached through " + ", ".join(f'"{v.reference}"' for v in hit.via)
    text = render_table(hit.table) if hit.table is not None else hit.text
    title = hit.table.get("title") if hit.table is not None else None
    return Source(
        id=source_id,
        kind="filing",
        title=str(title or (hit.section_path[-1] if hit.section_path else "Form 10-K")),
        location=location,
        text=text,
        chunk_id=hit.chunk_id,
        table_id=hit.table_id,
    )


def _web_key(result: WebResult) -> str:
    """A web source is a page and the excerpt shown from it.

    Search engines return a different excerpt of one page for different queries. Keyed by URL
    alone, a second excerpt would replace the first under the same id, and a figure quoted from
    the first would no longer be in the source it cites.
    """
    digest = hashlib.sha256(result.content.encode()).hexdigest()[:16]
    return f"web:{result.url}#{digest}"


def _web_source(source_id: str, result: WebResult) -> Source:
    published = f" (published {result.published})" if result.published else ""
    return Source(
        id=source_id,
        kind="web",
        title=result.title,
        location=result.url + published,
        text=result.content,
        url=result.url,
    )


def _reply(tool_call_id: str, content: str, sources: Mapping[str, Source]) -> Command[Any]:
    return Command(
        update={
            "sources": dict(sources),
            "messages": [ToolMessage(content, tool_call_id=tool_call_id)],
        }
    )


def _error(tool_call_id: str, message: str) -> Command[Any]:
    log.warning("tool error, sent back to the model: %s", message)
    return Command(
        update={"messages": [ToolMessage(message, tool_call_id=tool_call_id, status="error")]}
    )


def _tool(function: Callable[..., Command[Any]], name: str, schema: type[BaseModel]) -> BaseTool:
    return StructuredTool.from_function(
        func=function, name=name, description=load(f"tool_{name}"), args_schema=schema
    )
