"""A turn's result as text for the terminal: the answer, what it cites, and how the turn ended."""

from fin_assist.agent.session import TurnResult
from fin_assist.agent.state import Calculation, Source

_STATUS_NOTES = {
    "answered": "the answer passed the citation check",
    "partial": "the answer has problems the citation check could not get fixed; read it with care",
    "exhausted": "the tool budget ran out before an answer was written",
    "failed": "no answer",
    "declined": "the question is outside what this assistant answers",
}


def format_result(result: TurnResult) -> str:
    parts: list[str] = []
    if result.answer:
        parts.append(result.answer.strip())
    sources = result.cited_sources()
    if sources:
        parts.append("Sources\n" + "\n".join(_source_line(s) for s in sources))
    calculations = result.cited_calculations()
    if calculations:
        parts.append("Calculations\n" + "\n".join(_calculation_lines(c) for c in calculations))
    status = f"Status: {result.status} ({_STATUS_NOTES[result.status]})"
    if result.warnings:
        label = "Warnings" if result.status == "partial" else "Reason"
        status += f"\n{label}:\n" + "\n".join(f"  - {w}" for w in result.warnings)
    parts.append(status)
    return "\n\n".join(parts)


def _source_line(source: Source) -> str:
    if source.kind == "web":
        return f"  [{source.id}] web: {source.title}, {source.location}"
    return f"  [{source.id}] Apple 10-K FY2026: {source.location}"


def _calculation_lines(calculation: Calculation) -> str:
    lines = [
        f"  [{calculation.id}] {calculation.description} = {calculation.display}"
        f" ({calculation.formula})"
    ]
    for letter, item in zip("abcdefghij", calculation.inputs, strict=False):
        where = f"{item.reference}, [{item.source_id}]"
        if item.page is not None:
            where += f", p. {item.page}"
        lines.append(f"       {letter} = {item.label}: {item.shown} ({where})")
    return "\n".join(lines)
