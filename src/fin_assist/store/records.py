"""Read single records of an indexed filing: a table, an XBRL fact, the sections of an Item."""

from collections.abc import Sequence
from typing import Any

import psycopg

from fin_assist.ingest.models import XbrlFact


def load_table(
    connection: psycopg.Connection, filing_id: int, table_id: str
) -> dict[str, Any] | None:
    """The stored table JSON, as `fin-assist parse --tables` writes it; None if there is none."""
    row = connection.execute(
        "SELECT data FROM doc_tables WHERE filing_id = %s AND id = %s", (filing_id, table_id)
    ).fetchone()
    return row[0] if row is not None else None


def load_fact(connection: psycopg.Connection, filing_id: int, fact_id: str) -> XbrlFact | None:
    """The XBRL fact with this id in the filing; None if there is none."""
    row = connection.execute(
        """
        SELECT id, concept, value, text_value, unit, decimals, ixbrl_scale, sign,
               period_start, period_end, instant, dimensions
        FROM xbrl_facts WHERE filing_id = %s AND id = %s
        """,
        (filing_id, fact_id),
    ).fetchone()
    if row is None:
        return None
    return XbrlFact(
        id=row[0],
        concept=row[1],
        value=row[2],
        text_value=row[3],
        unit=row[4],
        decimals=row[5],
        ixbrl_scale=row[6],
        sign=row[7],
        period_start=row[8].isoformat() if row[8] is not None else None,
        period_end=row[9].isoformat() if row[9] is not None else None,
        instant=row[10].isoformat() if row[10] is not None else None,
        dimensions=row[11],
    )


def item_sections(
    connection: psycopg.Connection, filing_id: int, items: Sequence[str]
) -> dict[str, str | None]:
    """The section id of each Item ("1A", "Item 7"); None for an Item the filing does not have."""
    rows = connection.execute(
        "SELECT upper(item), id FROM sections WHERE filing_id = %s", (filing_id,)
    ).fetchall()
    by_item: dict[str, str] = {row[0]: row[1] for row in rows}
    return {item: by_item.get(normalize_item(item)) for item in items}


def known_items(connection: psycopg.Connection, filing_id: int) -> list[str]:
    """The Items of the filing in order, e.g. ["1", "1A", ..., "16"]."""
    rows = connection.execute(
        "SELECT item FROM sections WHERE filing_id = %s ORDER BY page_start NULLS LAST, id",
        (filing_id,),
    ).fetchall()
    return [row[0] for row in rows]


def normalize_item(item: str) -> str:
    """ "Item 1A", "item 1a." and "1A" all name Item 1A."""
    return item.strip().upper().removeprefix("ITEM").strip().rstrip(".")
