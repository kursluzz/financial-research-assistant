"""Our own document model. Nothing here depends on the parser library.

The adapter turns the parser's output into the `Raw*` types; the rest of the ingestion pipeline
turns those into `Filing`. Every number that can be used in a calculation is a `Decimal`.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

# --- What the adapter produces -------------------------------------------------------------

RawKind = Literal["text", "heading", "table", "marker"]


@dataclass(frozen=True)
class RawCell:
    text: str
    colspan: int = 1
    fact_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class RawTable:
    header_rows: tuple[tuple[RawCell, ...], ...]
    rows: tuple[tuple[RawCell, ...], ...]


@dataclass(frozen=True)
class RawBlock:
    """One leaf of the parsed document, in document order."""

    walk_index: int
    kind: RawKind
    text: str
    bold: bool = False
    italic: bool = False
    table: RawTable | None = None
    marker: int | None = None  # the page-end marker number, for kind == "marker"


@dataclass(frozen=True)
class RawSection:
    """A Part/Item section as the parser detected it; located in the block stream by its text."""

    key: str  # e.g. "part_i_item_1a"
    part: str  # e.g. "I"
    item: str  # e.g. "1A"
    text: str


@dataclass(frozen=True)
class XbrlFact:
    """An inline XBRL fact with its attributes as filed.

    `value` already has `ixbrl_scale` applied (45765000000 for "45,765" with scale 6).
    `dimensions` keeps every axis; selecting facts is the caller's job.
    """

    id: str
    concept: str
    value: Decimal | None  # None for non-numeric facts
    text_value: str  # the value as a string, for non-numeric facts too
    unit: str | None
    decimals: str | None
    ixbrl_scale: int | None
    sign: str | None
    period_start: str | None
    period_end: str | None
    instant: str | None
    dimensions: dict[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True)
class RawFiling:
    blocks: tuple[RawBlock, ...]
    sections: tuple[RawSection, ...]
    facts: tuple[XbrlFact, ...]


# --- The normalized filing -----------------------------------------------------------------


@dataclass(frozen=True)
class PageSpan:
    """Printed page numbers. None means the page is unknown (cover, table of contents)."""

    start: int | None
    end: int | None

    @staticmethod
    def of(pages: list[int | None]) -> "PageSpan":
        known = [p for p in pages if p is not None]
        return PageSpan(min(known), max(known)) if known else PageSpan(None, None)


BlockKind = Literal["text", "heading", "table"]
BlockRole = Literal["body", "footer", "heading", "subheading"]


@dataclass(frozen=True)
class Block:
    id: str  # "b00042": stable for the same file and parser version
    kind: BlockKind
    text: str
    section_id: str | None
    bold: bool
    italic: bool
    role: BlockRole
    pages: PageSpan
    walk_index: int
    text_sha1: str
    table_id: str | None = None


RiskKind = Literal["risk", "category", "unclassified"]


@dataclass(frozen=True)
class RiskItem:
    index: int
    kind: RiskKind
    text: str
    block_id: str
    pages: PageSpan
    reasons: tuple[str, ...]
    category: str | None = None  # for risks: the category heading above them


@dataclass(frozen=True)
class HeaderCell:
    text: str
    colspan: int


@dataclass(frozen=True)
class Column:
    key: str
    header_path: tuple[str, ...]


@dataclass(frozen=True)
class Cell:
    """One value of a table.

    `value` is the number as displayed; `normalized_value` is `value * display_multiplier`.
    Example: raw "$ 45,765", value 45765, display_multiplier 1000000, normalized 45765000000.
    """

    col: str
    raw: str
    value: Decimal | None
    display_multiplier: Decimal | None
    normalized_value: Decimal | None
    unit: str | None
    xbrl_fact_ids: tuple[str, ...]


@dataclass(frozen=True)
class Row:
    label: str
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class Table:
    id: str
    title: str | None
    section_id: str | None
    pages: PageSpan
    header_rows: tuple[tuple[HeaderCell, ...], ...]  # as filed, with colspan
    columns: tuple[Column, ...]
    rows: tuple[Row, ...]
    block_id: str
    units_note: str | None = None  # e.g. "(In millions, except per-share amounts)"
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True)
class Section:
    id: str  # the parser's key, e.g. "part_i_item_1a"
    part: str
    item: str
    title: str
    pages: PageSpan
    first_block: int  # index into Filing.blocks
    last_block: int


@dataclass(frozen=True)
class CrossRef:
    raw: str
    kind: Literal["note", "item"]
    target: str  # "Note 8" or "part_ii_item_8"
    section_id: str | None  # the section that holds the target, if resolved
    block_id: str | None  # the heading block of the target note, if resolved


@dataclass(frozen=True)
class Chunk:
    id: str
    kind: Literal["text", "table"]
    text: str
    embed_text: str  # section path + text: what the embedding model sees
    section_id: str | None
    section_path: tuple[str, ...]
    pages: PageSpan
    block_ids: tuple[str, ...]
    risk_index: int | None = None
    table_id: str | None = None
    xrefs: tuple[CrossRef, ...] = ()


@dataclass(frozen=True)
class Filing:
    source_name: str
    sha256: str
    blocks: tuple[Block, ...]
    sections: tuple[Section, ...]
    risks: tuple[RiskItem, ...]
    tables: tuple[Table, ...]
    facts: tuple[XbrlFact, ...]
    chunks: tuple[Chunk, ...]
    diagnostics: tuple[str, ...] = ()
