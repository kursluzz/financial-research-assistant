import pytest

from fin_assist.retrieval.fusion import rrf


def test_an_item_in_both_lists_beats_items_in_one() -> None:
    fused = rrf([["a", "b", "c"], ["c", "d"]], k=60)
    assert [item for item, _ in fused] == ["c", "a", "b", "d"]
    assert dict(fused)["c"] == pytest.approx(1 / 63 + 1 / 61)


def test_scores_depend_on_rank_only() -> None:
    assert rrf([["x"]], k=60) == [("x", 1 / 61)]
    assert rrf([["x"]], k=0) == [("x", 1.0)]


def test_ties_keep_first_appearance_order() -> None:
    assert [item for item, _ in rrf([["a", "b"], ["b", "a"]])] == ["a", "b"]


def test_empty_lists_give_nothing() -> None:
    assert rrf([[], []]) == []
    assert rrf([]) == []
