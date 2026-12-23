"""Answer evaluation: the agent answers questions with known answers, and code checks the result.

Questions and what each answer must show live in tests/eval/answer_questions.toml; the models
to compare, with their prices, in tests/eval/models.toml. Each check is deterministic:

- status: the turn ended in an expected status (`answered` passed the citation check);
- figures: every expected figure appears in the answer (patterns allow for rounding);
- sections: the answer cites a filing source in each expected section;
- web source: the answer cites a web source;
- tools: the agent called each expected tool;
- not found: the answer says the filing does not report it.

A question passes when all of its checks pass. Cost is the turn's token usage at the model's
listed price; latency is the wall time of the turn. Every run is kept as JSON, answer included,
and the Markdown report is built from those files.
"""

import json
import logging
import re
import time
import tomllib
import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, cast

from langchain_core.messages import AIMessage

from fin_assist.agent.session import Session, TurnResult
from fin_assist.evals.judge import Judge, Verdict

log = logging.getLogger(__name__)

CHECKS = (
    "status",
    "figures",
    "mentions",
    "sections",
    "web source",
    "tools",
    "no tools",
    "not found",
)
_NOT_FOUND = re.compile(
    r"\b(not|no|neither|nor)\b[^.]{0,120}\b(disclos|report|break|provid|includ|mention|"
    r"separate|specif|list|contain|present|state)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AnswerQuestion:
    id: str
    question: str
    statuses: tuple[str, ...] = ("answered",)
    figures: tuple[str, ...] = ()  # regular expressions, each must match the answer
    mentions: tuple[str, ...] = ()  # the same for words, case ignored ("does not rank")
    sections: tuple[str, ...] = ()  # each must appear in the location of a cited filing source
    web_source: bool = False
    tools: tuple[str, ...] = ()
    no_tools: bool = False  # a greeting or a declined question: answered without any tool
    not_found: bool = False
    example: int | None = None

    def checks(self) -> tuple[str, ...]:
        """The checks that apply to this question."""
        wanted = {
            "status": True,
            "figures": bool(self.figures),
            "mentions": bool(self.mentions),
            "sections": bool(self.sections),
            "web source": self.web_source,
            "tools": bool(self.tools),
            "no tools": self.no_tools,
            "not found": self.not_found,
        }
        return tuple(name for name in CHECKS if wanted[name])


@dataclass(frozen=True)
class Candidate:
    """A model to evaluate, with its list price in USD per million tokens."""

    name: str
    label: str
    provider: Literal["bedrock", "anthropic"]
    model: str
    input_price: float
    output_price: float
    temperature: float | Literal["default"] | None = None  # as LLM_TEMPERATURE
    planning: bool | None = None  # None: PLANNING_ENABLED
    baseline: bool = False
    notes: str = ""

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input_price + output_tokens * self.output_price) / 1_000_000


@dataclass
class Run:
    """One answer: what the agent did, what it cost and which checks passed."""

    question: str
    status: str
    answer: str | None
    checks: dict[str, bool]
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
    seconds: float = 0.0
    tool_calls: list[str] = field(default_factory=list[str])
    corrections: int = 0
    warnings: list[str] = field(default_factory=list[str])
    trace_url: str | None = None
    throttled: int = 0  # answers thrown away because the provider throttled them
    judges: dict[str, Verdict] = field(default_factory=dict[str, Verdict])  # by judge, --judge

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


def load_questions(path: Path) -> list[AnswerQuestion]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    questions = [
        AnswerQuestion(
            id=item["id"],
            question=item["question"],
            statuses=tuple(item.get("statuses", ["answered"])),
            figures=tuple(item.get("figures", [])),
            mentions=tuple(item.get("mentions", [])),
            sections=tuple(item.get("sections", [])),
            web_source=item.get("web_source", False),
            tools=tuple(item.get("tools", [])),
            no_tools=item.get("no_tools", False),
            not_found=item.get("not_found", False),
            example=item.get("example"),
        )
        for item in data["question"]
    ]
    _unique([q.id for q in questions], "question")
    return questions


def load_candidates(path: Path) -> list[Candidate]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    candidates = [Candidate(**item) for item in data["model"]]
    _unique([c.name for c in candidates], "model")
    return candidates


def check(
    question: AnswerQuestion, result: TurnResult, tool_calls: Sequence[str]
) -> dict[str, bool]:
    """Each check that applies to the question, and whether the answer passed it."""
    answer = result.answer or ""
    cited = result.cited_sources()
    filing_locations = [s.location for s in cited if s.kind == "filing"]
    outcome = {
        "status": result.status in question.statuses,
        "figures": all(re.search(p, answer) for p in question.figures),
        "mentions": all(re.search(p, answer, re.IGNORECASE) for p in question.mentions),
        "sections": all(
            any(section in location for location in filing_locations)
            for section in question.sections
        ),
        "web source": any(s.kind == "web" for s in cited),
        "tools": all(tool in tool_calls for tool in question.tools),
        "no tools": not tool_calls,
        "not found": bool(_NOT_FOUND.search(answer)),
    }
    return {name: outcome[name] for name in question.checks()}


def ask(
    session: Session,
    question: AnswerQuestion,
    candidate: Candidate,
    judges: Mapping[str, Judge] | None = None,
) -> Run:
    """Answer one question in a fresh conversation and check the answer; judge it if asked."""
    tool_calls: list[str] = []
    corrections = 0

    def on_update(node: str, update: Any) -> None:
        nonlocal corrections
        if not isinstance(update, Mapping):
            return
        values = cast(Mapping[str, Any], update)
        messages = cast(Sequence[object], values.get("messages") or [])
        for message in messages:
            if isinstance(message, AIMessage):
                tool_calls.extend(call["name"] for call in message.tool_calls)
        if node == "validate" and "corrections" in values:
            corrections += 1

    start = time.monotonic()
    try:
        result = session.ask(question.question, on_update)
    except Exception as error:  # one model's failure must not end the run
        log.warning("%s raised an error", question.id, exc_info=True)
        result = TurnResult(status="failed", answer=None, warnings=(f"error: {error!r}",))
    seconds = time.monotonic() - start
    return Run(
        question=question.id,
        status=result.status,
        answer=result.answer,
        checks=check(question, result, tool_calls),
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        cost=candidate.cost(result.usage.input_tokens, result.usage.output_tokens),
        seconds=round(seconds, 1),
        tool_calls=tool_calls,
        corrections=corrections,
        warnings=[w[:500] for w in result.warnings],
        trace_url=result.trace_url,
        judges={
            name: verdict
            for name, judge in (judges or {}).items()
            if (verdict := judge(question.id, question.question, result)) is not None
        },
    )


def run(
    new_session: Callable[[], Session],
    questions: Sequence[AnswerQuestion],
    candidate: Candidate,
    *,
    repeats: int = 1,
    pause: float = 0,
    on_run: Callable[[Run], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    judges: Mapping[str, Judge] | None = None,
) -> list[Run]:
    """Every question, `repeats` times, each in a new session.

    A low token quota throttles a run of questions, and a throttled answer says nothing about
    the model. Such an answer is asked again after a wait, up to `THROTTLE_RETRIES` times, and
    the run counts how often. `pause` waits between questions, to stay under the quota.
    """
    runs: list[Run] = []
    for _ in range(repeats):
        for question in questions:
            result = ask(new_session(), question, candidate, judges)
            throttled = 0
            while _throttled(result) and throttled < THROTTLE_RETRIES:
                throttled += 1
                log.warning("%s was throttled; asking again in %d s", question.id, THROTTLE_WAIT)
                sleep(THROTTLE_WAIT)
                result = ask(new_session(), question, candidate, judges)
            result.throttled = throttled
            runs.append(result)
            if on_run is not None:
                on_run(result)
            if pause:
                sleep(pause)
    return runs


THROTTLE_RETRIES = 3
THROTTLE_WAIT = 60  # seconds; Bedrock quotas are per minute
_THROTTLING = re.compile(r"ThrottlingException|rate_limit_error|HTTP 429", re.IGNORECASE)


def _throttled(result: Run) -> bool:
    return result.status == "failed" and any(_THROTTLING.search(w) for w in result.warnings)


def save(path: Path, candidate: Candidate, runs: Sequence[Run], *, date: str) -> None:
    data = {"candidate": asdict(candidate), "date": date, "runs": [asdict(r) for r in runs]}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_runs(path: Path) -> tuple[str, list[Run]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    runs: list[Run] = []
    for item in data["runs"]:
        verdicts = item.pop("judges", {})
        runs.append(Run(**item, judges={n: Verdict(**v) for n, v in verdicts.items()}))
    return data["date"], runs


@dataclass(frozen=True)
class Summary:
    candidate: Candidate
    date: str
    runs: tuple[Run, ...]

    @property
    def answers(self) -> int:
        return len(self.runs)

    @property
    def passed(self) -> int:
        return sum(r.passed for r in self.runs)

    @property
    def checks_passed(self) -> float:
        results = [ok for r in self.runs for ok in r.checks.values()]
        return sum(results) / len(results) if results else 0.0

    @property
    def mean_cost(self) -> float:
        return sum(r.cost for r in self.runs) / self.answers if self.runs else 0.0

    @property
    def mean_seconds(self) -> float:
        return sum(r.seconds for r in self.runs) / self.answers if self.runs else 0.0

    def count(self, status: str) -> int:
        return sum(r.status == status for r in self.runs)


def report(
    summaries: Sequence[Summary], questions: Sequence[AnswerQuestion], *, header: str = ""
) -> str:
    """The Markdown report: the comparison, then each question by model, then the failures."""
    baseline = next((s for s in summaries if s.candidate.baseline), None)
    lines = [header] if header else []
    lines += [
        "| Model | Provider | Price in / out ($/M) | Passed | Checks "
        "| Answered / partial / declined / failed | Cost per answer | vs baseline "
        "| Time per answer | Re-asked (throttled) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    ranked = sorted(summaries, key=lambda s: (-s.passed / max(s.answers, 1), s.mean_cost))
    for s in ranked:
        c = s.candidate
        relative = (
            f"{s.mean_cost / baseline.mean_cost:.0%}" if baseline and baseline.mean_cost else "-"
        )
        lines.append(
            f"| {c.label}{' (baseline)' if c.baseline else ''} | {c.provider} "
            f"| {c.input_price:g} / {c.output_price:g} | {s.passed}/{s.answers} "
            f"| {s.checks_passed:.0%} | {s.count('answered')} / {s.count('partial')} / "
            f"{s.count('declined')} / {s.count('failed') + s.count('exhausted')} "
            f"| ${s.mean_cost:.4f} | {relative} "
            f"| {s.mean_seconds:.0f} s | {sum(r.throttled for r in s.runs)} |"
        )
    lines += ["", "## By question", ""]
    lines += [
        "| Question | " + " | ".join(s.candidate.label for s in ranked) + " |",
        "| --- |" + " --- |" * len(ranked),
    ]
    asked = {r.question for s in summaries for r in s.runs}
    for q in (q for q in questions if q.id in asked):
        cells = [_question_cell([r for r in s.runs if r.question == q.id]) for s in ranked]
        lines.append(f"| `{q.id}` | " + " | ".join(cells) + " |")
    lines += _judge_section(ranked)
    lines += ["", "## Failed checks", ""]
    failures = [(s, r) for s in ranked for r in s.runs if not r.passed]
    if not failures:
        lines.append("None.")
    for s, r in failures:
        failed = ", ".join(name for name, ok in r.checks.items() if not ok)
        reason = f" {_short(r.warnings[0])}" if r.warnings else ""
        lines.append(f"- {s.candidate.label}, `{r.question}`: {failed} ({r.status}).{reason}")
    return "\n".join(lines) + "\n"


def _judge_section(ranked: Sequence[Summary]) -> list[str]:
    """The model judges' verdicts, when answers were judged: a model's opinion, not a check."""
    if not any(r.judges for s in ranked for r in s.runs):
        return []
    lines = [
        "",
        "## Model judge",
        "",
        "Whether each claim says what its cited sources say (faithful) and whether the answer "
        "covers every part of the question (complete), as a model judged them. Answers that cite "
        "nothing (greetings, refusals) are not judged.",
        "",
        "| Model | Judge | Judged | Faithful | Complete | Judge cost |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    notes: list[str] = []
    for s in ranked:
        names = list(dict.fromkeys(name for r in s.runs for name in r.judges))
        for name in names:
            runs = [r for r in s.runs if name in r.judges]
            verdicts = [r.judges[name] for r in runs if r.judges[name].error is None]
            faithful = sum(bool(v.faithful) for v in verdicts)
            complete = sum(bool(v.complete) for v in verdicts)
            cost = sum(r.judges[name].cost for r in runs)
            lines.append(
                f"| {s.candidate.label} | {name} | {len(runs)} | {faithful}/{len(verdicts)} "
                f"| {complete}/{len(verdicts)} | ${cost:.4f} |"
            )
        for r in s.runs:
            where = f"- {s.candidate.label}, `{r.question}`"
            for name, verdict in r.judges.items():
                if verdict.error is not None:
                    notes.append(f"{where}: not judged by {name}: {verdict.error}")
                    continue
                for claim in verdict.unsupported:
                    notes.append(
                        f'{where}: {name}: unsupported "{_short(claim["text"])}" '
                        f"[{claim['cites'] or 'no citation'}]: {_short(claim['reason'])}"
                    )
                if verdict.complete is False:
                    notes.append(f"{where}: {name}: incomplete: {_short(verdict.missing)}")
        if len(names) > 1:
            lines += ["", *_agreement(s, names)]
    if notes:
        lines += ["", *notes]
    return lines


def _agreement(summary: Summary, names: Sequence[str]) -> list[str]:
    """How often the judges agree, on the answers every one of them judged."""
    both = [
        r
        for r in summary.runs
        if all(name in r.judges and r.judges[name].error is None for name in names)
    ]

    def same(r: Run, attribute: str) -> bool:
        return len({getattr(r.judges[name], attribute) for name in names}) == 1

    agree = sum(same(r, "faithful") and same(r, "complete") for r in both)
    faithful = sum(same(r, "faithful") for r in both)
    complete = sum(same(r, "complete") for r in both)
    lines = [
        f"**{summary.candidate.label}.** The judges agree on {agree} of {len(both)} answers "
        f"judged by both (faithful {faithful}/{len(both)}, complete {complete}/{len(both)}).",
    ]
    yes_no = {True: "yes", False: "no", None: "-"}
    for r in both:
        for attribute in ("faithful", "complete"):
            if not same(r, attribute):
                votes = ", ".join(
                    f"{name} {yes_no[getattr(r.judges[name], attribute)]}" for name in names
                )
                lines.append(f"- `{r.question}`: {attribute}: {votes}")
    return lines


def summaries(candidates: Iterable[Candidate], results_dir: Path) -> list[Summary]:
    """The saved runs of each candidate that has a results file."""
    found: list[Summary] = []
    for candidate in candidates:
        path = results_dir / f"{candidate.name}.json"
        if path.is_file():
            date, runs = load_runs(path)
            found.append(Summary(candidate, date, tuple(runs)))
    return found


def _question_cell(runs: Sequence[Run]) -> str:
    if not runs:
        return "-"
    passed = sum(r.passed for r in runs)
    mark = "pass" if passed == len(runs) else ("fail" if passed == 0 else "mixed")
    count = f" {passed}/{len(runs)}" if len(runs) > 1 else ""
    failed = sorted({name for r in runs for name, ok in r.checks.items() if not ok})
    return mark + count + (f" ({', '.join(failed)})" if failed else "")


def _short(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _unique(ids: Sequence[str], what: str) -> None:
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate {what} ids: {duplicates}")


def new_thread(session: Session) -> Session:
    """A session over the same graph with a conversation of its own."""
    return Session(
        session.graph,
        tool_rounds=session.tool_rounds,
        thread_id=str(uuid.uuid4()),
        tracer=session.tracer,
    )
