"""Reciprocal rank fusion: merge ranked lists by rank, not by their incomparable scores."""

from collections.abc import Sequence


def rrf(rankings: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fused (id, score), best first. An id scores 1 / (k + rank) in every list that has it.

    Ties keep the order in which the ids first appear across the lists, so the result is
    deterministic.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    order = {item: position for position, item in enumerate(scores)}
    return sorted(scores.items(), key=lambda pair: (-pair[1], order[pair[0]]))
