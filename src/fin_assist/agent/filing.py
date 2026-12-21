"""The indexed filing as the agent's tools see it: search, and single tables and facts.

`FilingIndex` is what the tools need; `PostgresFiling` answers it from the M2 index, through the
same retrieval as `fin-assist search`. Tests give the tools a fake instead.
"""

from collections.abc import Sequence
from typing import Any, Literal, Protocol

import psycopg

from fin_assist.embedding import Embedder
from fin_assist.errors import FinAssistError
from fin_assist.ingest.models import XbrlFact
from fin_assist.retrieval.retrieve import retrieve
from fin_assist.retrieval.search import Filters, Hit, SearchSettings, resolve_filing
from fin_assist.store.records import item_sections, known_items, load_fact, load_table

Kind = Literal["text", "table"]


class ToolInputError(FinAssistError):
    """A tool was called with input it cannot use; the message tells the model what to change."""


class FilingIndex(Protocol):
    def search(
        self, query: str, *, items: Sequence[str] = (), kind: Kind | None = None
    ) -> list[Hit]:
        """The best passages and tables for the query, optionally only in some Items."""
        ...

    def table(self, table_id: str) -> dict[str, Any] | None:
        """The stored table JSON; None if the filing has no such table."""
        ...

    def fact(self, fact_id: str) -> XbrlFact | None:
        """The XBRL fact; None if the filing has no such fact."""
        ...


class PostgresFiling:
    """One indexed filing in Postgres. Raises `SearchError` if no filing is indexed."""

    def __init__(
        self,
        connection: psycopg.Connection,
        embedder: Embedder,
        settings: SearchSettings,
        filing_id: int | None = None,
    ) -> None:
        self.connection = connection
        self.embedder = embedder
        self.settings = settings
        self.filing_id = resolve_filing(connection, embedder.model, filing_id)

    def search(
        self, query: str, *, items: Sequence[str] = (), kind: Kind | None = None
    ) -> list[Hit]:
        sections = item_sections(self.connection, self.filing_id, items)
        unknown = [item for item, section in sections.items() if section is None]
        if unknown:
            valid = ", ".join(known_items(self.connection, self.filing_id))
            raise ToolInputError(f"the filing has no Item {', '.join(unknown)}; Items: {valid}")
        filters = Filters(
            section_ids=tuple(s for s in sections.values() if s is not None), kind=kind
        )
        return retrieve(
            self.connection,
            self.embedder,
            query,
            filing_id=self.filing_id,
            filters=filters,
            settings=self.settings,
        )

    def table(self, table_id: str) -> dict[str, Any] | None:
        return load_table(self.connection, self.filing_id, table_id)

    def fact(self, fact_id: str) -> XbrlFact | None:
        return load_fact(self.connection, self.filing_id, fact_id)
