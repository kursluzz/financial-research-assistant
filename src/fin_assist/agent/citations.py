"""Deterministic checks of an answer's citations and figures against the current turn.

An answer is read as claims: lines, then sentences in a line. The checks:

- every `[S#]` and `[C#]` names a source or calculation of this turn;
- bracketed ids in another form (`[1]`, `[Source 2]`) are reported, as they cite nothing;
- every cited calculation has inputs that come from sources of this turn;
- a claim with a figure cites something, and each figure in it is found in what it cites: a
  number in a cited source's text (in the same or a larger unit, rounded the same way, so
  "$45.8 billion" matches a table's "45,765" in millions), or a cited calculation's result or
  inputs. A ratio calculation (0.4879), or a sum or difference of ratios, also supports the
  same figure as a percentage or in points (48.8%). A percentage the model worked out itself
  and cited to the table it read is reported, since the table does not state it.

A figure is a percentage or a number of points, an amount of money, a number with a scale word
(million, billion), or a number written with a thousands separator or decimals. Small whole
numbers ("3 risk factors", "Item 7", "Note 8") and years are not figures, so ordinary prose
passes.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from fin_assist.agent.state import Calculation, Issue, Source

CITATION = re.compile(r"\[((?:[SC]\d+)(?:\s*[,;]\s*[SC]\d+)*)\]")
_ID = re.compile(r"[SC]\d+")
# Bracketed numbers that look like citations but are not in the [S#] / [C#] form.
_MALFORMED = re.compile(
    r"\[(?:(?:source|src|calc|calculation|ref|s|c)\s*#?\s*)?\d+(?:\s*[,;]\s*\d+)*\]", re.IGNORECASE
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'*(])")

_SCALES = {
    "k": Decimal(10) ** 3,
    "thousand": Decimal(10) ** 3,
    "m": Decimal(10) ** 6,
    "mn": Decimal(10) ** 6,
    "million": Decimal(10) ** 6,
    "b": Decimal(10) ** 9,
    "bn": Decimal(10) ** 9,
    "billion": Decimal(10) ** 9,
    "trillion": Decimal(10) ** 12,
}
# The final lookahead keeps a number whole: "45,765M" is 45,765 million, never "45".
_FIGURE = re.compile(
    r"(?P<currency>(?:US)?\$\s?|USD\s?)?"
    r"(?<![\w.,/-])(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?:\.(?P<frac>\d+))?"
    r"(?:\s?(?P<percent>%|percent\b|per cent\b|(?:percentage |basis )?points?\b|pp\b|bps\b))?"
    r"(?:\s?(?P<scale>thousand|million|billion|trillion|mn|bn|[MBK])\b)?"
    r"(?![\w/-]|[.,]\d)",
    re.IGNORECASE,
)
_NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?")
_MULTIPLIERS = [Decimal(10) ** n for n in (0, 3, 6, 9, 12)]
_BASIS_POINT = Decimal("0.01")  # 25 bps is 0.25 percentage points


def _is_bps(marker: str | None) -> bool:
    return marker is not None and marker.lower().startswith(("bps", "basis"))


@dataclass(frozen=True)
class Figure:
    text: str
    value: Decimal  # as written, without the scale word: 45.8 for "$45.8 billion"
    places: int  # decimal places as written
    scale: Decimal  # 10**9 for "billion", 0.01 for basis points, 1 without a scale word
    percent: bool


def check_answer(
    answer: str, sources: Mapping[str, Source], calculations: Mapping[str, Calculation]
) -> list[Issue]:
    """Every problem found in the answer; an empty list means it passes."""
    if not answer.strip():
        return [Issue("empty", "The answer is empty.")]
    issues: list[Issue] = []
    cited = set(cited_ids(answer))
    for unknown in sorted(i for i in cited if i.startswith("S") and i not in sources):
        issues.append(
            Issue(
                "unknown_source",
                f"[{unknown}] is not a source of this turn. Cite only sources returned by the "
                "tools in this turn; search again to cite something from an earlier answer.",
            )
        )
    for unknown in sorted(i for i in cited if i.startswith("C") and i not in calculations):
        issues.append(
            Issue(
                "unknown_calculation",
                f"[{unknown}] is not a calculation of this turn. Compute the figure with "
                "calculate and cite the [C#] it returns.",
            )
        )
    for malformed in sorted({m[0] for m in _MALFORMED.finditer(CITATION.sub("", answer))}):
        issues.append(
            Issue(
                "malformed_citation",
                f"{malformed} is not a citation. Cite a source as [S1] and a calculation as [C1].",
            )
        )
    for calc_id in sorted(i for i in cited if i in calculations):
        missing = [
            i.reference
            for i in calculations[calc_id].inputs
            if i.source_id not in sources and i.source_id not in calculations
        ]
        if missing:
            issues.append(
                Issue(
                    "invalid_calculation",
                    f"[{calc_id}] uses inputs whose sources are not in this turn: "
                    f"{', '.join(missing)}.",
                )
            )
    if sources and not cited:
        issues.append(
            Issue(
                "no_citation",
                "The answer cites none of the sources found. Cite the source of each statement "
                "taken from them.",
            )
        )
    for claim in claims(answer):
        issues.extend(_check_claim(claim, sources, calculations))
    return issues


def cited_ids(text: str) -> list[str]:
    """The [S#] and [C#] ids cited in a text, in order of first citation."""
    ids = (i for match in CITATION.finditer(text) for i in _ID.findall(match[1]))
    return list(dict.fromkeys(ids))


def claims(answer: str) -> list[str]:
    """The answer split into lines, and each line into sentences."""
    return [
        sentence.strip()
        for line in answer.splitlines()
        for sentence in _SENTENCE_END.split(line)
        if sentence.strip()
    ]


def figures(text: str) -> list[Figure]:
    """The figures in a piece of text, citations left out."""
    found: list[Figure] = []
    for match in _FIGURE.finditer(CITATION.sub(" ", text)):
        whole, frac = match["int"], match["frac"] or ""
        percent = match["percent"] is not None
        money = match["currency"] is not None
        scale_word = (match["scale"] or "").lower()
        if not (percent or money or scale_word or "," in whole or frac):
            number = int(whole)
            if number < 1000 or 1900 <= number <= 2100:
                continue
        found.append(
            Figure(
                text=match[0].strip(),
                value=Decimal(whole.replace(",", "") + (f".{frac}" if frac else "")),
                places=len(frac),
                scale=_BASIS_POINT
                if _is_bps(match["percent"])
                else _SCALES.get(scale_word, Decimal(1)),
                percent=percent,
            )
        )
    return found


def numbers(text: str) -> set[Decimal]:
    """Every number written in a text, as written (no unit, no sign)."""
    return {
        Decimal(whole.replace(",", "") + (f".{frac}" if frac else ""))
        for whole, frac in _NUMBER.findall(text)
    }


def supports(figure: Figure, candidates: Iterable[Decimal]) -> bool:
    """True if a candidate, rounded or cut to the figure's precision, is the figure.

    A candidate may be in a smaller unit than the figure (millions in a table, billions in the
    answer), so it is tried at each power of a thousand; percentages are compared as they are.
    """
    target = abs(figure.value)
    quantum = Decimal(1).scaleb(-figure.places)
    multipliers = [Decimal(1)] if figure.percent else _MULTIPLIERS
    for candidate in candidates:
        for multiplier in multipliers:
            scaled = abs(candidate) * multiplier / figure.scale
            if scaled > target * 2 + 1:  # far too large; also keeps quantize in precision
                continue
            if scaled.quantize(quantum, rounding=ROUND_HALF_UP) == target:
                return True
            if scaled.quantize(quantum, rounding=ROUND_DOWN) == target:
                return True
    return False


def _is_fraction(calculation: Calculation, calculations: Mapping[str, Calculation]) -> bool:
    """A ratio (0.4879), or a sum or difference of ratios: the answer may write it as a
    percentage or in percentage points (48.8%, 19.2 points). Only a calculation's own result
    counts; a number printed in a source is not read as a fraction."""
    if calculation.operation == "ratio":
        return True
    if calculation.operation not in ("sum", "difference") or not calculation.inputs:
        return False
    earlier = [
        calculations.get(item.reference.removeprefix("calc:")) for item in calculation.inputs
    ]
    return all(
        item.reference.startswith("calc:") and c is not None and c.operation == "ratio"
        for item, c in zip(calculation.inputs, earlier, strict=True)
    )


def _check_claim(
    claim: str, sources: Mapping[str, Source], calculations: Mapping[str, Calculation]
) -> list[Issue]:
    found = figures(claim)
    if not found:
        return []
    ids = cited_ids(claim)
    excerpt = claim if len(claim) <= 160 else claim[:157] + "..."
    if not ids:
        listed = ", ".join(f"'{f.text}'" for f in found)
        return [
            Issue(
                "uncited_figure",
                f'{listed} has no citation in: "{excerpt}". Cite the source that states each '
                "figure, or compute it with calculate and cite the [C#].",
            )
        ]
    candidates: set[Decimal] = set()
    as_percent: set[Decimal] = set()  # fractions a percentage may be written from
    for i in ids:
        if i in sources:
            candidates |= numbers(sources[i].text)
        elif i in calculations:
            calculation = calculations[i]
            candidates.add(calculation.result)
            candidates |= numbers(calculation.display)
            if _is_fraction(calculation, calculations):
                as_percent.add(calculation.result * 100)
            for item in calculation.inputs:
                candidates.add(item.value)
                candidates |= numbers(item.shown)
    issues: list[Issue] = []
    for figure in found:
        allowed = candidates | as_percent if figure.percent else candidates
        if not supports(figure, allowed):
            cited = ", ".join(f"[{i}]" for i in ids)
            issues.append(
                Issue(
                    "unsupported_figure",
                    f"'{figure.text}' is not stated in {cited} and is not the result of a cited "
                    f'calculation, in: "{excerpt}". Cite the source that states it, or compute '
                    "it with calculate and cite the [C#].",
                )
            )
    return issues
