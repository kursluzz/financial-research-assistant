"""Text coverage oracle for the ingestion tests.

Independent of the parser: it reads the visible text of the original HTML with the standard
library's parser and checks how much of it reaches our blocks.

- Source text: every text node of the HTML, except `ix:header` (the hidden XBRL header),
  `script`, `style`, `title` and elements with `display:none`.
- Normalisation (both sides): Unicode NFKC, curly quotes and dashes made plain, lower case, words
  of letters only (numbers are checked separately, see `missing_numbers`).
- Comparison: 5-word shingles. Coverage = source shingles found in the output / source shingles.
  The output is passed in document order, so shingles across block boundaries match too.
- Missing text is merged into passages so a failure shows what was lost.
"""

import re
import unicodedata
from collections.abc import Iterable
from html.parser import HTMLParser
from pathlib import Path

_HIDDEN_TAGS = {"script", "style", "title", "ix:header"}
_HIDDEN_RE = re.compile(r"display\s*:\s*none")
_VOID_TAGS = {"br", "hr", "img", "meta", "link", "input", "col", "area", "base", "wbr"}
_TRANSLATE = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"})
_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


class _VisibleText(HTMLParser):
    """Collects text outside hidden elements. The standard library parser, not the lxml the
    filing parser uses, so the oracle does not share its behaviour."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._open: list[bool] = []  # one entry per open element: is it hidden?

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _VOID_TAGS:
            return
        style = dict(attrs).get("style") or ""
        self._open.append(tag in _HIDDEN_TAGS or bool(_HIDDEN_RE.search(style)))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass  # <div/>: opens and closes, holds no text

    def handle_endtag(self, tag: str) -> None:
        if tag not in _VOID_TAGS and self._open:
            self._open.pop()

    def handle_data(self, data: str) -> None:
        if not any(self._open):
            self.parts.append(data)


def visible_text(path: Path) -> str:
    parser = _VisibleText()
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    return " ".join(parser.parts)


def words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).translate(_TRANSLATE).lower()
    return re.findall(r"[a-z]+", text)


def _shingles(tokens: list[str]) -> list[tuple[str, ...]]:
    return [tuple(tokens[i : i + 5]) for i in range(len(tokens) - 4)]


def coverage(source: str, output: Iterable[str]) -> tuple[float, list[str]]:
    """Share of the source's 5-word shingles found in the output, and the missing passages."""
    produced = set(_shingles(words(" ".join(output))))
    tokens = words(source)
    shingles = _shingles(tokens)
    hits = [s in produced for s in shingles]
    passages: list[str] = []
    start: int | None = None
    for index, hit in enumerate([*hits, True]):
        if not hit and start is None:
            start = index
        elif hit and start is not None:
            passages.append(" ".join(tokens[start : index + 4]))
            start = None
    return (sum(hits) / len(hits) if hits else 1.0), passages


def numbers(text: str) -> set[str]:
    return {n.rstrip(".,").replace(",", "") for n in _NUMBER_RE.findall(text)}


def missing_numbers(source: str, output: Iterable[str]) -> set[str]:
    """Number tokens of the source (without separators) that appear nowhere in the output."""
    return numbers(source) - numbers(" ".join(output))
