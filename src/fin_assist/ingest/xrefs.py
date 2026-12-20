"""Cross-references in the filing text ("refer to Note 8", "Part II, Item 7") and their targets.

Items resolve to the parser's sections. Notes resolve to the heading block of the note in the
financial statements ("Note 8 – Income Taxes"). A reference whose target is not in this filing
stays unresolved rather than guessed.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from fin_assist.ingest.models import CrossRef

_PART_ITEM_RE = re.compile(r"\bPart\s+(IV|III|II|I)\s*,\s*Item\s+(\d{1,2}[A-C]?)\b", re.IGNORECASE)
_ITEM_RE = re.compile(r"\bItem\s+(\d{1,2}[A-C]?)\b", re.IGNORECASE)
_NOTE_RE = re.compile(r"\bNote\s+(\d{1,2})\b")
_NOTE_HEADING_RE = re.compile(r"^Note\s+(\d{1,2})\s*[–—-]\s*\S")


@dataclass(frozen=True)
class NoteHeading:
    block_id: str
    section_id: str | None


def find_note_heading(text: str) -> int | None:
    """The note number if `text` is a note heading such as "Note 8 – Income Taxes"."""
    match = _NOTE_HEADING_RE.match(" ".join(text.split()))
    return int(match.group(1)) if match else None


def find_references(
    text: str,
    sections: Mapping[str, tuple[str, str]],
    notes: Mapping[int, NoteHeading],
) -> list[CrossRef]:
    """References in `text`, in order. `sections` maps a section id to its (part, item)."""
    found: list[tuple[int, CrossRef]] = []
    covered: list[tuple[int, int]] = []
    for match in _PART_ITEM_RE.finditer(text):
        key = f"part_{match.group(1).lower()}_item_{match.group(2).lower()}"
        section = key if key in sections else None
        found.append((match.start(), CrossRef(match.group(0), "item", key, section, None)))
        covered.append(match.span())
    for match in _ITEM_RE.finditer(text):
        if any(start <= match.start() < end for start, end in covered):
            continue
        item = match.group(1).upper()
        keys = [key for key, (_, number) in sections.items() if number.upper() == item]
        target = keys[0] if len(keys) == 1 else f"item_{item.lower()}"
        section = keys[0] if len(keys) == 1 else None
        found.append((match.start(), CrossRef(match.group(0), "item", target, section, None)))
    for match in _NOTE_RE.finditer(text):
        number = int(match.group(1))
        heading = notes.get(number)
        found.append(
            (
                match.start(),
                CrossRef(
                    match.group(0),
                    "note",
                    f"Note {number}",
                    heading.section_id if heading else None,
                    heading.block_id if heading else None,
                ),
            )
        )
    return [ref for _, ref in sorted(found, key=lambda pair: pair[0])]
