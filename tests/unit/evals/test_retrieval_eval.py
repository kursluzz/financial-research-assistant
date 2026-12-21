from pathlib import Path

import pytest

from fin_assist.evals.retrieval import (
    Anchor,
    Outcome,
    Question,
    Target,
    evaluate,
    load_questions,
    metrics,
    report,
)
from fin_assist.ingest.models import PageSpan
from fin_assist.retrieval.search import Hit

QUESTIONS = Path(__file__).parents[2] / "eval" / "retrieval_questions.toml"


def hit(
    chunk_id: str = "c1",
    *,
    text: str = "",
    path: tuple[str, ...] = ("Part II", "Item 7. MD&A", "Gross Margin"),
    kind: str = "text",
    page: int | None = 27,
    title: str | None = None,
) -> Hit:
    table = {"id": "t1", "title": title} if kind == "table" else None
    return Hit(
        chunk_id, kind, text, "s", path, PageSpan(page, page), None, None, table, (), 1, 1, 0.1
    )


def test_an_anchor_matches_only_when_every_given_field_matches() -> None:
    table = hit(
        kind="table",
        text="| Total gross margin  percentage | 48.8 % |",
        title="Products and Services gross margin",
    )
    assert Anchor(section="item 7. md&a > gross", text="GROSS MARGIN PERCENTAGE").matches(table)
    assert Anchor(table="services gross margin", kind="table", page=27).matches(table)
    assert not Anchor(table="services gross margin", page=28).matches(table)
    assert not Anchor(kind="text").matches(table)
    assert not Anchor(table="gross margin").matches(hit(text="gross margin"))  # no table


def test_a_target_ranks_at_the_first_hit_matching_any_anchor() -> None:
    target = Target("t", (Anchor(text="alpha"), Anchor(text="beta")))
    hits = [hit("a", text="x"), hit("b", text="Beta"), hit("c", text="alpha")]
    assert target.rank(hits) == 2
    assert Target("t", (Anchor(text="gamma"),)).rank(hits) is None


def question(qid: str, *texts: str, example: int | None = None) -> Question:
    return Question(qid, qid, tuple(Target(t, (Anchor(text=t),)) for t in texts), example)


def test_metrics_count_every_target_and_the_first_hit_per_question() -> None:
    outcomes = [
        Outcome(question("q1", "a", "b", example=1), (1, 9), 12),
        Outcome(question("q2", "c"), (6,), 8),
        Outcome(question("q3", "d"), (None,), 8),
    ]
    m = metrics(outcomes)
    assert m.recall_at_5 == pytest.approx(1 / 4)
    assert m.recall_at_8 == pytest.approx(2 / 4)
    assert m.recall_returned == pytest.approx(3 / 4)
    assert m.mrr == pytest.approx((1 + 1 / 6 + 0) / 3)
    assert (m.examples_found, m.examples_total) == (1, 2)  # rank 9 is past the top 8
    assert m.mean_returned == pytest.approx(28 / 3)


def test_evaluate_asks_each_question_once() -> None:
    asked: list[str] = []

    def search(q: Question) -> list[Hit]:
        asked.append(q.id)
        return [hit(text="a b")]

    outcomes = evaluate([question("q1", "a"), question("q2", "z")], search)
    assert asked == ["q1", "q2"]
    assert [o.ranks for o in outcomes] == [(1,), (None,)]


def test_the_report_has_a_row_per_configuration_and_per_target() -> None:
    results = {
        "fts": [Outcome(question("q1", "a", "b", example=1), (1, None), 8)],
        "hybrid + expansion": [Outcome(question("q1", "a", "b", example=1), (2, 10), 10)],
    }
    text = report(results)
    assert "| fts | 0.50 | 0.50 | 0.50 | 1.00 | 1/2 | 8.0 |" in text
    assert "| q1 (example 1) | b | - | **10** |" in text


def test_the_question_set_loads_and_its_example_queries_have_targets() -> None:
    questions = load_questions(QUESTIONS)
    assert len(questions) >= 20
    assert {q.example for q in questions} == {None, 1, 2}
    assert all(q.targets for q in questions)


def test_duplicate_ids_and_targets_without_anchors_are_refused(tmp_path: Path) -> None:
    file = tmp_path / "q.toml"
    file.write_text(
        '[[question]]\nid = "a"\nquestion = "?"\ntargets = [{ name = "t", anchors = [] }]\n'
    )
    with pytest.raises(ValueError, match="needs an anchor"):
        load_questions(file)
    valid = '[[question]]\nid = "a"\nquestion = "?"\n'
    valid += 'targets = [{ name = "t", anchors = [{ text = "x" }] }]\n'
    file.write_text(valid + valid)
    with pytest.raises(ValueError, match="duplicate question ids"):
        load_questions(file)
