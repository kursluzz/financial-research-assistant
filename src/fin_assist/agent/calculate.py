"""Calculations on values of the filing, in `Decimal`.

The model does not pass numbers. It passes references to table cells (`cell:t00519/r10/c3`),
XBRL facts (`fact:f-91`) or earlier calculations of the turn (`calc:C1`); each one is resolved
against the indexed filing or the turn's calculations, and only a table retrieved in the current
turn may be used, so every input traces back to a source the model was shown. The operations
are fixed; there is no expression language and no literal operand.

A figure from a web page enters as a quote, `quote:S7/68.8%`: the figure as the page writes it,
accepted only if the text of that web source, returned in this turn, states it. The quote makes
the input traceable to the page, not true; the answer still has to say it comes from the web.

Percentages are in percentage points throughout: a table cell "39.3 %" is 39.3, as is the result
of `percentage`, so they can be combined.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Any

from fin_assist.agent.citations import Figure, figures
from fin_assist.agent.filing import FilingIndex, ToolInputError
from fin_assist.agent.state import Calculation, CalculationInput, Operation, Source

# Columns are c<n> under a header, or g<n> for values the parser found under no header.
_CELL = re.compile(r"cell:(?P<table>t\w+)/r(?P<row>\d+)/(?P<col>[cg]\d+)")
_FACT = re.compile(r"fact:(?P<fact>[\w-]+)")
_CALC = re.compile(r"calc:(?P<calc>C\d+)")
_QUOTE = re.compile(r"quote:(?P<source>S\d+)/(?P<figure>.+)")
_MONEY = re.compile(r"^(?:US)?\$|^USD", re.IGNORECASE)
_PERCENT = re.compile(r"%|\bper ?cent\b", re.IGNORECASE)

# The one mix of units a ratio takes: a share price (a USD amount) over a per-share amount, such
# as diluted earnings per share, which gives a P/E ratio. Any other mix is refused.
_PRICE_OVER_PER_SHARE = ("USD", "USD/shares")

# The number of inputs each operation takes: (at least, at most).
ARITY: dict[Operation, tuple[int, int]] = {
    "sum": (2, 10),
    "difference": (2, 2),
    "ratio": (2, 2),
    "percentage": (2, 2),
    "percent_change": (2, 2),
}
_FORMULAS: dict[Operation, str] = {
    "difference": "a - b",
    "ratio": "a / b",
    "percentage": "a / b * 100",
    "percent_change": "(a - b) / b * 100",
}
_HUNDRED = Decimal(100)
_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Result:
    value: Decimal
    display: str
    unit: str | None


def resolve(
    reference: str,
    filing: FilingIndex,
    retrieved: Mapping[str, str],
    calculations: Mapping[str, Calculation],
    sources: Mapping[str, Source] | None = None,
) -> CalculationInput:
    """The value a reference names, checked against the filing or the turn's records.

    `retrieved` maps the id of each table shown to the model in this turn to its source id;
    `sources` are the turn's sources, for quotes. Raises `ToolInputError` with a message the
    model can act on.
    """
    reference = reference.strip()
    if quote := _QUOTE.fullmatch(reference):
        return _resolve_quote(reference, quote["source"], quote["figure"].strip(), sources or {})
    if calc := _CALC.fullmatch(reference):
        earlier = calculations.get(calc["calc"])
        if earlier is None:
            raise ToolInputError(f"{reference}: no calculation {calc['calc']} in this turn")
        return CalculationInput(
            reference=reference,
            label=earlier.description,
            value=earlier.result,
            shown=earlier.display,
            unit=earlier.unit,
            source_id=earlier.id,
            page=None,
        )
    if cell := _CELL.fullmatch(reference):
        return _resolve_cell(
            reference, cell["table"], int(cell["row"]), cell["col"], filing, retrieved
        )
    if fact := _FACT.fullmatch(reference):
        return _resolve_fact(reference, fact["fact"], filing, retrieved)
    raise ToolInputError(
        f"{reference!r} is not a reference; use cell:<table>/r<row>/<column> as shown in a "
        "retrieved table (cell:t00519/r10/c3), fact:<id> (fact:f-91), calc:<id> (calc:C1) "
        "or quote:<web source>/<figure> (quote:S7/68.8%)"
    )


def _resolve_quote(
    reference: str, source_id: str, text: str, sources: Mapping[str, Source]
) -> CalculationInput:
    source = sources.get(source_id)
    if source is None:
        raise ToolInputError(f"{reference}: no source {source_id} in this turn")
    if source.kind != "web":
        raise ToolInputError(
            f"{reference}: {source_id} is from the filing; use the cells or facts of its tables"
        )
    found = figures(text)
    if len(found) != 1 or found[0].text != text:
        raise ToolInputError(
            f"{reference}: {text!r} is not one figure; quote it as the page writes it, such as "
            "68.8% or $245.1 billion"
        )
    figure = found[0]
    percent = _PERCENT.search(text) is not None
    if figure.percent and not percent:
        raise ToolInputError(f"{reference}: quote a percentage or an amount, not {text!r}")
    stated = any(_kind(f) == _kind(figure) for f in figures(source.text))
    if not stated:
        raise ToolInputError(
            f"{reference}: {source_id} does not state {text}; quote a figure as the page writes it"
        )
    money = _MONEY.match(text) is not None
    return CalculationInput(
        reference=reference,
        label=f"{source.title} (web, unverified)",
        value=figure.value if percent else figure.value * figure.scale,
        shown=text,
        unit="percent" if percent else "USD" if money else None,
        source_id=source_id,
        page=None,
    )


def _kind(figure: Figure) -> tuple[Decimal, Decimal, bool, bool, bool]:
    """What a quoted figure must share with the page: value, scale, and the kind of figure.

    "68.8%" does not match "68.8 points" or "$68.8", and "$245.1 billion" does not match
    "245.1 billion" or "$245.1 million".
    """
    text = figure.text
    percent = figure.percent and _PERCENT.search(text) is not None
    return figure.value, figure.scale, figure.percent, percent, _MONEY.match(text) is not None


def _resolve_cell(
    reference: str,
    table_id: str,
    row_index: int,
    col: str,
    filing: FilingIndex,
    retrieved: Mapping[str, str],
) -> CalculationInput:
    if table_id not in retrieved:
        raise ToolInputError(
            f"{reference}: table {table_id} was not retrieved in this turn; find it with "
            "document_qa first"
        )
    table = filing.table(table_id)
    if table is None:
        raise ToolInputError(f"{reference}: the filing has no table {table_id}")
    rows: list[dict[str, Any]] = table["rows"]
    if row_index >= len(rows):
        raise ToolInputError(f"{reference}: table {table_id} has rows r0 to r{len(rows) - 1}")
    row = rows[row_index]
    cells: list[dict[str, Any]] = row["cells"] or []
    cell = next((c for c in cells if c["col"] == col), None)
    if cell is None:
        present = ", ".join(c["col"] for c in cells) or "none"
        raise ToolInputError(
            f"{reference}: row r{row_index} ({row['label']}) has no value in column {col}; "
            f"columns with values: {present}"
        )
    if cell["normalized_value"] is None:
        raise ToolInputError(f"{reference}: {cell['raw']!r} is not a number")
    headers: dict[str, list[str]] = {c["key"]: c["header_path"] for c in table["columns"]}
    column = " / ".join(headers.get(col, [col]))
    # A percentage cell stores 39.3 % as 0.393; calculations use percentage points.
    number = cell["value"] if cell["unit"] == "percent" else cell["normalized_value"]
    return CalculationInput(
        reference=reference,
        label=f"{row['label']} | {column}",
        value=Decimal(number),
        shown=cell["raw"],
        unit=cell["unit"],
        source_id=retrieved[table_id],
        page=table["pages"]["start"],
    )


def _resolve_fact(
    reference: str, fact_id: str, filing: FilingIndex, retrieved: Mapping[str, str]
) -> CalculationInput:
    fact = filing.fact(fact_id)
    if fact is None:
        raise ToolInputError(f"{reference}: the filing has no XBRL fact {fact_id}")
    if fact.value is None:
        raise ToolInputError(f"{reference}: {fact.concept} is not numeric")
    for table_id, source_id in retrieved.items():
        table = filing.table(table_id)
        found = _fact_cell(table, fact_id) if table is not None else None
        if table is not None and found is not None:
            row_label, column, shown = found
            return CalculationInput(
                reference=reference,
                label=f"{row_label} | {column} ({fact.concept})",
                value=fact.value,
                shown=shown,
                unit=fact.unit,
                source_id=source_id,
                page=table["pages"]["start"],
            )
    raise ToolInputError(
        f"{reference}: fact {fact_id} is in no table retrieved in this turn; retrieve the table "
        "that shows it first"
    )


def _fact_cell(table: dict[str, Any], fact_id: str) -> tuple[str, str, str] | None:
    """The row label, column header and printed value of the cell that shows the fact."""
    headers: dict[str, list[str]] = {c["key"]: c["header_path"] for c in table["columns"]}
    rows: list[dict[str, Any]] = table["rows"]
    for row in rows:
        cells: list[dict[str, Any]] = row["cells"] or []
        for cell in cells:
            if fact_id in cell["xbrl_fact_ids"]:
                column = " / ".join(headers.get(cell["col"], [cell["col"]]))
                return row["label"], column, cell["raw"]
    return None


def compute(operation: Operation, inputs: Sequence[CalculationInput]) -> Result:
    """The operation on the inputs' values, in that order. Raises `ToolInputError`."""
    least, most = ARITY[operation]
    if not least <= len(inputs) <= most:
        expected = f"{least}" if least == most else f"{least} to {most}"
        raise ToolInputError(f"{operation} takes {expected} inputs, got {len(inputs)}")
    units = tuple(i.unit for i in inputs)
    if len(set(units)) > 1 and not (operation == "ratio" and units == _PRICE_OVER_PER_SHARE):
        listed = ", ".join(f"{i.reference} is {i.unit or 'unitless'}" for i in inputs)
        raise ToolInputError(f"inputs must be in one unit: {listed}")
    unit = inputs[0].unit
    values = [i.value for i in inputs]
    with localcontext() as context:
        context.prec = 28
        if operation == "sum":
            total = sum(values, Decimal(0))
            return Result(total, _amount(total, unit), unit)
        a, b = values
        if operation == "difference":
            return Result(a - b, _amount(a - b, unit), unit)
        if b == 0:
            raise ToolInputError(f"{inputs[1].reference} is zero; cannot divide by it")
        if operation == "ratio":
            value = a / b
            return Result(value, _rounded(value, "0.0001"), None)
        if operation == "percentage":
            value = a / b * _HUNDRED
            return Result(value, _rounded(value, "0.01") + "%", "percent")
        value = (a - b) / b * _HUNDRED
        sign = "+" if value > 0 else ""
        return Result(value, sign + _rounded(value, "0.01") + "%", "percent")


def formula(operation: Operation, count: int) -> str:
    """The formula with one letter per input: "a + b + c"."""
    if operation == "sum":
        return " + ".join("abcdefghij"[:count])
    return _FORMULAS[operation]


def _rounded(value: Decimal, places: str) -> str:
    return f"{value.quantize(Decimal(places), rounding=ROUND_HALF_UP):,f}"


def _amount(value: Decimal, unit: str | None) -> str:
    if unit == "percent":
        return _rounded(value, "0.01") + " percentage points"
    if unit == "USD" and value % _MILLION == 0:
        return f"${value / _MILLION:,f} million"
    if unit == "USD":
        return f"${value:,f}"
    return f"{value:,f}" + (f" {unit}" if unit else "")
