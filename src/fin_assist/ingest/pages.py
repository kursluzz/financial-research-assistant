"""Printed page numbers for every block.

The filing marks each page end with `<hr style="page-break-after:always">`. Before parsing, a
copy of the HTML gets a marker block in front of every such break and one at the end of the body
(the last page has no break). After parsing, physical page k holds the blocks between markers
k-1 and k.

The printed number comes from the page footer, the last text block of a page. The footer template
is learned from the filing: the last block minus its trailing number, repeated on pages whose
numbers run in sequence ("Apple Inc. | 2026 Form 10-K | 5"). A number that breaks the sequence,
and every page without a footer (cover, table of contents), gets None.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from fin_assist.ingest.models import RawBlock

MARKER_RE = re.compile(r"@@PAGEEND (\d+)@@")
_PAGE_BREAK_RE = re.compile(r"<hr\b[^>]*page-break-after:\s*always[^>]*>", re.IGNORECASE)
_BODY_END_RE = re.compile(r"</body\s*>", re.IGNORECASE)
_FOOTER_RE = re.compile(r"^(?P<prefix>.*?)(?P<number>\d{1,4})\s*$", re.DOTALL)

# A template must repeat, with numbers in sequence, on this many pages to count as the footer.
MIN_FOOTER_PAGES = 3


def insert_page_markers(html: str) -> str:
    """Return a copy of `html` with a marker before every page break and at the end of the body."""
    count = 0

    def marker() -> str:
        nonlocal count
        count += 1
        return f"<div>@@PAGEEND {count}@@</div>"

    marked = _PAGE_BREAK_RE.sub(lambda match: marker() + match.group(0), html)
    end = list(_BODY_END_RE.finditer(marked))
    if end:
        position = end[-1].start()
        marked = marked[:position] + marker() + marked[position:]
    else:
        marked += marker()
    return marked


@dataclass(frozen=True)
class PageLayout:
    """Printed page per block (by walk index), the footer blocks, and what could not be read."""

    printed: dict[int, int | None]
    footer_indexes: frozenset[int]
    diagnostics: tuple[str, ...]

    def page_of(self, walk_index: int) -> int | None:
        return self.printed.get(walk_index)


def _normalise(text: str) -> str:
    return " ".join(text.split())


def _split_pages(blocks: Sequence[RawBlock]) -> list[list[RawBlock]]:
    pages: list[list[RawBlock]] = [[]]
    for block in blocks:
        if block.kind == "marker":
            pages.append([])
        else:
            pages[-1].append(block)
    if not pages[-1]:
        pages.pop()  # nothing after the final marker
    return pages


@dataclass(frozen=True)
class _Candidate:
    block: RawBlock
    template: str
    number: int


def _footer_candidate(page: Sequence[RawBlock]) -> _Candidate | None:
    """The last non-empty text block of a page, if it ends with a number."""
    for block in reversed(page):
        text = _normalise(block.text)
        if block.kind == "table" or not text:
            continue
        match = _FOOTER_RE.match(text)
        if match is None:
            return None
        return _Candidate(block, match.group("prefix").strip(), int(match.group("number")))
    return None


def _template(candidates: Sequence[_Candidate | None]) -> tuple[str, int] | None:
    """The footer template and the offset of its numbers from the physical page index.

    A template counts only if MIN_FOOTER_PAGES pages agree on the offset: a repeated last line
    whose number does not run in sequence is not a page footer.
    """
    agreeing = Counter(
        (c.template, c.number - physical) for physical, c in enumerate(candidates) if c is not None
    )
    if not agreeing:
        return None
    (template, offset), count = agreeing.most_common(1)[0]
    return (template, offset) if count >= MIN_FOOTER_PAGES else None


def assign_pages(blocks: Sequence[RawBlock]) -> PageLayout:
    """Give every block its printed page number, or None when the page is unknown."""
    pages = _split_pages(blocks)
    candidates = [_footer_candidate(page) for page in pages]
    found = _template(candidates)
    diagnostics: list[str] = []
    if found is None:
        diagnostics.append("no repeated page footer found; every page number is unknown")

    printed: dict[int, int | None] = {}
    footer_indexes: set[int] = set()
    for physical, page in enumerate(pages):
        number: int | None = None
        candidate = candidates[physical]
        if found is not None and candidate is not None and candidate.template == found[0]:
            footer_indexes.add(candidate.block.walk_index)
            if candidate.number - physical == found[1]:
                number = candidate.number
            else:
                diagnostics.append(
                    f"physical page {physical + 1}: printed number {candidate.number} is out of "
                    "sequence"
                )
        for block in page:
            printed[block.walk_index] = number

    for block in blocks:
        if block.kind == "marker":
            printed[block.walk_index] = None

    return PageLayout(
        printed=printed,
        footer_indexes=frozenset(footer_indexes),
        diagnostics=tuple(diagnostics),
    )
