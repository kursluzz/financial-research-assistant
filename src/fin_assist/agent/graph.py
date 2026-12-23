# StateGraph.add_node and compile have a parameter typed `CachePolicy[Unknown]` in LangGraph
# 1.3, so strict mode reports every call to them; only that rule is relaxed, in this file.
# pyright: reportUnknownMemberType=false
"""The agent graph, built by hand as a `StateGraph`:

    START -> guard -> plan -> agent <-> tools
             guard -> agent (a greeting or a question about the assistant: no plan)
             guard -> decline -> finalize (outside the assistant's scope: no tools, no answer call)
                              agent -> validate -> agent (once, to correct the answer)
                              agent / validate -> finalize -> END

Without the guard the graph starts at `plan`, and without planning at `agent`. Every routing
decision is in a `route_*` function; the nodes only update the state. Provider errors are caught
in the nodes that call the model and end the turn as `failed`; there is no retry here, the SDK has
already retried. The guard is the exception: when it fails, the question goes on, and the agent's
own prompt keeps it to its scope.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph  # pyright: ignore[reportMissingTypeStubs]
from langgraph.graph.state import (  # pyright: ignore[reportMissingTypeStubs]
    CompiledStateGraph,
)
from langgraph.prebuilt import ToolNode
from pydantic import ValidationError

from fin_assist.agent.citations import check_answer
from fin_assist.agent.history import (
    BUDGET,
    FEEDBACK,
    final_answer,
    model_messages,
    split_turns,
)
from fin_assist.agent.prompts import load
from fin_assist.agent.state import (
    MAX_PLAN_STEPS,
    AgentState,
    Calculation,
    CalculationInput,
    Issue,
    Plan,
    PlanStep,
    ScopeCheck,
    Source,
)
from fin_assist.llm import PROVIDER_ERRORS, describe_provider_error

MAX_CORRECTIONS = 1

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AgentSettings:
    planning: bool = True
    guard: bool = True  # a scope check before anything else: off-topic questions are declined
    tool_rounds: int = 6  # model turns that may ask for tools, per question
    history_turns: int = 5  # earlier turns the model sees
    today: date | None = None  # the date the prompts give the model; None means the real date


# The state's own types, which the checkpointer may restore; LangGraph's message types and
# Decimal are allowed already.
STATE_TYPES = (Plan, PlanStep, Source, Calculation, CalculationInput, Issue)

Graph = CompiledStateGraph[AgentState, None, AgentState, AgentState]


def memory_checkpointer() -> InMemorySaver:
    """LangGraph's in-memory checkpointer, restoring only known types from checkpoints."""
    allowed = [(kind.__module__, kind.__name__) for kind in STATE_TYPES]
    return InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=allowed))


def build_graph(
    model: BaseChatModel,
    tools: Sequence[BaseTool],
    settings: AgentSettings,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> Graph:
    """The compiled graph. Planning is part of it or not, as `settings.planning` says."""
    agent_model = model.bind_tools(tools)
    planner = model.with_structured_output(Plan, method="function_calling")
    scope_check = model.with_structured_output(ScopeCheck, method="function_calling")
    tools_text = load("tools")
    day = settings.today or date.today()
    today = f"{day:%B} {day.day}, {day.year}"
    system_prompt = load("system", tools=tools_text, today=today)
    planner_prompt = load("planner", tools=tools_text, max_steps=MAX_PLAN_STEPS, today=today)
    guard_prompt = load("guard", today=today)
    declined = load("declined")
    rounds = settings.tool_rounds

    def guard(state: AgentState) -> dict[str, Any]:
        messages = [
            SystemMessage(guard_prompt),
            *model_messages(state["messages"], settings.history_turns),
        ]
        try:
            result = scope_check.invoke(messages)
        except PROVIDER_ERRORS as error:
            log.warning(
                "scope check failed, the question goes on: %s", describe_provider_error(error)
            )
            return {}
        except (ValidationError, OutputParserException, KeyError) as error:
            first_line = str(error).splitlines()[0] if str(error) else repr(error)
            log.warning("scope check failed, the question goes on: invalid reply: %s", first_line)
            return {}
        if not isinstance(result, ScopeCheck):
            log.warning("scope check failed, the question goes on: no reply")
            return {}
        log.info("scope: %s", result.scope)
        return {"scope": result.scope}

    def decline(state: AgentState) -> dict[str, Any]:
        return {"messages": [AIMessage(declined)]}

    def plan(state: AgentState) -> dict[str, Any]:
        messages = [
            SystemMessage(planner_prompt),
            *model_messages(state["messages"], settings.history_turns),
        ]
        try:
            result = planner.invoke(messages)
        except PROVIDER_ERRORS as error:
            log.error("planner call failed: %s", describe_provider_error(error))
            return {"error": f"Planning failed: {describe_provider_error(error)}"}
        except (ValidationError, OutputParserException, KeyError) as error:
            # A reply that calls another tool instead of the plan schema: LangChain's own parser
            # raises OutputParserException, langchain-aws's a KeyError with the tool's name.
            first_line = str(error).splitlines()[0] if str(error) else repr(error)
            log.error("planner returned an invalid plan: %s", first_line)
            return {"error": f"Planning failed: the model's plan is not valid: {first_line}"}
        if not isinstance(result, Plan):
            log.error("planner returned no plan")
            return {"error": "Planning failed: the model returned no plan"}
        log.info("plan: %d steps", len(result.steps))
        return {"plan": result}

    def agent(state: AgentState) -> dict[str, Any]:
        parts = [system_prompt]
        if state["plan"] is not None and state["plan"].steps:
            parts.append(load("plan_context", steps=describe_plan(state["plan"])))
        # Every call of a turn extends the one before: Claude 5 models bind their thinking to
        # the conversation before it and refuse a call that changes it. So the system prompt
        # stays the same through the turn, and the budget note is a message added once.
        added: list[AnyMessage] = []
        turn = split_turns(state["messages"])[-1]
        if state["tool_rounds"] >= rounds and not any(m.name == BUDGET for m in turn):
            added.append(HumanMessage(load("budget", rounds=rounds), name=BUDGET))
        messages = [
            SystemMessage("\n\n".join(parts)),
            *model_messages(state["messages"], settings.history_turns),
            *added,
        ]
        try:
            response = agent_model.invoke(messages)
        except PROVIDER_ERRORS as error:
            log.error("model call failed: %s", describe_provider_error(error))
            return {"error": f"The model call failed: {describe_provider_error(error)}"}
        update: dict[str, Any] = {"messages": [*added, response]}
        if response.tool_calls:
            update["tool_rounds"] = state["tool_rounds"] + 1
        return update

    def validate(state: AgentState) -> dict[str, Any]:
        answer = final_answer(split_turns(state["messages"])[-1]) or ""
        issues = check_answer(answer, state["sources"], state["calculations"])
        log.info("citation check: %s", f"{len(issues)} problem(s)" if issues else "passed")
        if not issues or state["corrections"] >= MAX_CORRECTIONS:
            return {"issues": issues}
        left = rounds - state["tool_rounds"]
        tools_note = (
            f"You may call tools for a missing source or calculation ({left} tool rounds left)."
            if left > 0
            else "No tool rounds are left: fix the answer with the results you have."
        )
        feedback = load(
            "correction",
            issues="\n".join(f"- {issue.message}" for issue in issues),
            tools_note=tools_note,
        )
        return {
            "issues": issues,
            "corrections": state["corrections"] + 1,
            "messages": [HumanMessage(feedback, name=FEEDBACK)],
        }

    def finalize(state: AgentState) -> dict[str, Any]:
        outcome = conclude(state, rounds)
        log.info(
            "turn %s after %d tool round(s): %s",
            outcome["status"],
            state["tool_rounds"],
            "; ".join(outcome.get("warnings", [])) or "no warnings",
        )
        return outcome

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_node("validate", validate)
    graph.add_node("finalize", finalize)
    first: Literal["plan", "agent"] = "plan" if settings.planning else "agent"
    if settings.planning:
        graph.add_node("plan", plan)
        graph.add_conditional_edges("plan", route_after_plan, ["agent", "finalize"])
    if settings.guard:

        def route_guard(state: AgentState) -> Literal["plan", "agent", "decline"]:
            return route_after_guard(state, first)

        graph.add_node("guard", guard)
        graph.add_node("decline", decline)
        graph.add_edge(START, "guard")
        graph.add_conditional_edges("guard", route_guard, sorted({first, "agent", "decline"}))
        graph.add_edge("decline", "finalize")
    else:
        graph.add_edge(START, first)

    def route_agent(state: AgentState) -> Literal["tools", "validate", "finalize"]:
        return route_after_agent(state, rounds)

    graph.add_conditional_edges("agent", route_agent, ["tools", "validate", "finalize"])
    graph.add_edge("tools", "agent")
    graph.add_conditional_edges("validate", route_after_validate, ["agent", "finalize"])
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)


def route_after_guard(
    state: AgentState, first: Literal["plan", "agent"]
) -> Literal["plan", "agent", "decline"]:
    """Declined outside the scope; a greeting needs no plan; the rest goes on as without it."""
    if state["scope"] == "out_of_scope":
        return "decline"
    return "agent" if state["scope"] == "conversation" else first


def route_after_plan(state: AgentState) -> Literal["agent", "finalize"]:
    return "finalize" if state["error"] else "agent"


def route_after_agent(state: AgentState, rounds: int) -> Literal["tools", "validate", "finalize"]:
    """Tools while the budget lasts; a tool call after it ends the turn (the guard)."""
    if state["error"]:
        return "finalize"
    last = state["messages"][-1]
    if isinstance(last, AIMessage) and last.tool_calls:
        return "tools" if state["tool_rounds"] <= rounds else "finalize"
    return "validate"


def route_after_validate(state: AgentState) -> Literal["agent", "finalize"]:
    """Back to the agent when the validator has just asked for a correction."""
    last = state["messages"][-1]
    return "agent" if isinstance(last, HumanMessage) and last.name == FEEDBACK else "finalize"


def conclude(state: AgentState, rounds: int) -> dict[str, Any]:
    """The turn's status, answer and warnings."""
    if state["error"]:
        return {"status": "failed", "answer": None, "warnings": [state["error"]]}
    turn = split_turns(state["messages"])[-1]
    answer = final_answer(turn)
    if state["scope"] == "out_of_scope":
        return {"status": "declined", "answer": answer, "warnings": []}
    issues = [issue.message for issue in state["issues"]]
    last = turn[-1]
    if isinstance(last, AIMessage) and last.tool_calls:
        used = f"The tool budget ({rounds} rounds) was used up"
        if answer is None:
            return {
                "status": "exhausted",
                "answer": None,
                "warnings": [f"{used} before an answer was written."],
            }
        return {
            "status": "partial",
            "answer": answer,
            "warnings": [*issues, f"{used} while the answer was being corrected."],
        }
    if answer is None:
        reason = "The model gave no answer, also when asked again."
        return {"status": "failed", "answer": None, "warnings": [reason]}
    if issues:
        return {"status": "partial", "answer": answer, "warnings": issues}
    return {"status": "answered", "answer": answer, "warnings": []}


def describe_plan(plan: Plan) -> str:
    return "\n".join(f"{n}. {step.tool}: {step.goal}" for n, step in enumerate(plan.steps, 1))
