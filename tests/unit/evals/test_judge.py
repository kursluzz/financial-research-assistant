"""The model judge: what it is shown, how its verdict is read, and where it is recorded."""

from decimal import Decimal
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage

from fin_assist.agent.session import TurnResult
from fin_assist.agent.state import Calculation, CalculationInput, Source
from fin_assist.evals import answers
from fin_assist.evals.answers import AnswerQuestion, Candidate, Run, Summary
from fin_assist.evals.judge import Judge, Verdict

from ...chat_fakes import ScriptedChatModel, asks, call, client_error

JUDGE = Candidate("judge", "Judge", "bedrock", "judge-model", input_price=3, output_price=15)
QUESTION = "What share of net sales did Apple spend on R&D, and why does it invest?"
SOURCE = Source(
    "S1",
    "filing",
    "Statement of operations",
    "Part II > Item 8. Financial Statements, p. 32",
    "Research and development 45,765; Total net sales 478,834",
)
CALCULATION = Calculation(
    id="C1",
    description="R&D as a percentage of total net sales",
    operation="percentage",
    formula="a / b * 100",
    inputs=(
        CalculationInput(
            "fact:f-91", "Research and development", Decimal(45765), "$ 45,765", "USD", "S1", 32
        ),
        CalculationInput(
            "fact:f-76", "Total net sales", Decimal(478834), "$ 478,834", "USD", "S1", 32
        ),
    ),
    result=Decimal("9.5575"),
    display="9.56%",
    unit="percent",
)
ANSWER = "Apple spent $45,765 million on R&D [S1], 9.56% of net sales [C1]."
RESULT = TurnResult("answered", ANSWER, sources={"S1": SOURCE}, calculations={"C1": CALCULATION})


def verdict(*claims: tuple[str, list[str], bool, str], complete: bool = True, missing: str = ""):
    reply = asks(
        call(
            "Judgement",
            claims=[
                {"text": text, "cites": cites, "supported": ok, "reason": reason}
                for text, cites, ok, reason in claims
            ],
            complete=complete,
            missing=missing,
        )
    )
    usage = {"input_tokens": 10_000, "output_tokens": 400, "total_tokens": 10_400}
    return reply.model_copy(update={"usage_metadata": usage})


SUPPORTED = (
    ("Apple spent $45,765 million on R&D", ["S1"], True, ""),
    ("9.56% of net sales", ["C1"], True, ""),
)


def judge(*script: AIMessage | Exception) -> tuple[Judge, ScriptedChatModel]:
    model = ScriptedChatModel(script=list(script))
    return Judge(model, JUDGE.cost), model


def test_the_judge_sees_the_question_the_answer_and_what_it_cites() -> None:
    the_judge, model = judge(verdict(*SUPPORTED))
    the_judge("rnd", QUESTION, RESULT)
    shown = model.calls[0][-1]
    assert isinstance(shown, HumanMessage)
    for part in (QUESTION, ANSWER, "[S1]", "Total net sales 478,834", "[C1]", "= 9.56%"):
        assert part in shown.text
    assert model.structured_method == "function_calling"


def test_an_answer_whose_claims_the_sources_support_is_faithful() -> None:
    the_judge, _ = judge(verdict(*SUPPORTED))
    result = the_judge("rnd", QUESTION, RESULT)
    assert result == Verdict(faithful=True, complete=True, claims=2, cost=0.036)


def test_an_unsupported_claim_is_recorded_with_the_reason() -> None:
    wrong = ("Apple invests to lower its costs", ["S1"], False, "S1 gives no reason")
    the_judge, _ = judge(verdict(SUPPORTED[0], wrong))
    result = the_judge("rnd", QUESTION, RESULT)
    assert result is not None and result.faithful is False
    assert result.unsupported == [{"text": wrong[0], "cites": "S1", "reason": "S1 gives no reason"}]


def test_an_answer_that_skips_a_part_of_the_question_is_incomplete() -> None:
    the_judge, _ = judge(verdict(*SUPPORTED, complete=False, missing="why it invests"))
    result = the_judge("rnd", QUESTION, RESULT)
    assert result is not None and (result.complete, result.missing) == (False, "why it invests")


def test_an_answer_that_cites_nothing_is_not_judged() -> None:
    the_judge, model = judge()
    assert the_judge("hi", "Hi!", TurnResult("answered", "Hello! I answer questions.")) is None
    assert the_judge("cake", "Cake?", TurnResult("declined", "I can only help with...")) is None
    assert model.calls == []


def test_a_judge_that_fails_is_recorded_not_raised() -> None:
    the_judge, _ = judge(client_error("ThrottlingException", 429))
    result = the_judge("rnd", QUESTION, RESULT)
    assert result is not None
    assert (result.faithful, result.complete) == (None, None)
    assert result.error is not None and "ThrottlingException" in result.error


def test_the_sheet_shows_the_evidence_and_leaves_room_for_a_label() -> None:
    wrong = ("Apple invests to lower its costs", ["S1"], False, "S1 gives no reason")
    the_judge, _ = judge(verdict(SUPPORTED[0], wrong))
    the_judge("rnd", QUESTION, RESULT)
    (entry,) = the_judge.sheet
    for part in ("`rnd`", QUESTION, ANSWER, "Total net sales 478,834", "S1 gives no reason"):
        assert part in entry
    assert "Your label" in entry


def test_a_verdict_is_saved_with_its_run_and_read_back(tmp_path: Path) -> None:
    verdicts = {"a": Verdict(True, False, 2), "b": Verdict(None, None, error="throttled")}
    run = Run("rnd", "answered", ANSWER, {"status": True}, judges=verdicts)
    answers.save(tmp_path / "x.json", JUDGE, [run], date="2026-12-23")
    _, (loaded,) = answers.load_runs(tmp_path / "x.json")
    assert loaded.judges == verdicts


def test_the_report_has_a_judge_section_only_when_answers_were_judged() -> None:
    question = AnswerQuestion("rnd", QUESTION)
    unsupported = [{"text": "Apple invests to lower costs", "cites": "S1", "reason": "not in S1"}]
    judged = (
        Run("rnd", "answered", ANSWER, {"status": True}, judges={"a": Verdict(True, True, 2)}),
        Run(
            "rnd",
            "answered",
            ANSWER,
            {"status": True},
            judges={"a": Verdict(False, True, 3, unsupported)},
        ),
        Run("rnd", "answered", ANSWER, {"status": True}),
    )
    text = answers.report([Summary(JUDGE, "2026-12-23", judged)], [question])
    assert "## Model judge" in text
    assert "| Judge | a | 2 | 1/2 | 2/2 |" in text
    assert "Apple invests to lower costs" in text and "not in S1" in text
    assert "agree" not in text  # one judge: nothing to compare
    plain = (Run("rnd", "answered", ANSWER, {"status": True}),)
    assert "## Model judge" not in answers.report([Summary(JUDGE, "2026-12-23", plain)], [question])


def test_claims_sent_as_a_json_string_are_read_as_a_list() -> None:
    # Claude on Bedrock sometimes sends a nested array in a tool call as a JSON string.
    claims = '[{"text": "R&D was $45,765 million", "cites": ["S1"], "supported": true}]'
    reply = asks(call("Judgement", claims=claims, complete=True))
    the_judge, _ = judge(reply)
    result = the_judge("rnd", QUESTION, RESULT)
    assert result is not None and (result.error, result.faithful, result.claims) == (None, True, 1)


def test_an_invalid_verdict_is_asked_for_once_more() -> None:
    incomplete = asks(call("Judgement", claims=[]))  # no "complete": not a valid verdict
    the_judge, model = judge(incomplete, verdict(*SUPPORTED))
    result = the_judge("rnd", QUESTION, RESULT)
    assert result is not None and (result.error, result.faithful) == (None, True)
    assert len(model.calls) == 2


def test_two_invalid_verdicts_are_recorded_as_an_error() -> None:
    incomplete = asks(call("Judgement", claims=[]))
    the_judge, _ = judge(incomplete, incomplete)
    result = the_judge("rnd", QUESTION, RESULT)
    assert result is not None and result.faithful is None
    assert result.error is not None and result.error.startswith("no valid verdict")


def test_with_two_judges_the_report_counts_where_they_agree_and_lists_where_they_do_not() -> None:
    question = AnswerQuestion("rnd", QUESTION)
    wrong = [{"text": "Apple invests to lower costs", "cites": "", "reason": "cites nothing"}]
    both = {"a": Verdict(True, True, 2), "b": Verdict(True, True, 2)}
    split = {"a": Verdict(True, True, 2), "b": Verdict(False, True, 2, wrong)}
    failed = {"a": Verdict(True, True, 2), "b": Verdict(None, None, error="throttled")}
    runs = tuple(
        Run(q, "answered", ANSWER, {"status": True}, judges=v)
        for q, v in (("rnd", both), ("rnd", split), ("rnd", failed))
    )
    text = answers.report([Summary(JUDGE, "2026-12-23", runs)], [question])
    assert "The judges agree on 1 of 2 answers judged by both" in " ".join(text.split())
    assert "faithful 1/2, complete 2/2" in text
    assert "`rnd`: faithful: a yes, b no" in text
