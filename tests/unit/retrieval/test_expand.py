from collections.abc import Sequence

from fin_assist.ingest.models import CrossRef, PageSpan
from fin_assist.retrieval.expand import Scope, expand
from fin_assist.retrieval.search import Hit, Via

NOTE_8 = CrossRef("Note 8", "note", "Note 8", "part_ii_item_8", "b00672")
ITEM_8 = CrossRef("Part II, Item 8", "item", "part_ii_item_8", "part_ii_item_8", None)
ITEM_7 = CrossRef("Part II, Item 7", "item", "part_ii_item_7", "part_ii_item_7", None)
UNRESOLVED = CrossRef("Note 99", "note", "Note 99", None, None)


def hit(chunk_id: str, *xrefs: CrossRef) -> Hit:
    return Hit(
        chunk_id,
        "text",
        "text",
        "s",
        ("Part I",),
        PageSpan(1, 1),
        None,
        None,
        None,
        xrefs,
        1,
        1,
        0.1,
    )


SCOPES = {
    "Note 8": Scope(path_prefix=("Part II", "Item 8", "Note 8 – Income Taxes")),
    "Part II, Item 8": Scope(section_ids=("part_ii_item_8",)),
    "Part II, Item 7": Scope(section_ids=("part_ii_item_7",)),
}


class Index:
    """Scope -> ranked chunks; records every scope searched."""

    def __init__(self, results: dict[Scope, Sequence[Hit]]) -> None:
        self.results = results
        self.searched: list[Scope] = []

    def scope_of(self, xref: CrossRef) -> Scope | None:
        return SCOPES.get(xref.raw)

    def search_in(self, scope: Scope) -> Sequence[Hit]:
        self.searched.append(scope)
        return self.results.get(scope, [])


def test_overlapping_scopes_add_a_chunk_once_with_every_reference_in_via() -> None:
    index = Index(
        {
            SCOPES["Note 8"]: [hit("n1"), hit("n2")],
            SCOPES["Part II, Item 8"]: [hit("n1"), hit("i1")],
        }
    )
    result = expand([hit("a", NOTE_8, ITEM_8)], index.scope_of, index.search_in)
    assert [h.chunk_id for h in result] == ["a", "n1", "n2", "i1"]
    n1 = result[1]
    assert n1.via == (Via("a", "Note 8"), Via("a", "Part II, Item 8"))
    assert result[2].via == (Via("a", "Note 8"),)


def test_an_original_hit_is_never_added_again_and_gets_no_via() -> None:
    index = Index({SCOPES["Note 8"]: [hit("b"), hit("n1"), hit("n2")]})
    result = expand([hit("a", NOTE_8), hit("b")], index.scope_of, index.search_in)
    assert [h.chunk_id for h in result] == ["a", "b", "n1", "n2"]  # b skipped, the next two
    assert result[1].via == ()


def test_at_most_two_per_reference_and_four_in_all_in_rank_order() -> None:
    index = Index(
        {
            SCOPES["Note 8"]: [hit("n1"), hit("n2"), hit("n3")],
            SCOPES["Part II, Item 8"]: [hit("i1"), hit("i2"), hit("i3")],
            SCOPES["Part II, Item 7"]: [hit("m1"), hit("m2")],
        }
    )
    result = expand([hit("a", NOTE_8, ITEM_8), hit("b", ITEM_7)], index.scope_of, index.search_in)
    assert [h.chunk_id for h in result] == ["a", "b", "n1", "n2", "i1", "i2"]


def test_the_cap_still_records_a_second_reference_to_an_added_chunk() -> None:
    index = Index(
        {
            SCOPES["Note 8"]: [hit("n1"), hit("n2")],
            SCOPES["Part II, Item 8"]: [hit("i1"), hit("i2")],
            SCOPES["Part II, Item 7"]: [hit("n1"), hit("m1")],
        }
    )
    result = expand([hit("a", NOTE_8, ITEM_8), hit("b", ITEM_7)], index.scope_of, index.search_in)
    assert [h.chunk_id for h in result] == ["a", "b", "n1", "n2", "i1", "i2"]  # m1 over the cap
    assert result[2].via == (Via("a", "Note 8"), Via("b", "Part II, Item 7"))


def test_expanded_chunks_are_not_expanded_and_unresolved_references_are_skipped() -> None:
    index = Index({SCOPES["Note 8"]: [hit("n1", ITEM_7)]})
    result = expand([hit("a", NOTE_8, UNRESOLVED)], index.scope_of, index.search_in)
    assert [h.chunk_id for h in result] == ["a", "n1"]
    assert index.searched == [SCOPES["Note 8"]]  # n1's reference to Item 7 was not followed


def test_hits_without_references_come_back_unchanged() -> None:
    hits = [hit("a"), hit("b")]
    assert expand(hits, lambda _: None, lambda _: []) == hits
