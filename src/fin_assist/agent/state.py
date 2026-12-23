"""The agent graph's state, and the records the tools add to it.

One graph invocation is one turn: a question and everything done to answer it. The messages of
every turn stay in the state (the CLI session's thread); the other fields describe the current
turn and are reset when the next one starts (`new_turn`).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal, TypedDict, TypeVar, cast

from langchain_core.messages import AnyMessage, HumanMessage
from langgraph.graph.message import add_messages  # pyright: ignore[reportMissingTypeStubs]
from pydantic import BaseModel, Field

ToolName = Literal["document_qa", "web_search", "calculate"]
Status = Literal["answered", "partial", "exhausted", "failed", "declined"]
Scope = Literal["in_scope", "conversation", "out_of_scope"]
Operation = Literal["sum", "difference", "ratio", "percentage", "percent_change"]

IssueKind = Literal[
    "empty",
    "unknown_source",
    "unknown_calculation",
    "malformed_citation",
    "no_citation",
    "uncited_figure",
    "unsupported_figure",
    "invalid_calculation",
]

MAX_PLAN_STEPS = 5


class ScopeCheck(BaseModel):
    """Whether the assistant handles the message, as the instructions define each kind."""

    scope: Scope = Field(description="in_scope, conversation or out_of_scope.")


class PlanStep(BaseModel):
    tool: ToolName = Field(description="The one tool this step uses.")
    goal: str = Field(description="What the step finds or computes, in one sentence.")


class Plan(BaseModel):
    """The steps to answer the question, in order."""

    steps: list[PlanStep] = Field(max_length=MAX_PLAN_STEPS)


@dataclass(frozen=True)
class Source:
    """Evidence shown to the model under an id it cites, `[S1]`.

    `text` is exactly what the model was shown, so the citation check can look for the numbers
    an answer attributes to the source.
    """

    id: str
    kind: Literal["filing", "web"]
    title: str
    location: str  # filing: section path and pages; web: the URL
    text: str
    chunk_id: str | None = None
    table_id: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class CalculationInput:
    """One value a calculation used, resolved from the filing."""

    reference: str  # "cell:t00519/r6/c3", "fact:f-91" or "calc:C1"
    label: str  # "Research and development | 2026"
    value: Decimal  # money with the multiplier applied (45765000000); percent in points (39.3)
    shown: str  # as printed in the filing: "$ 45,765"
    unit: str | None
    source_id: str  # the source that showed it, or the calculation it comes from
    page: int | None


@dataclass(frozen=True)
class Calculation:
    """A result computed by `calculate`, cited as `[C1]`."""

    id: str
    description: str  # what was computed, in the model's words
    operation: Operation
    formula: str  # "a / b * 100"
    inputs: tuple[CalculationInput, ...]
    result: Decimal
    display: str  # "9.56%"
    unit: str | None


@dataclass(frozen=True)
class Issue:
    """A problem the citation check found in an answer."""

    kind: IssueKind
    message: str


T = TypeVar("T")


def merge_records(current: Mapping[str, T], update: Mapping[str, T] | None) -> dict[str, T]:
    """Add records by id. `None` starts a new turn and drops the records of the last one."""
    if update is None:
        return {}
    return {**current, **update}


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    scope: Scope | None  # what the scope check decided; None when it did not run or failed
    plan: Plan | None
    tool_rounds: int  # model turns that asked for tools, in this turn
    sources: Annotated[dict[str, Source], merge_records]
    calculations: Annotated[dict[str, Calculation], merge_records]
    issues: list[Issue]  # what the last citation check found
    corrections: int  # answers sent back for correction (at most one)
    answer: str | None
    status: Status | None
    warnings: list[str]
    error: str | None


def new_turn(question: str) -> AgentState:
    """The input of one turn: the question, and every per-turn field reset.

    `None` for sources and calculations is the reset value of `merge_records`, which is why the
    dict is cast: the state itself never holds None there.
    """
    return cast(
        AgentState,
        {
            "messages": [HumanMessage(question)],
            "scope": None,
            "plan": None,
            "tool_rounds": 0,
            "sources": None,
            "calculations": None,
            "issues": [],
            "corrections": 0,
            "answer": None,
            "status": None,
            "warnings": [],
            "error": None,
        },
    )
