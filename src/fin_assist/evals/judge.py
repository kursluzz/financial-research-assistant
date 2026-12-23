"""A model judge for what the code checks cannot see: whether an answer says what its sources say.

The answer evaluation checks figures, citations, sections and tools by code. A claim without a
figure (a reason, a name, a description of a risk) is only checked for having a citation. The
judge reads the question, the answer and the text of every source and calculation it cites, and
decides for each claim whether the cited sources support it (faithfulness), and whether the
answer addresses every part of the question (completeness).

It runs only in the evaluation, with `eval-answers --judge MODEL` (repeated for a second
judge), never when a question is answered. A judge is a model's opinion: its verdicts are
reported next to the code's checks, not counted in them, and its agreement with a person is
measured on a labelled sample before it is relied on. For that, each judged answer is also
written to a sheet with its evidence and room for a label.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, cast

from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field, ValidationError, field_validator

from fin_assist.agent.prompts import load
from fin_assist.agent.report import calculation_lines
from fin_assist.agent.session import TurnResult
from fin_assist.llm import PROVIDER_ERRORS, describe_provider_error

log = logging.getLogger(__name__)

ATTEMPTS = 2  # a reply that is not a valid verdict (a field left out) is asked for once more
SHEET_EXCERPT = 1200  # characters of each source in the sheet; the judge gets the whole text


class Claim(BaseModel):
    text: str = Field(description="The claim as the answer states it, shortened if long.")
    cites: list[str] = Field(description="The ids the claim cites, such as S1 or C2.")
    supported: bool = Field(description="Whether the cited sources support the claim.")
    reason: str = Field(default="", description="When not supported: why, in one sentence.")


class Judgement(BaseModel):
    """The verdict on one answer."""

    claims: list[Claim]
    complete: bool = Field(description="Whether the answer addresses every part of the question.")
    missing: str = Field(default="", description="When not complete: the part left unanswered.")

    @field_validator("claims", mode="before")
    @classmethod
    def _claims_as_a_list(cls, value: object) -> object:
        # Claude on Bedrock sometimes sends a nested array in a tool call as a JSON string.
        return json.loads(value) if isinstance(value, str) else value


@dataclass(frozen=True)
class Verdict:
    """What the judge decided about one answer, as saved with its run."""

    faithful: bool | None  # every claim supported; None when the judge failed
    complete: bool | None
    claims: int = 0
    unsupported: list[dict[str, str]] = field(default_factory=list[dict[str, str]])
    missing: str = ""
    cost: float = 0.0
    error: str | None = None


class Judge:
    """Judges answers with `model`; `cost` turns its tokens into dollars."""

    def __init__(self, model: BaseChatModel, cost: Callable[[int, int], float]) -> None:
        self._model = model.with_structured_output(
            Judgement, method="function_calling", include_raw=True
        )
        self._cost = cost
        self._prompt = load("judge")
        self.sheet: list[str] = []  # one Markdown entry per judged answer
        # What the judge was shown, in full, with its verdict: for a second judge or a person.
        self.records: list[dict[str, Any]] = []

    def __call__(self, question_id: str, question: str, result: TurnResult) -> Verdict | None:
        """The verdict, or None for an answer that cites nothing (a greeting, a refusal)."""
        if not result.answer or not (result.cited_sources() or result.cited_calculations()):
            return None
        shown = evidence(question, result)
        messages = [SystemMessage(self._prompt), HumanMessage(shown)]
        cost = 0.0
        problem: object = "no verdict"
        parsed: object = None
        for _ in range(ATTEMPTS):
            try:
                reply = cast(dict[str, Any], self._model.invoke(messages))
            except PROVIDER_ERRORS as error:
                described = describe_provider_error(error)
                log.warning("judge failed on %s: %s", question_id, described)
                return Verdict(None, None, cost=round(cost, 6), error=described)
            except (ValidationError, OutputParserException, KeyError) as error:
                # langchain-aws raises KeyError when the reply calls another tool than the schema
                problem = repr(error)
                continue
            raw, parsed = reply.get("raw"), reply.get("parsed")
            usage = raw.usage_metadata if isinstance(raw, AIMessage) else None
            cost += self._cost(usage["input_tokens"], usage["output_tokens"]) if usage else 0.0
            if isinstance(parsed, Judgement):
                break
            problem = reply.get("parsing_error") or "no verdict"
        if not isinstance(parsed, Judgement):
            log.warning("judge gave no valid verdict on %s: %s", question_id, problem)
            return Verdict(None, None, cost=round(cost, 6), error=f"no valid verdict: {problem}")
        verdict = Verdict(
            faithful=all(claim.supported for claim in parsed.claims),
            complete=parsed.complete,
            claims=len(parsed.claims),
            unsupported=[
                {"text": c.text, "cites": ", ".join(c.cites), "reason": c.reason}
                for c in parsed.claims
                if not c.supported
            ],
            missing="" if parsed.complete else parsed.missing,
            cost=round(cost, 6),
        )
        self.sheet.append(sheet_entry(question_id, question, result, parsed))
        self.records.append(
            {"question": question_id, "evidence": shown, "verdict": parsed.model_dump()}
        )
        return verdict


def evidence(question: str, result: TurnResult) -> str:
    """What the judge is shown: the question, the answer, and everything the answer cites."""
    parts = [f"Question: {question}", f"Answer:\n{result.answer}", "Sources the answer cites:"]
    for source in result.cited_sources():
        parts.append(
            f"[{source.id}] {source.kind}: {source.title}, {source.location}\n{source.text}"
        )
    calculations = result.cited_calculations()
    if calculations:
        parts.append("Calculations the answer cites, computed by code from the inputs shown:")
        parts += [calculation_lines(c) for c in calculations]
    return "\n\n".join(parts)


def sheet_entry(question_id: str, question: str, result: TurnResult, judgement: Judgement) -> str:
    """One answer for a person to label: the evidence, the judge's verdict, empty boxes."""
    lines = [
        f"## `{question_id}`",
        "",
        f"**Question.** {question}",
        "",
        "**Answer.**",
        "",
        *(f"> {line}" if line else ">" for line in (result.answer or "").splitlines()),
        "",
        f"**Judge.** faithful: {'yes' if all(c.supported for c in judgement.claims) else 'no'}; "
        f"complete: {'yes' if judgement.complete else 'no'}"
        + (f" (missing: {judgement.missing})" if not judgement.complete else ""),
        "",
        "| Claim | Cites | Supported | Reason |",
        "| --- | --- | --- | --- |",
    ]
    for claim in judgement.claims:
        text = claim.text.replace("|", "\\|")
        supported = "yes" if claim.supported else "**no**"
        lines.append(f"| {text} | {', '.join(claim.cites)} | {supported} | {claim.reason} |")
    lines += ["", "<details><summary>Cited sources</summary>", ""]
    for source in result.cited_sources():
        excerpt = " ".join(source.text.split())
        if len(excerpt) > SHEET_EXCERPT:
            excerpt = excerpt[:SHEET_EXCERPT] + " ..."
        lines += [f"- **[{source.id}]** {source.title}, {source.location}: {excerpt}"]
    for calculation in result.cited_calculations():
        lines += ["", "```", calculation_lines(calculation), "```"]
    lines += [
        "",
        "</details>",
        "",
        "**Your label.** faithful: [ ] yes [ ] no; complete: [ ] yes [ ] no; note:",
        "",
    ]
    return "\n".join(lines)
