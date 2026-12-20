"""Cross-reference expansion: follow the references of the top hits one level.

A hit that says "see Note 8" or "Part II, Item 7" brings in the most relevant chunks of that
scope for the same question. Rules:
- only the original hits are expanded, never a chunk reached by expansion, so there are no
  cycles and no chains;
- each reference adds at most `per_reference` chunks: the best of its scope that are not
  original hits;
- a chunk is added once; if several references reach it, its `via` lists each of them;
- at most `cap` chunks are added in all, taken in the order of the original hits' rank.
"""

import dataclasses
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from fin_assist.ingest.models import CrossRef
from fin_assist.retrieval.search import Hit, Via

PER_REFERENCE = 2
CAP = 4


@dataclass(frozen=True)
class Scope:
    """Where a reference points: whole sections, or the chunks under a section path prefix."""

    section_ids: tuple[str, ...] = ()
    path_prefix: tuple[str, ...] = ()


def expand(
    hits: Sequence[Hit],
    scope_of: Callable[[CrossRef], Scope | None],
    search_in: Callable[[Scope], Sequence[Hit]],
    *,
    per_reference: int = PER_REFERENCE,
    cap: int = CAP,
) -> list[Hit]:
    """The hits, followed by the chunks their references lead to."""
    originals = {hit.chunk_id for hit in hits}
    added: dict[str, Hit] = {}
    for hit in hits:
        for xref in hit.xrefs:
            scope = scope_of(xref)
            if scope is None:
                continue
            via = Via(hit.chunk_id, xref.raw)
            found = [f for f in search_in(scope) if f.chunk_id not in originals][:per_reference]
            for chunk in found:
                if chunk.chunk_id in added:
                    known = added[chunk.chunk_id]
                    if via not in known.via:
                        added[chunk.chunk_id] = dataclasses.replace(known, via=(*known.via, via))
                elif len(added) < cap:
                    added[chunk.chunk_id] = dataclasses.replace(chunk, via=(via,))
    return [*hits, *added.values()]
