"""Structure-aware chunks.

The pipeline gives every content block its section path (Part > Item > category > risk, or
Part > Item > note > subheading). A text chunk holds consecutive blocks with the same path and
never crosses a path change, so a chunk never mixes two sections or two risks. Text chunks aim at
about 300-500 tokens, counted here as words (MAX_WORDS) until the embedding model's tokenizer is
in place; the size is a guide, not a hard limit for tables. Each table is exactly one chunk, never
split, with its title, columns and section path.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from fin_assist.ingest.models import Block, Chunk, PageSpan, Table
from fin_assist.ingest.tables import to_markdown

MAX_WORDS = 380  # about 500 tokens of English prose
_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class ChunkInput:
    block: Block
    path: tuple[str, ...]
    risk_index: int | None = None
    table: Table | None = None


def _sentences_within(text: str, limit: int) -> list[str]:
    """Split one oversized block at sentence ends into pieces of at most `limit` words."""
    pieces: list[str] = []
    current: list[str] = []
    count = 0
    for sentence in _SENTENCE_END_RE.split(text):
        size = len(sentence.split())
        if current and count + size > limit:
            pieces.append(" ".join(current))
            current, count = [], 0
        current.append(sentence)
        count += size
    if current:
        pieces.append(" ".join(current))
    return pieces


class _Builder:
    def __init__(self) -> None:
        self.chunks: list[Chunk] = []
        self._texts: list[str] = []
        self._blocks: list[Block] = []
        self._path: tuple[str, ...] = ()
        self._risk: int | None = None
        self._words = 0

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
                embed_text=" > ".join(path) + "\n\n" + text,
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
        self._texts, self._blocks, self._words = [], [], 0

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
        size = len(text.split())
        if size > MAX_WORDS:
            self.flush()
            for piece in _sentences_within(text, MAX_WORDS):
                self._make("text", piece, [item.block], item.path, item.risk_index)
            return
        if self._words + size > MAX_WORDS:
            self.flush()
        self._texts.append(text)
        self._blocks.append(item.block)
        self._words += size


def build_chunks(inputs: Sequence[ChunkInput]) -> list[Chunk]:
    builder = _Builder()
    for item in inputs:
        builder.add(item)
    builder.flush()
    return builder.chunks
