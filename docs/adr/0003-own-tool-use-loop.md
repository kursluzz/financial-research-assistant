# 0003. Our own tool-use loop, no agent framework

Status: Superseded by [0007](0007-langgraph-agent-orchestration.md)

## Context

The agent has a small set of tools (10-K search, web search, a calculator) and one job: decide
which tools a question needs, call them, and answer with citations. ReAct, native function
calling and a custom pattern would all work.

## Decision

Write the loop directly on the Messages API: send the question with the tool definitions, run
the tools the model asks for, return their results, and repeat until the model answers or a round
limit is reached.

## Consequences

- Every step is visible in about a hundred lines that can be read, tested with a fake model, and
  traced.
- Tool results can be returned as `search_result` blocks, so the model's citations point at our
  chunks with no framework in between.
- Features a framework gives for free (checkpointing, graph visualisation, human-in-the-loop) are
  not needed here and are not built.

## Alternatives

- **LangGraph**: a good fit for multi-step workflows with state, branches and pauses. For one loop
  over three tools it adds a dependency and a layer to learn and debug without changing the
  behaviour.
- **LangChain or LlamaIndex agents**: more abstraction over prompts and retrieval than this project
  needs. Their message types are shared across providers, while the citations this project relies
  on (Claude's `search_result` blocks, whose cited text is guaranteed to come from our chunks) are
  specific to one provider: using them means working around that layer, not through it.

## Revisit when

Saved sessions and pauses for human approval do not by themselves call for a framework. The
loop's state is the message list, which can be stored in Postgres after each step and resumed
later; a pause for approval is a tool call whose result is not sent until a person approves or
rejects it. Idempotent side effects (an email sent once, even after a crash) and an audit trail
of approvals have to be designed either way; a framework helps with them but does not remove
that work.

Move to a framework when the flow outgrows one loop:

- several agents or sub-flows that hand work to each other;
- branches that run in parallel;
- many different pause points, or replaying a run from any earlier step;
- runs that last hours or days and must survive restarts, with retries across workers. For
  these, a durable workflow engine (Temporal, AWS Step Functions) is also worth comparing with
  LangGraph.

The tools, retrieval, prompts and evals do not depend on the loop, so a move replaces the loop
alone, and the evals show whether behaviour changed.
