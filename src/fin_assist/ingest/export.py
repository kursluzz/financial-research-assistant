"""Write a parsed filing as JSON for inspection, and summarise it for the terminal."""

import dataclasses
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

from fin_assist.ingest.models import Filing


def _default(value: object) -> Any:
    if isinstance(value, Decimal):
        return str(value)  # exact; JSON numbers would go through float
    raise TypeError(f"cannot serialise {type(value).__name__}")


def to_json(item: Any) -> str:
    return json.dumps(dataclasses.asdict(item), default=_default, ensure_ascii=False)


def write_chunks(filing: Filing, path: Path) -> None:
    with path.open("w", encoding="utf-8") as out:
        for chunk in filing.chunks:
            out.write(to_json(chunk) + "\n")


def write_tables(filing: Filing, path: Path) -> None:
    with path.open("w", encoding="utf-8") as out:
        for table in filing.tables:
            out.write(to_json(table) + "\n")


def summary(filing: Filing) -> str:
    risks = Counter(r.kind for r in filing.risks)
    pages = [c.pages.start for c in filing.chunks if c.pages.start is not None]
    lines = [
        f"{filing.source_name}  sha256 {filing.sha256[:16]}...",
        f"sections {len(filing.sections)}, tables {len(filing.tables)}, "
        f"XBRL facts {len(filing.facts)}, chunks {len(filing.chunks)}",
        f"risk factors {risks['risk']}, categories {risks['category']}, "
        f"unclassified {risks['unclassified']}",
        f"printed pages {min(pages) if pages else '-'}-{max(pages) if pages else '-'}",
        f"diagnostics {len(filing.diagnostics)}",
        *(f"  - {d}" for d in filing.diagnostics),
    ]
    return "\n".join(lines)
