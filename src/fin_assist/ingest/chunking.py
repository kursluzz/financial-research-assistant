"""Structure-aware chunks.

The pipeline gives every content block its section path (Part > Item > category > risk, or
Part > Item > note > subheading). A text chunk holds consecutive blocks with the same path and
never crosses a path change, so a chunk never mixes two sections or two risks.

The size of a text chunk is checked by a `SizeLimit`. The default, `WORDS`, counts the words of the
text (at most 380, about 500 tokens of prose) and needs no model. Indexing passes `tokens(...)`
instead: the embedding model's own token count of the whole embedded text, section path
included, so every chunk fits the model's window. A single sentence longer than the limit stays
one piece; the caller sees it is too long. Each table is exactly one chunk, never split, with its
title, columns and section path; the limit does not apply to it.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from fin_assist.ingest.models import Block, Chunk, PageSpan, Table
from fin_assist.ingest.tables import to_markdown

MAX_WORDS = 380  # about 500 tokens of English prose
_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")


def embed_text(path: Sequence[str], text: str) -> str:
    """What the embedding model sees for a text chunk: its section path, then its text."""
    return " > ".join(path) + "\n\n" + text


@dataclass(frozen=True)
class SizeLimit:
    """`measure(path, text)` is a chunk's size; a chunk is at most `limit`."""

    measure: Callable[[tuple[str, ...], str], int]
    limit: int


def _words(_path: tuple[str, ...], text: str) -> int:
    return len(text.split())


WORDS = SizeLimit(_words, MAX_WORDS)


def tokens(count: Callable[[str], int], limit: int) -> SizeLimit:
    """Size as the model's token count of the whole embedded text, section path included."""
    return SizeLimit(lambda path, text: count(embed_text(path, text)), limit)


@dataclass(frozen=True)
class ChunkInput:
    block: Block
    path: tuple[str, ...]
    risk_index: int | None = None
    table: Table | None = None


def _sentences_within(text: str, path: tuple[str, ...], size: SizeLimit) -> list[str]:
    """Split one oversized block at sentence ends into pieces that fit, where a sentence allows."""
    pieces: list[str] = []
    current: list[str] = []
    for sentence in _SENTENCE_END_RE.split(text):
        if current and size.measure(path, " ".join([*current, sentence])) > size.limit:
            pieces.append(" ".join(current))
            current = []
        current.append(sentence)
    if current:
        pieces.append(" ".join(current))
    return pieces


class _Builder:
    def __init__(self, size: SizeLimit) -> None:
        self.chunks: list[Chunk] = []
        self._size = size
        self._texts: list[str] = []
        self._blocks: list[Block] = []
        self._path: tuple[str, ...] = ()
        self._risk: int | None = None

    def _make(
        self,
        kind: str,
        text: str,
        blocks: Sequence[Block],
        path: tuple[str, ...],
        risk: int | None,
        table: Table | None = None,
    ) -> None:
        if table is not None:
            pages = table.pages
        else:
            pages = PageSpan.of([page for b in blocks for page in (b.pages.start, b.pages.end)])
        self.chunks.append(
            Chunk(
                id=f"c{len(self.chunks) + 1:04d}",
                kind="table" if kind == "table" else "text",
                text=text,
                embed_text=embed_text(path, text),
                section_id=blocks[0].section_id if blocks else None,
                section_path=path,
                pages=pages,
                block_ids=tuple(b.id for b in blocks),
                risk_index=risk,
                table_id=table.id if table is not None else None,
            )
        )

    def flush(self) -> None:
        if self._texts:
            self._make("text", "\n\n".join(self._texts), self._blocks, self._path, self._risk)
        self._texts, self._blocks = [], []

    def _fits(self, text: str) -> bool:
        return self._size.measure(self._path, text) <= self._size.limit

    def add(self, item: ChunkInput) -> None:
        if item.table is not None:
            self.flush()
            self._make(
                "table",
                to_markdown(item.table),
                [item.block],
                item.path,
                item.risk_index,
                item.table,
            )
            return
        text = item.block.text.strip()
        if not text:
            return
        if item.path != self._path or item.risk_index != self._risk:
            self.flush()
            self._path, self._risk = item.path, item.risk_index
        if not self._fits("\n\n".join([*self._texts, text])):
            self.flush()
            if not self._fits(text):
                for piece in _sentences_within(text, item.path, self._size):
                    self._make("text", piece, [item.block], item.path, item.risk_index)
                return
        self._texts.append(text)
        self._blocks.append(item.block)


def build_chunks(inputs: Sequence[ChunkInput], size: SizeLimit = WORDS) -> list[Chunk]:
    builder = _Builder(size)
    for item in inputs:
        builder.add(item)
    builder.flush()
    return builder.chunks
