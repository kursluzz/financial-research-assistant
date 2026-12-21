"""Retrieval evaluation: does search put the evidence for each question near the top?

Questions and their targets live in a TOML file (tests/eval/retrieval_questions.toml). Every
configuration answers every question; the metrics are:

- recall@k: the share of all targets found among the first k hits (micro-average);
- recall over all hits returned, which differs from recall@8 only with expansion;
- MRR: the mean over questions of 1 / the rank of the first hit that matches any target;
- examples: targets of the two example queries found in the top 8.

The configurations compare full text, vectors, their fusion, cross-reference expansion, and the
query instruction of the embedding model.
"""

import re
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

from fin_assist.embedding import Embedder
from fin_assist.retrieval.retrieve import retrieve
from fin_assist.retrieval.search import Hit, Mode, SearchSettings

TOP_K = 8


@dataclass(frozen=True)
class Anchor:
    section: str | None = None
    text: str | None = None
    table: str | None = None
    kind: str | None = None
    page: int | None = None

    def matches(self, hit: Hit) -> bool:
        title = (hit.table or {}).get("title") or ""
        return (
            (self.section is None or _contains(" > ".join(hit.section_path), self.section))
            and (self.text is None or _contains(hit.text, self.text))
            and (self.table is None or _contains(title, self.table))
            and (self.kind is None or hit.kind == self.kind)
            and (self.page is None or hit.pages.start == self.page)
        )


@dataclass(frozen=True)
class Target:
    name: str
    anchors: tuple[Anchor, ...]

    def rank(self, hits: Sequence[Hit]) -> int | None:
        """The 1-based rank of the first hit that matches, or None."""
        for position, hit in enumerate(hits, start=1):
            if any(anchor.matches(hit) for anchor in self.anchors):
                return position
        return None


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    targets: tuple[Target, ...]
    example: int | None = None


@dataclass(frozen=True)
class Config:
    name: str
    mode: Mode
    query_instruction: bool
    expand: bool


CONFIGS = (
    Config("fts", "fts", query_instruction=True, expand=False),
    Config("vector, no instruction", "vector", query_instruction=False, expand=False),
    Config("vector", "vector", query_instruction=True, expand=False),
    Config("hybrid, no instruction", "hybrid", query_instruction=False, expand=False),
    Config("hybrid", "hybrid", query_instruction=True, expand=False),
    Config("hybrid + expansion", "hybrid", query_instruction=True, expand=True),
)


@dataclass(frozen=True)
class Outcome:
    """One question under one configuration: the rank of each target, None if not returned."""

    question: Question
    ranks: tuple[int | None, ...]
    returned: int  # hits returned, expanded ones included

    def first(self) -> int | None:
        found = [rank for rank in self.ranks if rank is not None]
        return min(found) if found else None


@dataclass(frozen=True)
class Metrics:
    recall_at_5: float
    recall_at_8: float
    recall_returned: float
    mrr: float
    examples_found: int
    examples_total: int
    mean_returned: float


def load_questions(path: Path) -> list[Question]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    questions = [_question(item) for item in data["question"]]
    ids = [q.id for q in questions]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate question ids: {duplicates}")
    return questions


def evaluate(
    questions: Sequence[Question], search: Callable[[Question], Sequence[Hit]]
) -> list[Outcome]:
    outcomes: list[Outcome] = []
    for question in questions:
        hits = search(question)
        ranks = tuple(t.rank(hits) for t in question.targets)
        outcomes.append(Outcome(question, ranks, len(hits)))
    return outcomes


def metrics(outcomes: Sequence[Outcome]) -> Metrics:
    ranks = [rank for outcome in outcomes for rank in outcome.ranks]
    examples = [r for o in outcomes if o.question.example is not None for r in o.ranks]
    firsts = [outcome.first() for outcome in outcomes]
    return Metrics(
        recall_at_5=_recall(ranks, 5),
        recall_at_8=_recall(ranks, TOP_K),
        recall_returned=_recall(ranks, None),
        mrr=sum(1 / r for r in firsts if r is not None) / len(firsts) if firsts else 0.0,
        examples_found=sum(1 for r in examples if r is not None and r <= TOP_K),
        examples_total=len(examples),
        mean_returned=sum(o.returned for o in outcomes) / len(outcomes) if outcomes else 0.0,
    )


def report(results: Mapping[str, Sequence[Outcome]], *, header: str = "") -> str:
    """The results as Markdown: one row of metrics per configuration, then every target."""
    names = list(results)
    lines = [header] if header else []
    lines += [
        "| Configuration | recall@5 | recall@8 | recall, all returned | MRR "
        "| example targets in top 8 | hits returned (mean) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name in names:
        m = metrics(results[name])
        lines.append(
            f"| {name} | {m.recall_at_5:.2f} | {m.recall_at_8:.2f} | {m.recall_returned:.2f} "
            f"| {m.mrr:.2f} | {m.examples_found}/{m.examples_total} | {m.mean_returned:.1f} |"
        )
    lines += [
        "",
        "Rank of the first hit that matches each target; `-` means not returned. With expansion,",
        "ranks above 8 are chunks reached through a cross-reference.",
        "",
        "| Question | Target | " + " | ".join(names) + " |",
        "| --- | --- | " + " | ".join("---" for _ in names) + " |",
    ]
    first = results[names[0]]
    for index, outcome in enumerate(first):
        question = outcome.question
        label = question.id + (f" (example {question.example})" if question.example else "")
        for position, target in enumerate(question.targets):
            cells = [_cell(results[name][index].ranks[position]) for name in names]
            lines.append(f"| {label} | {target.name} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def _question(item: Mapping[str, Any]) -> Question:
    targets = tuple(
        Target(t["name"], tuple(Anchor(**anchor) for anchor in t["anchors"]))
        for t in item["targets"]
    )
    if not targets or any(not t.anchors for t in targets):
        raise ValueError(f"question {item['id']}: every target needs an anchor")
    return Question(item["id"], item["question"], targets, item.get("example"))


def _contains(haystack: str, needle: str) -> bool:
    return _normal(needle) in _normal(haystack)


def _normal(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _recall(ranks: Sequence[int | None], k: int | None) -> float:
    if not ranks:
        return 0.0
    found = sum(1 for r in ranks if r is not None and (k is None or r <= k))
    return found / len(ranks)


def _cell(rank: int | None) -> str:
    if rank is None:
        return "-"
    return f"**{rank}**" if rank > TOP_K else str(rank)


def run(
    connection: psycopg.Connection,
    embedders: Mapping[bool, Embedder],
    questions: Sequence[Question],
    configs: Sequence[Config] = CONFIGS,
) -> dict[str, list[Outcome]]:
    """Every configuration on the indexed filing. `embedders` maps "use the query instruction"
    to an embedder built that way."""
    settings = SearchSettings(top_k=TOP_K)
    results: dict[str, list[Outcome]] = {}
    for config in configs:
        embedder = embedders[config.query_instruction]

        def search(
            question: Question, config: Config = config, embedder: Embedder = embedder
        ) -> list[Hit]:
            return retrieve(
                connection,
                embedder,
                question.question,
                settings=settings,
                mode=config.mode,
                expand_references=config.expand,
            )

        results[config.name] = evaluate(questions, search)
    return results
