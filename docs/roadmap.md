# Roadmap

The work goes in milestones; each one is reviewed before it is merged. Decisions are recorded in
the [ADRs](adr/README.md) and only linked here.

| Step | Status |
| --- | --- |
| [M0. Scaffold](#m0-scaffold) | completed |
| [M1. Parsing the 10-K](#m1-parsing-the-10-k) | completed |
| [Provider spike](#provider-spike) | completed |
| [M2. Retrieval](#m2-retrieval) | completed |
| [M3. Agent](#m3-agent) | completed |
| [M4. Evaluation and operations](#m4-evaluation-and-operations) | completed; the model judge's agreement with a person is not measured yet |
| [M5. Documentation](#m5-documentation) | completed |

## M0. Scaffold

- **Goal:** a project that installs, configures itself and checks its services.
- **Scope:** the `fin_assist` package and `fin-assist` command, settings from `.env`, the model
  client, `fin-assist doctor`, Postgres with pgvector in Docker Compose, lint, type check and
  tests in CI, ADRs 0001-0005.
- **Accepted when:** `doctor` reaches the model, the database and the search API; CI passes on
  the oldest and newest supported Python, also with a pip-only install.
- **Decisions:** [0001](adr/0001-claude-through-the-anthropic-sdk.md),
  [0002](adr/0002-postgres-pgvector.md), [0004](adr/0004-packaging-and-layout.md),
  [0005](adr/0005-python-version-support.md).

## M1. Parsing the 10-K

- **Goal:** Apple's 10-K as structured data with exact provenance.
- **Scope:** parsing through EdgarTools behind an adapter; printed page numbers; Parts and Items;
  the risk factors of Item 1A with their categories; tables as JSON with exact values, units and
  linked XBRL facts; cross-references such as "Note 8"; chunks within one section path;
  `fin-assist parse`.
- **Accepted when:** on Apple's 10-K, pinned in [tests/fixtures/](../tests/fixtures/README.md):
  all 23 Items in order, Item 1A on page 5, printed pages 1-63, the 28 risk factors and 5
  categories match a reviewed list, all 68 tables extracted, the R&D cell linked to its XBRL
  fact, at least 98% text coverage and no number lost, parsing offline with the source file
  unchanged.
- **Scope note:** other filers are not supported; see the scope of
  [0006](adr/0006-edgartools-behind-an-adapter.md).
- **Decisions:** [0006](adr/0006-edgartools-behind-an-adapter.md).

## Provider spike

- **Goal:** confirm on Bedrock what the agent design relies on, before the agent is built.
- **Scope:** a short, throwaway check of `ChatBedrockConverse` with the default model: tool calls,
  structured output for the plan, a call after the tool budget is used, and how provider errors
  surface.
- **Accepted when:** each point is answered and the result is written down; an ADR is updated if
  a point does not hold. Results: [provider-spike.md](research/provider-spike.md).
- **Depends on:** M1 (it runs right after it). **Decisions:**
  [0001](adr/0001-claude-through-the-anthropic-sdk.md),
  [0007](adr/0007-langgraph-agent-orchestration.md).

## M2. Retrieval

- **Goal:** find the passages and tables that answer a question about the filing.
- **Scope:** the chunks and tables of M1 in Postgres; embeddings; hybrid search (full text and
  vector, merged by rank); filters on section; expansion along cross-references; a retrieval
  evaluation on questions with known answers. Each structured table is stored as its own JSONB
  record, with exact and normalized values, headers, units, multipliers and XBRL fact references;
  its chunk refers to it by a stable `table_id`.
- **Accepted when:** the evaluation runs from one command and its results are recorded; the
  passages needed by the two example questions are retrieved: Apple's top risk factors with its
  R&D share of revenue, and its gross margin with the reasons it gives for margin pressure.
  Results: [retrieval-eval.md](research/retrieval-eval.md).
- **Depends on:** M1. **Decisions:** [0002](adr/0002-postgres-pgvector.md),
  [0008](adr/0008-local-embeddings.md), [0009](adr/0009-hybrid-retrieval.md).

## M3. Agent

- **Goal:** answer questions from the filing and the web, with checked citations.
- **Scope:** the LangGraph agent (plan, tool loop, citation validation, final status); tools for
  the filing, web search and calculation; prompts kept in files; the model client moved to chat
  models; `fin-assist ask` and an interactive session; `docs/architecture.md` with a diagram of
  the implemented graph.
- **Calculation:** `calculate` takes references to table cells and XBRL facts, not numbers the
  model copied from text. The references are resolved and checked against the filing before the
  calculation, which runs in Python with `Decimal`; the result keeps its inputs, so each figure
  traces back to its cells or facts and their pages.
- **Accepted when:** both example questions get answers whose figures and citations pass
  validation; tool errors and provider errors end in the documented statuses; the graph is tested
  with fake models, without provider calls.
- **Implemented:** [architecture.md](architecture.md) describes the graph, the tools, the
  citation check and the statuses as built.
- **Depends on:** M2 and the provider spike. **Decisions:**
  [0007](adr/0007-langgraph-agent-orchestration.md),
  [0001](adr/0001-claude-through-the-anthropic-sdk.md).

## M4. Evaluation and operations

- **Goal:** measure answer quality and make runs observable and reproducible.
- **Scope:** evaluations of answers, citations and tool use on the example questions and further
  cases, with planning on and off; tracing (optional).
- **Accepted when:** the evaluations run from one command and report their results; CI stays
  free of model calls.
- **Done:** tracing in Langfuse, optional, one trace per question with the graph's steps, token
  cost and status ([architecture](architecture.md#logging-and-tracing)); logging with
  `--verbose`.
- **Done:** the answer evaluation, `fin-assist eval-answers`: 9 questions with known answers,
  checked by code (status, figures, cited sections, tools, a cited web source, "not reported"),
  with token cost and time per answer, run on Claude Sonnet 4.6 and 16 cheaper models, with
  planning on and, for eight of them, off ([model comparison](research/model-eval.md)); the
  default models come from it ([ADR 0010](adr/0010-default-models-from-the-answer-evaluation.md)).
- **Done:** the golden set (the two example questions with the facts an answer must have,
  `make golden`) and a regression set of 25 more questions, run on the four leading models
  ([answer evaluation](research/answer-eval.md)). It found two defects in the agent, fixed: Claude
  5 models refused calls after the tool budget, and the citation check refused a percentage
  written from a ratio.
- **Done:** a scope check before the agent: off-topic questions and prompt injections are
  declined without tools, greetings answered without a plan, and no investment recommendation is
  given ([ADR 0011](adr/0011-scope-check-before-the-agent.md)); six evaluation questions check it.
- **Done:** a model judge in the evaluation (`--judge`): each claim against the sources it
  cites, and whether the answer covers the question; it caught three errors seeded into a real
  answer, and two judges from different model families agree on 21 of 23 answers
  ([model judge](research/answer-eval.md#model-judge)). It found one defect in the agent, fixed:
  the system prompt gave the fiscal-year dates, so answers stated them without a citation.
- **Cost, before and after:** on Claude Sonnet 4.6, the first default, an answer cost about
  $0.09 on average and the second example question $0.45 on Bedrock and $0.97 on the Anthropic
  API (more correction rounds). The model comparison moved the defaults to Claude Haiku 5.5
  (about $0.004 per answer, 4% of Sonnet's cost) and Kimi K2.5 (about $0.014, 16%), with the
  same results on every check. The evaluations themselves cost about $12 in model calls, $2.60
  of it for the model judge.
- **Not done:** the judge's agreement with a person on a labelled sample; a ratio the agent
  works out itself and cites nothing for is caught only by the judge, not by the code's check.
- **Depends on:** M3.

## M5. Documentation

- **Goal:** a repository that can be understood and run without help.
- **Scope:** README with usage, configuration and limitations; the architecture diagram; example
  outputs for the example questions; a short demo recording (optional).
- **Accepted when:** a fresh clone runs by the README alone.
- **Done:** README with how it works, layout, dependencies and limitations; diagrams in the
  README and the [architecture](architecture.md); [example outputs](examples/README.md) from
  live runs; a fresh clone installed with pip and run by the README (doctor, index, ask). The
  demo recording is not made.
- **Depends on:** M4.
