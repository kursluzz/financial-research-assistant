"""Document structure the parser does not give: where sections start, and the risk factors of
Item 1A with their categories.

These rules work on our raw blocks only. Headings are styled text, not HTML headings, so the
rules use structure and style together and never one signal alone: a risk heading is emphasised
and followed by its explanation, a category is emphasised and followed by a risk heading. The
rules do not depend on one particular style (Apple's risk headings are bold italic).
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from fin_assist.ingest.models import PageSpan, RawBlock, RawSection, RiskItem, RiskKind

_SHORT_WORDS = 8  # a category heading is a short phrase
_SENTENCE_WORDS = 10  # a risk heading is a sentence
_MAX_HEADING_WORDS = 80  # longer emphasised text is an emphasised paragraph, not a heading
_PROSE_WORDS = 15  # blocks this long define the body style


def normalise(text: str) -> str:
    return " ".join(text.split())


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def locate_sections(blocks: Sequence[RawBlock], sections: Sequence[RawSection]) -> dict[str, int]:
    """Index of the first block of each section, found by matching the section's opening text.

    The parser's sections are text slices without positions, so their opening text is searched in
    the block stream, in order. The search starts after the previous section, which skips the
    table of contents. A section that cannot be found is left out.
    """
    buffer = ""
    starts: list[tuple[int, int]] = []  # (offset in buffer, block index)
    for index, block in enumerate(blocks):
        if block.kind in ("marker", "table"):
            continue
        starts.append((len(buffer), index))
        buffer += _key(block.text)

    def block_at(offset: int) -> int:
        candidate = starts[0][1]
        for start, index in starts:
            if start > offset:
                break
            candidate = index
        return candidate

    found: dict[str, int] = {}
    cursor = 0
    for section in sections:
        text = _key(section.text)
        for length in (80, 40, 20):
            if len(text) < length and length != 20:
                continue
            position = buffer.find(text[:length], cursor)
            if position >= 0:
                found[section.key] = block_at(position)
                cursor = position + 1
                break
    return found


def is_emphasised(block: RawBlock, body: tuple[bool, bool]) -> bool:
    """Bold or italic where the body text is not."""
    return (block.bold and not body[0]) or (block.italic and not body[1])


def body_style(blocks: Sequence[RawBlock]) -> tuple[bool, bool]:
    """The (bold, italic) style of most prose blocks."""
    prose = [b for b in blocks if len(b.text.split()) > _PROSE_WORDS]
    styles = Counter((b.bold, b.italic) for b in prose)
    return styles.most_common(1)[0][0] if styles else (False, False)


@dataclass
class _Score:
    risk: int = 0
    category: int = 0


def classify_risks(blocks: Sequence[RawBlock]) -> list[RiskItem]:
    """Risk and category headings among the blocks of Item 1A.

    `blocks` are the content blocks of Item 1A, without its own heading and the page footers.
    Each standalone emphasised block is scored on:
    - what follows it: another emphasised block (a category opens a group) or body text (a risk
      heading is followed by its explanation);
    - its length: a short phrase or a sentence;
    - a final period, as a supporting signal only.
    A block whose scores do not clearly point one way is returned as unclassified with the reasons.
    """
    # Fragments without letters (a lone "." in heading style) are not blocks of their own.
    content = [
        b for b in blocks if b.kind in ("text", "heading") and re.search(r"[A-Za-z]", b.text)
    ]
    body = body_style(content)
    candidates = {b.walk_index for b in content if is_emphasised(b, body)}
    items: list[RiskItem] = []
    category: str | None = None
    for position, block in enumerate(content):
        if block.walk_index not in candidates:
            continue
        text = normalise(block.text)
        words = len(text.split())
        reasons: list[str] = []
        score = _Score()
        following = content[position + 1] if position + 1 < len(content) else None
        if following is None:
            reasons.append("last block of the section")
        elif following.walk_index in candidates:
            score.category += 2
            reasons.append("followed by another heading")
        else:
            score.risk += 2
            reasons.append("followed by body text")
        if words <= _SHORT_WORDS:
            score.category += 1
            reasons.append(f"short ({words} words)")
        elif words >= _SENTENCE_WORDS:
            score.risk += 1
            reasons.append(f"sentence length ({words} words)")
        if text.endswith("."):
            score.risk += 1
            reasons.append("ends with a period")
        kind: RiskKind
        if words > _MAX_HEADING_WORDS:
            kind = "unclassified"
            reasons.append("too long for a heading")
        elif score.risk - score.category >= 2:
            kind = "risk"
        elif score.category - score.risk >= 2:
            kind = "category"
        else:
            kind = "unclassified"
        if kind == "category":
            category = text
        items.append(
            RiskItem(
                index=len(items),
                kind=kind,
                text=text,
                block_id=f"b{block.walk_index:05d}",
                pages=PageSpan(None, None),  # the pipeline fills in the pages
                reasons=tuple(reasons),
                category=category if kind == "risk" else None,
            )
        )
    return items
