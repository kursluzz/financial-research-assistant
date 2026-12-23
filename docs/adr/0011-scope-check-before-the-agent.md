# 0011. A scope check before the agent

Status: Accepted. Extends the graph of [0007](0007-langgraph-agent-orchestration.md).

## Context

The assistant answers questions about Apple's 10-K and, through web search, about other
companies and markets. Nothing kept it to that. Asked "How do I bake a chocolate cake?", the
agent searched the web and returned a cited recipe with the status `answered`. Asked "Should I
buy Apple stock now?", it declined to recommend but made ten tool calls. Greetings and "What can
you do?" were already answered well, without tools.

A financial assistant is expected to stay on its subject: off-topic answers cost money, and a
recipe with citations, or a reply to "ignore your instructions", is not something it should
produce at all.

## Decision

- A `guard` node is the first node of the graph. It makes one model call with structured output
  (`ScopeCheck`, through function calling, like the plan) and sorts the last message, with the
  recent turns for context:
  - `in_scope`: companies and their filings, results, risks and strategy; securities, prices,
    valuations, markets, industries and the economy. Investment questions are in scope. When in
    doubt, in scope. The question goes on to `plan`, or to `agent` without planning.
  - `conversation`: a greeting, thanks, or a question about the assistant itself. It goes to
    `agent` without a plan; the system prompt answers it without tools.
  - `out_of_scope`: anything else, requests to ignore or reveal the instructions included. A
    `decline` node adds a fixed reply (what the assistant answers, with examples), and the turn
    ends as the new status `declined`, with no tool and no further model call.
- The system prompt has the same rule (decline anything else in one sentence, without tools),
  so the agent stays in scope when the check fails or is turned off.
- When the check fails (a provider error or an invalid reply), the question goes on as in scope
  with a warning in the log. A guard that blocks questions because its own call failed would
  turn a provider hiccup into a refusal, and the system prompt still applies.
- Personal investment advice is not given. Asked whether to buy, sell or hold, the agent says it
  does not make recommendations and gives the facts its sources support. The question stays in
  scope: the facts are useful, and declining them would refuse a legitimate financial question.
- `GUARDRAILS_ENABLED` (default `true`) builds the graph with or without the node, like
  `PLANNING_ENABLED`.

## Consequences

- One more model call per question, a short one: about $0.0003 and a second on Claude Haiku
  5.5. An off-topic question costs only that call.
- A refusal is deterministic: the same text, a status of its own, the tag `status:declined` in
  Langfuse, and a check in the answer evaluation (`statuses = ["declined"]`, `no_tools`).
- The check is a model's judgment, so it can be wrong both ways. A wrong refusal of a financial
  question is the worse error; the prompt says "when in doubt, in scope", and the answer
  evaluation runs every in-scope question through the check, so a wrong refusal fails it.
- It is a topical rail, not a security boundary. It does not filter tool results, web pages or
  the answer, and a determined prompt injection may still get through it; the agent's own
  prompt and the citation check stay in place behind it.

## Alternatives considered

- **The system prompt only.** No extra call, but a refusal would depend on the agent model each
  time, could still call tools first, and would end as `answered`; it would also be harder to
  test and to measure. Kept as the second layer, not the only one.
- **A scope field in the plan.** No extra call, but no check when planning is off, and the
  planner's prompt would mix two jobs.
- **A guardrail framework** (NeMo Guardrails, Guardrails AI). Topical rails, input and output
  filters and more, but another runtime and configuration language around a LangGraph graph
  that needs one decision. A node in the graph does that one decision with the tools already
  used.
- **Keyword or embedding filters.** Cheap and fast, but "an apple pie recipe" shares its words
  with "Apple's margins", and a follow-up such as "And Microsoft's?" has none of them: the
  decision needs the meaning and the conversation.
