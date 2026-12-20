"""Builders for synthetic raw blocks, shared by the ingestion unit tests."""

from fin_assist.ingest.models import RawBlock, RawCell, RawTable


class Stream:
    """Collects raw blocks in document order with increasing walk indexes."""

    def __init__(self) -> None:
        self.blocks: list[RawBlock] = []
        self._markers = 0

    def text(self, text: str, *, bold: bool = False, italic: bool = False) -> "Stream":
        self.blocks.append(RawBlock(len(self.blocks), "text", text, bold=bold, italic=italic))
        return self

    def heading(self, text: str) -> "Stream":
        self.blocks.append(RawBlock(len(self.blocks), "heading", text, bold=True))
        return self

    def table(self, header_rows: list[list[RawCell]], rows: list[list[RawCell]]) -> "Stream":
        table = RawTable(tuple(tuple(r) for r in header_rows), tuple(tuple(r) for r in rows))
        self.blocks.append(RawBlock(len(self.blocks), "table", "", table=table))
        return self

    def page_end(self) -> "Stream":
        self._markers += 1
        marker = f"@@PAGEEND {self._markers}@@"
        self.blocks.append(RawBlock(len(self.blocks), "marker", marker, marker=self._markers))
        return self

    def page(self, *texts: str, footer: str | None = None) -> "Stream":
        for text in texts:
            self.text(text)
        if footer is not None:
            self.text(footer)
        return self.page_end()
