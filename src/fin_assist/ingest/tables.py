"""Tables as JSON-ready rows of Decimal values, from the parser's grid of cells.

Filings lay a table out on a grid: a label spans several grid columns, and each value sits in
its own cells, with the "$" and "%" signs in cells next to it. Header cells span the value
columns they label. This module puts every value under its column's full header path and keeps:
- `raw`: the text as displayed ("$ 45,765");
- `value`: the number as displayed (45765);
- `display_multiplier`: what the displayed number is in (1000000 for "in millions");
- `normalized_value`: value * display_multiplier (45765000000).
The multiplier comes from the cell's XBRL fact when the cell is tagged, otherwise from the table
heading. When neither says, it stays None: units are never guessed.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from fin_assist.ingest.models import (
    Cell,
    Column,
    HeaderCell,
    PageSpan,
    RawCell,
    RawTable,
    Row,
    Table,
    XbrlFact,
)

_NUMBER_RE = re.compile(r"^\(?-?(\d{1,3}(,\d{3})+|\d+)?(\.\d+)?\)?$")
_DASHES = {"—", "–", "-", "—%"}
_CURRENCY = {"$", "US$", "€", "£"}
_SCALES = {
    "thousands": Decimal("1000"),
    "millions": Decimal("1000000"),
    "billions": Decimal("1000000000"),
}
_SCALE_RE = re.compile(r"\bin (thousands|millions|billions)\b", re.IGNORECASE)
_PER_SHARE_EXCEPTION_RE = re.compile(r"except[^)]*per[- ]share", re.IGNORECASE)
_SHARES_IN_THOUSANDS_RE = re.compile(r"shares[^.;)]*in thousands", re.IGNORECASE)
_UNKNOWN_MULTIPLIER = "unknown display multiplier"


def _clean(text: str) -> str:
    return " ".join(text.split())


def parse_number(text: str) -> Decimal | None:
    """The number shown in a cell, as a Decimal. Parentheses mean negative; a dash means none."""
    text = _clean(text).replace(" ", "")
    if not text or text in _DASHES or not _NUMBER_RE.match(text) or not re.search(r"\d", text):
        return None
    negative = text.startswith("(") and text.endswith(")")
    digits = text.strip("()").replace(",", "")
    try:
        number = Decimal(digits)
    except InvalidOperation:
        return None
    return -number if negative else number


def _is_value_text(text: str) -> bool:
    return parse_number(text) is not None or _clean(text) in _DASHES


@dataclass
class _Group:
    """One displayed value: its cells merged ("$", "45,765")."""

    position: int
    parts: list[str] = field(default_factory=list[str])
    fact_ids: list[str] = field(default_factory=list[str])
    number_text: str = ""

    @property
    def percent(self) -> bool:
        return "%" in self.parts


def _positions(cells: tuple[RawCell, ...]) -> list[tuple[int, RawCell]]:
    positions: list[tuple[int, RawCell]] = []
    column = 0
    for cell in cells:
        positions.append((column, cell))
        column += max(cell.colspan, 1)
    return positions


def _groups(cells: list[tuple[int, RawCell]]) -> list[_Group]:
    groups: list[_Group] = []
    prefix: list[str] = []
    for position, cell in cells:
        text = _clean(cell.text)
        if not text:
            continue
        if text in _CURRENCY:
            prefix.append(text)
        elif text in ("%", ")") and groups:
            groups[-1].parts.append(text)
        elif _is_value_text(text):
            groups.append(_Group(position, [*prefix, text], list(cell.fact_ids), text))
            prefix = []
        else:
            groups.append(_Group(position, [*prefix, text], list(cell.fact_ids)))
            prefix = []
    return groups


def _columns(header_rows: tuple[tuple[RawCell, ...], ...]) -> list[tuple[int, int, Column]]:
    """Leaf header spans (start, end, column), each with the header texts above it."""
    if not header_rows:
        return []
    spans = [
        [
            (start, start + max(cell.colspan, 1), _clean(cell.text))
            for start, cell in _positions(row)
        ]
        for row in header_rows
    ]
    leaves = [(start, end, text) for start, end, text in spans[-1] if text]
    columns: list[tuple[int, int, Column]] = []
    for start, end, text in leaves:
        path = [
            upper_text
            for row in spans[:-1]
            for upper_start, upper_end, upper_text in row
            if upper_text and upper_start <= start and end <= upper_end
        ]
        columns.append((start, end, Column(f"c{start}", (*path, text))))
    return columns


def _context_multiplier(label: str, context: str) -> Decimal | None:
    lowered = label.lower()
    if "per share" in lowered and _PER_SHARE_EXCEPTION_RE.search(context):
        return Decimal("1")
    if "share" in lowered and "per share" not in lowered:
        if _SHARES_IN_THOUSANDS_RE.search(context):
            return Decimal("1000")
        if re.search(r"except[^)]*shares", context, re.IGNORECASE):
            return None  # shares are excluded from the table's scale, and no scale is given
    match = _SCALE_RE.search(context)
    return _SCALES[match.group(1).lower()] if match else None


def _cell(
    group: _Group, column: str, label: str, context: str, facts: Mapping[str, XbrlFact]
) -> tuple[Cell, str | None]:
    raw = " ".join(group.parts)
    value = parse_number(group.number_text) if group.number_text else None
    fact = next((facts[i] for i in group.fact_ids if i in facts), None)
    multiplier: Decimal | None
    unit: str | None
    problem: str | None = None
    if group.percent:
        multiplier, unit = Decimal("0.01"), "percent"
    elif fact is not None and fact.value is not None:
        # The tagged value is the displayed number times 10**scale; no scale attribute means 0.
        multiplier, unit = Decimal(10) ** (fact.ixbrl_scale or 0), fact.unit
    else:
        multiplier = _context_multiplier(label, context)
        unit = "USD" if "$" in group.parts else None
        if value is not None and multiplier is None:
            problem = _UNKNOWN_MULTIPLIER
    normalized = value * multiplier if value is not None and multiplier is not None else None
    if (
        fact is not None
        and fact.value is not None
        and normalized is not None
        and abs(normalized) != abs(fact.value)
    ):
        problem = f"row {label!r}: {raw} does not match XBRL fact {fact.id} ({fact.value})"
    cell = Cell(column, raw, value, multiplier, normalized, unit, tuple(group.fact_ids))
    return cell, problem


def normalize_table(
    raw: RawTable,
    *,
    table_id: str,
    title: str | None,
    context: str,
    facts: Mapping[str, XbrlFact],
    section_id: str | None,
    block_id: str,
    pages: PageSpan | None = None,
    units_note: str | None = None,
) -> Table:
    """Our table: header path per column, one Cell per displayed value, problems as diagnostics.

    `context` is the text around the table that may state its units ("dollars in millions").
    """
    columns = _columns(raw.header_rows)
    extra: dict[int, Column] = {}
    rows: list[Row] = []
    diagnostics: list[str] = []
    unknown_rows: list[str] = []
    for raw_row in raw.rows:
        positioned = _positions(raw_row)
        label = ""
        if positioned and not _is_value_text(positioned[0][1].text):
            label = _clean(positioned[0][1].text)
            positioned = positioned[1:]
        cells: list[Cell] = []
        for group in _groups(positioned):
            column = next(
                (col for start, end, col in columns if start <= group.position < end), None
            )
            if column is None:
                column = extra.setdefault(group.position, Column(f"g{group.position}", ()))
            cell, problem = _cell(group, column.key, label, context, facts)
            cells.append(cell)
            if problem == _UNKNOWN_MULTIPLIER:
                if label not in unknown_rows:
                    unknown_rows.append(label)
            elif problem is not None and problem not in diagnostics:
                diagnostics.append(problem)
        if label or cells:
            rows.append(Row(label, tuple(cells)))
    if unknown_rows:
        shown = ", ".join(repr(r) for r in unknown_rows[:3])
        more = f" and {len(unknown_rows) - 3} more" if len(unknown_rows) > 3 else ""
        diagnostics.append(f"display multiplier unknown in {len(unknown_rows)} rows: {shown}{more}")
    all_columns = [col for _, _, col in columns] + [extra[k] for k in sorted(extra)]
    return Table(
        id=table_id,
        title=title,
        section_id=section_id,
        pages=pages or PageSpan(None, None),
        header_rows=tuple(
            tuple(HeaderCell(_clean(cell.text), cell.colspan) for cell in row)
            for row in raw.header_rows
        ),
        columns=tuple(all_columns),
        rows=tuple(rows),
        block_id=block_id,
        units_note=units_note,
        diagnostics=tuple(diagnostics),
    )


def to_markdown(table: Table) -> str:
    """The table as text for a chunk: title, units note, then a Markdown grid of the values."""
    lines = [line for line in (table.title, table.units_note) if line]
    headers = [" ".join(col.header_path) for col in table.columns]
    lines.append("| | " + " | ".join(headers) + " |")
    lines.append("| --- |" + " --- |" * len(table.columns))
    for row in table.rows:
        by_column: dict[str, list[str]] = {}
        for cell in row.cells:
            by_column.setdefault(cell.col, []).append(cell.raw)
        values = [" ".join(by_column.get(col.key, [])) for col in table.columns]
        lines.append(f"| {row.label} | " + " | ".join(values) + " |")
    return "\n".join(lines)
