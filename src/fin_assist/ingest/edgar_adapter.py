"""The only module that imports EdgarTools.

EdgarTools interprets the SEC HTML: Parts and Items, tables and inline XBRL. This adapter turns
its output into our `Raw*` types, so the rest of the application never sees an EdgarTools object
and the library can be replaced behind this one module. It parses a local string only and never
uses EdgarTools' SEC download features.
"""

import re
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

from edgar.documents import HTMLParser, ParserConfig

from fin_assist.ingest.models import (
    RawBlock,
    RawCell,
    RawFiling,
    RawKind,
    RawSection,
    RawTable,
    XbrlFact,
)
from fin_assist.ingest.pages import MARKER_RE

_BLOCK_TYPES = {"PARAGRAPH", "HEADING", "LIST_ITEM"}
_STYLE_SHARE = 0.6  # share of characters that makes a block bold or italic
_BOLD_WEIGHTS = {"bold", "bolder", "600", "700", "800", "900"}


class FilingParser(Protocol):
    def parse(self, html: str) -> RawFiling: ...


class EdgarToolsParser:
    """`FilingParser` on top of `edgar.documents` (EdgarTools)."""

    def __init__(self, form: str = "10-K") -> None:
        self._form = form

    def parse(self, html: str) -> RawFiling:
        # EdgarTools is only partly typed; its objects are handled as Any inside this module.
        document: Any = HTMLParser(ParserConfig(form=self._form)).parse(html)
        blocks = tuple(_blocks(document.root))
        sections = tuple(
            RawSection(
                key=key,
                part=str(section.part or ""),
                item=str(section.item or ""),
                text=section.text(),
            )
            for key, section in document.sections.items()
        )
        facts = tuple(_fact(fact) for fact in document.xbrl_facts)
        return RawFiling(blocks=blocks, sections=sections, facts=facts)


def _leaves(node: Any) -> Iterator[Any]:
    """Block-level nodes in document order.

    A paragraph, heading or list item without nested blocks is one block, even when the parser
    splits its text into runs (it does so around "®" and other styled spans). Text outside any
    paragraph is a block of its own. Tables are blocks and are not descended into.
    """
    kind = node.type.name
    if kind == "TABLE":
        yield node
        return
    children = list(node.children)
    if kind in _BLOCK_TYPES and not any(_has_block(child) for child in children):
        yield node
        return
    if kind == "TEXT" and not children:
        yield node
        return
    for child in children:
        yield from _leaves(child)


def _has_block(node: Any) -> bool:
    return (
        node.type.name in _BLOCK_TYPES
        or node.type.name == "TABLE"
        or any(_has_block(child) for child in node.children)
    )


def _runs(node: Any) -> list[Any]:
    runs = [n for n in node.walk() if n.type.name == "TEXT"]
    return runs or [node]


def _style(node: Any) -> tuple[bool, bool]:
    """Bold and italic if most of the block's characters are (a bold lead-in word is not enough)."""
    bold = italic = total = 0
    for run in _runs(node):
        size = len((run.text() or "").strip())
        style = run.style
        weight = str(getattr(style, "font_weight", "") or "").lower()
        total += size
        bold += size if weight in _BOLD_WEIGHTS else 0
        italic += size if str(getattr(style, "font_style", "") or "").lower() == "italic" else 0
    if total == 0:
        return False, False
    return bold / total >= _STYLE_SHARE, italic / total >= _STYLE_SHARE


def _blocks(root: Any) -> Iterator[RawBlock]:
    for index, node in enumerate(_leaves(root)):
        kind_name = node.type.name
        text = node.text() or ""
        if kind_name == "TABLE":
            yield RawBlock(index, "table", text, table=_table(node))
            continue
        marker = MARKER_RE.fullmatch(text.strip())
        if marker is not None:
            yield RawBlock(index, "marker", text.strip(), marker=int(marker.group(1)))
            continue
        bold, italic = _style(node)
        kind: RawKind = "heading" if kind_name == "HEADING" else "text"
        yield RawBlock(index, kind, text, bold=bold, italic=italic)


def _cells(row: Any) -> tuple[RawCell, ...]:
    return tuple(
        RawCell(
            text=cell.text() or "",
            colspan=int(cell.colspan or 1),
            fact_ids=tuple(cell.xbrl_fact_ids or ()),
        )
        for cell in row.cells
    )


def _table(node: Any) -> RawTable:
    headers = tuple(
        tuple(RawCell(cell.text() or "", int(cell.colspan or 1)) for cell in row)
        for row in node.headers
    )
    return RawTable(header_rows=headers, rows=tuple(_cells(row) for row in node.rows))


def _decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))  # the fact value is a string; never built through float
    except InvalidOperation:
        return None


def _scale(value: object) -> int | None:
    text = str(value) if value is not None else ""
    return int(text) if re.fullmatch(r"-?\d+", text) else None


def _fact(fact: Any) -> XbrlFact:
    context: dict[str, Any] = dict(fact.context or {})
    dimensions: dict[Any, Any] = dict(context.get("dimensions") or {})
    return XbrlFact(
        id=str(fact.fact_id),
        concept=str(fact.concept),
        value=_decimal(fact.value) if fact.is_numeric else None,
        text_value=str(fact.value) if fact.value is not None else "",
        unit=fact.unit,
        decimals=None if fact.decimals is None else str(fact.decimals),
        ixbrl_scale=_scale(fact.scale),
        sign=fact.sign,
        period_start=context.get("start_date"),
        period_end=context.get("end_date"),
        instant=context.get("instant"),
        dimensions={str(axis): str(member) for axis, member in dimensions.items()},
    )
