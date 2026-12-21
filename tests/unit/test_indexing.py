from decimal import Decimal

from fin_assist.indexing import embedding_input, table_description
from fin_assist.ingest.models import Cell, Chunk, Column, PageSpan, Row, Table

PATH = ("Part II", "Item 8. Financial Statements and Supplementary Data")
PAGE = PageSpan(32, 32)
TABLE = Table(
    "t1",
    "CONSOLIDATED STATEMENTS OF OPERATIONS",
    "part_ii_item_8",
    PAGE,
    (),
    (Column("c3", ("Years Ended", "September 26, 2026")),),
    (
        Row(
            "Research and development",
            (
                Cell(
                    "c3",
                    "45,765",
                    Decimal(45765),
                    Decimal(1000000),
                    Decimal(45765000000),
                    "USD",
                    ("f-91",),
                ),
            ),
        ),
    ),
    "b1",
    units_note="(In millions)",
)


def chunk(table_id: str | None) -> Chunk:
    return Chunk(
        "c1",
        "table" if table_id else "text",
        "text",
        "path\n\ntext",
        "part_ii_item_8",
        PATH,
        PAGE,
        ("b1",),
        table_id=table_id,
    )


def test_a_table_is_embedded_as_a_description_without_its_values() -> None:
    text = table_description(chunk("t1"), TABLE)
    assert text.splitlines() == [
        "Part II > Item 8. Financial Statements and Supplementary Data",
        "CONSOLIDATED STATEMENTS OF OPERATIONS",
        "(In millions)",
        "Columns: Years Ended September 26, 2026",
        "Rows: Research and development",
    ]
    assert "45,765" not in text


def test_a_text_chunk_is_embedded_as_its_embed_text() -> None:
    assert embedding_input(chunk(None), {}) == "path\n\ntext"
    assert embedding_input(chunk("t1"), {"t1": TABLE}).startswith("Part II >")
