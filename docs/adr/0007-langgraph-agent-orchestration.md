# 0007. LangGraph for agent orchestration

Status: Accepted. Supersedes [0003](0003-own-tool-use-loop.md). Implemented in M3, as described
in [architecture.md](../architecture.md).

## Context

The agent plans a question, calls tools (10-K search, web search, a calculator) until it can
answer, checks the answer's citations, and reports how the turn ended. The flow has more than one
loop: a planning step, a tool loop with a round limit, and a validation step that can send the
answer back once. Saved sessions, pauses for human approval and more research tools are expected
next. An explicit graph keeps these steps, their routing and their state in one place that can
be tested node by node.

## Decision

- LangGraph is the only orchestration. There is no loop of our own over model and tool calls.
- The graph is built by hand as a `StateGraph`, not with the prebuilt `create_react_agent`, so
  planning and validation are nodes of the graph and not code around it:

  ```
  START -> plan -> agent <-> tools (ToolNode)
                   agent -> validate -> finalize -> END
  ```

  - `plan` (when `PLANNING_ENABLED`, the default) asks for a structured plan of at most five
    steps, each naming a tool. Without planning the graph starts at `agent`. The choice is made
    when the graph is built, not per question: there is no complexity classifier.
  - `agent` calls the model with the tools bound. After a fixed number of tool rounds it is told
    to answer from what it has; if it still asks for a tool, the turn ends.
  - `validate` checks citations deterministically against the sources and calculations of the
    current turn, and sends the answer back once if something does not match.
  - All routing is in conditional-edge functions.
- Every turn ends in one of four statuses: `answered` (validated), `partial` (an answer with
  unresolved issues, shown under a warning), `exhausted` (the tool budget ran out, no answer) and
  `failed` (a provider or planner error, no answer). A planner error is `failed`, not a silent
  run without a plan.
- Citations are provider-neutral: the model cites `[S#]` for a source and `[C#]` for a
  calculation, and every calculation records its inputs back to sources. Native citation blocks
  of one provider are not used for now.
- LangChain is used only for what LangGraph needs: `langchain-core` messages and tools, and the
  provider chat models ([0001](0001-claude-through-the-anthropic-sdk.md)). No chains,
  retrievers, vector stores or LangChain agents.
- A CLI session is one thread with LangGraph's in-memory checkpointer. History is trimmed to
  whole turns before the current one; the current turn is always kept.
- Provider retries happen in one layer, the SDK's own. The graph has no retry policy on top.

### Found while implementing

- `ToolNode` gives every call of one model turn the same state, so citation ids cannot be
  counted from the state. A small ledger held by the session's tools allocates them, and the
  calls of one turn run in order so that the same calls get the same ids.
- LangGraph's `add_node`, `compile` and `stream` have partly unknown types for pyright strict.
  The two modules that call them (`agent/graph.py`, `agent/session.py`) relax only
  `reportUnknownMemberType`; the rest of the code keeps the project's settings.

## Consequences

- Each node and each routing function can be tested with a fake chat model, and the whole graph
  with a scripted model and fake tools, without calling a provider.
- Saved sessions (a Postgres checkpointer) and approval pauses (`interrupt()`) become
  configuration and a node, not a rewrite. Neither is built now.
- About 26 more runtime packages (LangGraph, `langchain-core`, the provider integrations,
  LangSmith, which stays off unless enabled). Versions are pinned; LangChain types stay behind
  `llm.py`, the tool wrappers and the graph.
- Framework stack traces are harder to read than a plain loop; traces of every node and the
  fake-model tests offset this.
- Planning adds one model call per question.

## Alternatives

- **Our own tool-use loop ([0003](0003-own-tool-use-loop.md))**: the least code for one loop over
  three tools, but planning, validation and the expected sessions and approvals would grow into a
  hand-made state machine.
- **The prebuilt LangGraph agent (`create_react_agent`)**: less code, but it hides the loop, and
  planning and validation would sit outside the graph.
- **Claude's tool runner in the Anthropic SDK**: runs the loop for us, but ties the flow to one
  provider's SDK and leaves planning and validation outside it.
