"""From a filing's HTML to a `Filing`: pages, sections, risks, tables, facts and chunks.

HTML -> page markers (in a copy) -> parser adapter -> pages -> sections and roles -> risks
     -> tables -> cross-references -> chunks
The source file is read, hashed and never modified.
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from fin_assist.ingest.chunking import WORDS, ChunkInput, SizeLimit, build_chunks
from fin_assist.ingest.edgar_adapter import EdgarToolsParser, FilingParser
from fin_assist.ingest.models import (
    Block,
    BlockRole,
    Chunk,
    Filing,
    PageSpan,
    RawBlock,
    RawFiling,
    RiskItem,
    Section,
    Table,
)
from fin_assist.ingest.pages import PageLayout, assign_pages, insert_page_markers
from fin_assist.ingest.structure import (
    body_style,
    classify_risks,
    is_emphasised,
    locate_sections,
    normalise,
)
from fin_assist.ingest.tables import normalize_table
from fin_assist.ingest.xrefs import NoteHeading, find_note_heading, find_references

RISK_SECTION = "part_i_item_1a"
FINANCIAL_STATEMENTS = "part_ii_item_8"
_SUBHEADING_WORDS = 12
_TITLE_WORDS = 25
_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
# The auditor's report follows the last Note in Item 8; its heading is the standard one of the
# PCAOB form, and it starts a new top-level part rather than a subsection of that Note.
_AUDITOR_REPORT_RE = re.compile(r"Report of Independent Registered Public Accounting Firm$", re.I)
# A line that only states the table's units, such as "(In millions, except per-share amounts)".
# It is the table's units note, not its title.
_UNITS_NOTE_RE = re.compile(
    r"^\((?:dollars )?in (?:thousands|millions|billions)\b.*\)$", re.IGNORECASE
)


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _block_id(walk_index: int) -> str:
    return f"b{walk_index:05d}"


@dataclass
class _Located:
    section: Section
    title_block: int | None  # walk index of the Item heading block


def _sections(raw: RawFiling, layout: PageLayout) -> tuple[list[_Located], list[str]]:
    starts = locate_sections(raw.blocks, raw.sections)
    diagnostics = [
        f"section {s.key} not found in the document" for s in raw.sections if s.key not in starts
    ]
    ordered = [s for s in raw.sections if s.key in starts]
    located: list[_Located] = []
    for position, section in enumerate(ordered):
        first = starts[section.key]
        last = (
            starts[ordered[position + 1].key] - 1
            if position + 1 < len(ordered)
            else len(raw.blocks) - 1
        )
        title_line = normalise(section.text.strip().splitlines()[0]) if section.text.strip() else ""
        # The section starts at its heading block when the block repeats the title line.
        opening = raw.blocks[first]
        heading_key = _key(opening.text)
        title_block = (
            opening.walk_index if heading_key and _key(title_line).startswith(heading_key) else None
        )
        pages = PageSpan.of([layout.page_of(b.walk_index) for b in raw.blocks[first : last + 1]])
        located.append(
            _Located(
                Section(section.key, section.part, section.item, title_line, pages, first, last),
                title_block,
            )
        )
    return located, diagnostics


def _section_of(position: int, located: Sequence[_Located]) -> _Located | None:
    for item in located:
        if item.section.first_block <= position <= item.section.last_block:
            return item
    return None


def _roles(raw: RawFiling, layout: PageLayout, located: Sequence[_Located]) -> dict[int, BlockRole]:
    roles: dict[int, BlockRole] = {}
    for item in located:
        members = raw.blocks[item.section.first_block : item.section.last_block + 1]
        body = body_style([b for b in members if b.kind == "text"])
        for block in members:
            index = block.walk_index
            if index in layout.footer_indexes:
                roles[index] = "footer"
            elif index == item.title_block:
                roles[index] = "heading"
            elif block.kind in ("text", "heading") and _is_subheading(block, body):
                roles[index] = "subheading"
            else:
                roles[index] = "body"
    for block in raw.blocks:
        if block.walk_index not in roles:
            roles[block.walk_index] = (
                "footer" if block.walk_index in layout.footer_indexes else "body"
            )
    return roles


def _is_subheading(block: RawBlock, body: tuple[bool, bool]) -> bool:
    text = normalise(block.text)
    words = len(text.split())
    if not text or words > _SUBHEADING_WORDS:
        return False
    if find_note_heading(text) is not None:
        return True
    return (block.kind == "heading" or is_emphasised(block, body)) and not text.endswith(".")


def _blocks(
    raw: RawFiling, layout: PageLayout, roles: dict[int, BlockRole], located: Sequence[_Located]
) -> list[Block]:
    blocks: list[Block] = []
    for position, block in enumerate(raw.blocks):
        kind = block.kind
        if kind == "marker":
            continue
        item = _section_of(position, located)
        page = layout.page_of(block.walk_index)
        blocks.append(
            Block(
                id=_block_id(block.walk_index),
                kind=kind,
                text=block.text,
                section_id=item.section.id if item else None,
                bold=block.bold,
                italic=block.italic,
                role=roles[block.walk_index],
                pages=PageSpan(page, page),
                walk_index=block.walk_index,
                text_sha1=hashlib.sha1(block.text.encode()).hexdigest(),
                table_id=f"t{block.walk_index:05d}" if block.kind == "table" else None,
            )
        )
    return blocks


def _risks(
    raw: RawFiling, layout: PageLayout, roles: dict[int, BlockRole], located: Sequence[_Located]
) -> list[RiskItem]:
    item = next((i for i in located if i.section.id == RISK_SECTION), None)
    if item is None:
        return []
    content = [
        b
        for b in raw.blocks[item.section.first_block : item.section.last_block + 1]
        if b.kind != "marker" and roles[b.walk_index] in ("body", "subheading")
    ]
    risks = classify_risks(content)
    by_id = {_block_id(b.walk_index): b for b in content}
    return [
        RiskItem(
            r.index,
            r.kind,
            r.text,
            r.block_id,
            PageSpan.of([layout.page_of(by_id[r.block_id].walk_index)]),
            r.reasons,
            r.category,
        )
        for r in risks
    ]


def _text_blocks(candidates: Sequence[Block], section_id: str | None) -> list[Block]:
    """The blocks of text in a section that can introduce a table."""
    return [
        b
        for b in candidates
        if b.section_id == section_id
        and b.kind != "table"
        and b.role in ("body", "subheading")
        and normalise(b.text)
    ]


def _caption(line: str) -> str:
    """The part of a line that can title a table: for a paragraph that ends by introducing the
    table ("... are as follows (in millions):"), its last sentence; a units note gives none."""
    if _UNITS_NOTE_RE.match(line):
        return ""
    if line.endswith(":"):
        return _SENTENCE_END_RE.split(line)[-1]
    return line


def _tables(raw: RawFiling, blocks: Sequence[Block]) -> list[Table]:
    facts = {fact.id: fact for fact in raw.facts}
    tables: list[Table] = []
    for position, block in enumerate(blocks):
        source = next(b for b in raw.blocks if b.walk_index == block.walk_index)
        if source.table is None:
            continue
        window = blocks[max(0, position - 6) : position]
        text_of = partial(_text_blocks, section_id=block.section_id)
        # Text between an earlier table and this one introduces this table, and what is above
        # the earlier table belongs to that one. Tables with no text between them (one table
        # split by years, a table continued on the next page) share the text above the first.
        last_table = max((n for n, b in enumerate(window) if b.kind == "table"), default=-1)
        before = text_of(window[last_table + 1 :]) or text_of(window)
        lines = [normalise(b.text) for b in reversed(before)]
        units_note = next((line for line in lines if _UNITS_NOTE_RE.match(line)), None)
        captions = [caption for caption in (_caption(line) for line in lines) if caption]
        # A short line (a heading, a one-line lead-in) first; else a longer lead-in.
        title = next((c for c in captions if len(c.split()) <= _TITLE_WORDS), None) or next(
            (c for c in captions if c.endswith(":")), None
        )
        header_text = " ".join(c.text for row in source.table.header_rows for c in row)
        context = " ".join([*(normalise(b.text) for b in before[-3:]), header_text])
        tables.append(
            normalize_table(
                source.table,
                table_id=block.table_id or "",
                title=title,
                context=context,
                facts=facts,
                section_id=block.section_id,
                block_id=block.id,
                pages=block.pages,
                units_note=units_note,
            )
        )
    return tables


def _chunk_inputs(
    blocks: Sequence[Block],
    located: Sequence[_Located],
    risks: Sequence[RiskItem],
    tables: Sequence[Table],
) -> list[ChunkInput]:
    titles = {item.section.id: item.section for item in located}
    risk_by_block = {r.block_id: r for r in risks}
    table_by_id = {t.id: t for t in tables}
    inputs: list[ChunkInput] = []
    section_id: str | None = "?"
    level1: str | None = None
    level2: str | None = None
    risk_index: int | None = None
    for block in blocks:
        if block.section_id != section_id:
            section_id, level1, level2, risk_index = block.section_id, None, None, None
        if block.role in ("footer", "heading"):
            continue
        risk = risk_by_block.get(block.id)
        if risk is not None and risk.kind == "category":
            level1, level2, risk_index = risk.text, None, None
            continue
        if risk is not None and risk.kind == "risk":
            level2, risk_index = risk.text, risk.index
            continue
        if block.role == "subheading" and risk is None:
            text = normalise(block.text)
            if (
                find_note_heading(text) is not None
                or _AUDITOR_REPORT_RE.match(text)
                or (block.section_id != RISK_SECTION and level1 is None)
            ):
                level1, level2 = text, None
            else:
                level2 = text
            continue
        section = titles.get(block.section_id or "")
        path = (
            (f"Part {section.part}", section.title)
            if section is not None
            else ("Cover and contents",)
        )
        path = (*path, *(p for p in (level1, level2) if p))
        table = table_by_id.get(block.table_id or "")
        inputs.append(ChunkInput(block, path, risk_index, table))
    return inputs


def _with_xrefs(
    chunks: Sequence[Chunk], blocks: Sequence[Block], located: Sequence[_Located]
) -> list[Chunk]:
    sections = {item.section.id: (item.section.part, item.section.item) for item in located}
    notes: dict[int, NoteHeading] = {}
    for block in blocks:
        number = find_note_heading(block.text)
        if number is not None and block.section_id == FINANCIAL_STATEMENTS and number not in notes:
            notes[number] = NoteHeading(block.id, block.section_id)
    result: list[Chunk] = []
    for chunk in chunks:
        refs = tuple(find_references(chunk.text, sections, notes)) if chunk.kind == "text" else ()
        result.append(
            Chunk(
                chunk.id,
                chunk.kind,
                chunk.text,
                chunk.embed_text,
                chunk.section_id,
                chunk.section_path,
                chunk.pages,
                chunk.block_ids,
                chunk.risk_index,
                chunk.table_id,
                refs,
            )
        )
    return result


def build_filing(
    html: str,
    *,
    source_name: str,
    sha256: str,
    parser: FilingParser,
    size: SizeLimit = WORDS,
) -> Filing:
    raw = parser.parse(insert_page_markers(html))
    layout = assign_pages(raw.blocks)
    located, diagnostics = _sections(raw, layout)
    roles = _roles(raw, layout, located)
    blocks = _blocks(raw, layout, roles, located)
    risks = _risks(raw, layout, roles, located)
    tables = _tables(raw, blocks)
    chunks = _with_xrefs(
        build_chunks(_chunk_inputs(blocks, located, risks, tables), size), blocks, located
    )
    diagnostics += list(layout.diagnostics)
    diagnostics += [
        f"risk block {r.block_id} unclassified: {', '.join(r.reasons)}"
        for r in risks
        if r.kind == "unclassified"
    ]
    diagnostics += [f"table {t.id}: {d}" for t in tables for d in t.diagnostics]
    return Filing(
        source_name=source_name,
        sha256=sha256,
        blocks=tuple(blocks),
        sections=tuple(item.section for item in located),
        risks=tuple(risks),
        tables=tuple(tables),
        facts=raw.facts,
        chunks=tuple(chunks),
        diagnostics=tuple(diagnostics),
    )


def ingest(path: Path, parser: FilingParser | None = None, size: SizeLimit = WORDS) -> Filing:
    """Parse the filing at `path`. The file is only read. `size` limits text chunks."""
    data = path.read_bytes()
    return build_filing(
        data.decode("utf-8"),
        source_name=path.name,
        sha256=hashlib.sha256(data).hexdigest(),
        parser=parser or EdgarToolsParser(),
        size=size,
    )
