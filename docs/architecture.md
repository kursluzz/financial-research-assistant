# Architecture

This document describes the agent as implemented: the graph, its state, the tools, the citation
check, the statuses and the CLI. The decisions behind it are in
[ADR 0007](adr/0007-langgraph-agent-orchestration.md) (LangGraph) and
[ADR 0001](adr/0001-claude-through-the-anthropic-sdk.md) (chat models); parsing and retrieval,
which the tools build on, are in [ADR 0006](adr/0006-edgartools-behind-an-adapter.md),
[0008](adr/0008-local-embeddings.md) and [0009](adr/0009-hybrid-retrieval.md).

## Components

```
fin-assist ask / chat  (cli.py)
        |
        v
Session (agent/session.py): one LangGraph thread, in-memory checkpointer
        |
        v
Graph (agent/graph.py): guard -> plan -> agent <-> tools -> validate -> finalize
        |                         |                    |
        |                  ToolNode: document_qa   citation check
        |                            web_search    (agent/citations.py)
        |                            calculate
        v                         |
chat model (llm.py):        filing index (agent/filing.py) -> M2 retrieval, tables, facts in Postgres
ChatBedrockConverse         web search  (agent/web.py)     -> Tavily
or ChatAnthropic            calculation (agent/calculate.py) -> Decimal
```

| Module | Role |
| --- | --- |
| `llm.py` | The chat model of the configured provider; the list of provider errors |
| `agent/state.py` | Graph state, scope and plan schemas, source and calculation records |
| `agent/graph.py` | Nodes, routing functions, statuses; builds and compiles the graph |
| `agent/tools.py` | The three tools, the id ledger, how results are shown to the model |
| `agent/filing.py` | The filing as the tools see it: search with Item filters, tables, facts |
| `agent/calculate.py` | Reference resolution and `Decimal` arithmetic |
| `agent/web.py` | Tavily behind a small interface |
| `agent/citations.py` | The deterministic citation and figure check |
| `agent/history.py` | Turn boundaries and what the model sees of earlier turns |
| `agent/session.py`, `agent/report.py`, `agent/runtime.py` | A conversation, its output, its wiring |
| `agent/tracing.py` | Optional Langfuse tracing: one trace per question |
| `agent/prompts/*.md` | Every text the model reads: system, scope check, declined reply, planner, budget, correction, tool descriptions; and the evaluation's judge |

## The graph

```mermaid
flowchart TD
    START((Question)) --> GUARD["Scope guard"]
    GUARD -->|"Out of scope"| DECLINE["Declined reply"]
    GUARD -->|"Greeting / conversation"| AGENT["Agent · chat model"]
    GUARD -->|"In scope"| PLAN["Planner"]
    PLAN -->|"Plan ready · up to 5 steps"| AGENT
    PLAN -->|"Planning error"| FINALIZE["Finalize"]
    AGENT -->|"Tool calls · within budget"| TOOLS["ToolNode"]
    TOOLS --> AGENT
    AGENT -->|"Answer"| VALIDATE["Citation check"]
    VALIDATE -->|"Issues · first check"| CORRECTION["Correction feedback"]
    CORRECTION --> AGENT
    VALIDATE -->|"Passed"| FINALIZE
    VALIDATE -->|"Issues remain after correction"| FINALIZE
    AGENT -->|"Provider error"| FINALIZE
    AGENT -->|"Tool call after budget · no answer"| FINALIZE
    DECLINE --> FINALIZE
    FINALIZE --> OUTPUT["CLI output · status + answer / reason"]
```

The scope guard and planner are optional graph nodes selected when the graph is built, not
switched on and off per question. If guardrails are disabled, the graph starts at the planner
(or the agent when planning is also disabled). If planning is disabled, an in-scope question
goes straight from the guard to the agent. A greeting or a question about the assistant bypasses
the planner. When the guard's model call fails or returns invalid output, the guard logs a
warning and routes the question as in scope.

The finalizer assigns the status: `answered` after a passing citation check, `partial` when
issues remain after correction (or the budget runs out during correction), `exhausted` when
the model asks for another tool after the budget before producing an answer, `failed` on
provider or planner failure, and `declined` for an out-of-scope question.

Planning and the scope check are chosen when the graph is built (`PLANNING_ENABLED`,
`--plan` / `--no-plan`, `GUARDRAILS_ENABLED`), not per question; without them the graph has
no `plan` or `guard` node, and starts at the next one (`plan`, or `agent`). Every routing
decision is a function (`route_after_guard`, `route_after_plan`, `route_after_agent`,
`route_after_validate`); nodes only return state updates. are chosen when the graph is built (`PLANNING_ENABLED`,
`--plan` / `--no-plan`, `GUARDRAILS_ENABLED`), not per question; without them the graph has no
`plan` or `guard` node, and starts at the next one (`plan`, or `agent`). Every routing decision is a function (`route_after_guard`,
`route_after_plan`, `route_after_agent`, `route_after_validate`); nodes only return state
updates.

| Node | What it does |
| --- | --- |
| `guard` | Asks the model for a `ScopeCheck` (structured output through function calling, like the plan) with the system prompt `guard.md` and the recent turns, so a follow-up such as "And Microsoft's?" stays in scope. `in_scope`: companies, filings, securities, markets, the economy, investment questions included; `conversation`: a greeting or a question about the assistant; `out_of_scope`: anything else, requests to ignore the instructions included. When the call fails or its reply is invalid, it logs a warning and the question goes on as `in_scope`: the system prompt has the same rule, so a failed check does not block a question. |
| `decline` | Adds the fixed reply `declined.md` (what the assistant answers, with examples) as the turn's answer. No tool and no further model call. |
| `plan` | Asks the model for a `Plan` of at most 5 steps, each naming one tool, with structured output through function calling (Bedrock rejects `maxItems` in its JSON-schema mode; see the [provider spike](research/provider-spike.md)). A provider error, an invalid plan (more than 5 steps, an unknown tool) or a reply without a plan sets `error`. An empty plan is valid, for messages that need no tool. |
| `agent` | Calls the model with the three tools bound. The system prompt is `system.md` plus the plan (`plan_context.md`), the same for every call of a turn; once the budget is used, `budget.md` is added as a message. It counts a tool round when the reply asks for tools. A provider error sets `error`. |
| `tools` | LangGraph's `ToolNode`. Each tool returns a `Command` that adds its `ToolMessage` and its records (sources or a calculation) to the state. |
| `validate` | Runs the citation check on the answer. With issues, the first time, it adds a feedback message (`correction.md`, with the issues and the tool rounds left) and the answer goes back to `agent`. |
| `finalize` | Sets `status`, `answer` and `warnings` (see [Statuses](#statuses)). |

### Tool budget

`AGENT_TOOL_ROUNDS` (default 6) model turns may ask for tools; one turn may ask for several.
After the last round a message (`budget.md`, named `tool_budget`, kept in the turn) says the
budget is used and the model must answer from what it has. It is appended rather than put in the
system prompt: each call of a turn extends the one before, as Claude 5 models require. They bind
their thinking blocks to the conversation before them and refuse a call with a changed system
prompt or earlier message (HTTP 400). The correction is appended the same way. The tools stay bound: Bedrock's Converse API has no `tool_choice="none"`, and
removing tools from a conversation with tool calls in it is not supported natively (provider
spike). If the model still asks for a tool, `route_after_agent` sends the turn to `finalize`
instead of `tools`, so the call never runs. The budget is shared by the first answer and the
correction.


## Tools and data flow

### Tool execution

The agent chooses among the three tools. The planner can suggest a sequence, but the agent
makes the actual tool calls; LangGraph's `ToolNode` executes them. Tool results add source
records or calculation records to the current turn's state.

```mermaid
flowchart TD
    AGENT["Agent · model with tools bound"] --> DISPATCH{"Tool call"}
    DISPATCH -->|"document_qa"| DQA["Filing retrieval"]
    DISPATCH -->|"web_search"| WEB["Tavily search"]
    DISPATCH -->|"calculate"| CALC["Reference resolver + Decimal"]
    DQA --> SOURCES["Source records · [S#]"]
    WEB --> SOURCES
    CALC --> RESULTS["Calculation records · [C#]"]
    SOURCES --> STATE["Current-turn graph state"]
    RESULTS --> STATE
    STATE --> AGENT
    AGENT -->|"Final answer"| CHECK["Citation check"]
```

### Filing ingestion and retrieval

The filing is parsed and indexed before a question is asked. At query time, `document_qa`
runs full-text and vector retrieval over the indexed chunks, fuses the ranked lists with
reciprocal rank fusion (RRF), and expands references from the top hits by one level. The
returned passages and tables become sources with section and page provenance.

```mermaid
flowchart TD
    HTML["Apple 10-K · HTML"] --> PARSE["EdgarTools adapter"]
    PARSE --> EXTRACT["Sections · pages · risk factors · tables · XBRL · cross-references"]
    EXTRACT --> CHUNKS["Section-aware text chunks + table records"]
    CHUNKS --> EMBED["FastEmbed · bge-small-en-v1.5"]
    CHUNKS --> DB[("Postgres · filing records + full-text index")]
    EMBED --> DBV[("pgvector · embeddings")]
    DB --> QUERY["document_qa query"]
    DBV --> QUERY
    QUERY --> FTS["Full-text search · candidates"]
    QUERY --> VECTOR["Vector search · candidates"]
    FTS --> RRF["Reciprocal rank fusion"]
    VECTOR --> RRF
    RRF --> EXPAND["One-level cross-reference expansion"]
    EXPAND --> PASSAGES["Passages / tables + section and page provenance"]
    PASSAGES --> SOURCE["Tool source records · [S#]"]
```

The filing index is built by the `index` command; parsing and embedding are not part of the
per-question graph. `document_qa` uses the existing Postgres index. Full-text ranking uses
Postgres `ts_rank_cd`, not BM25; vector search uses cosine distance. Each search list takes
up to 40 candidates, RRF uses `k = 60`, and the default result limit is 8. Cross-reference
expansion adds at most 2 new chunks per reference and 4 in total; added chunks are not expanded
again. See [ADR 0009](adr/0009-hybrid-retrieval.md) and the
[retrieval evaluation](research/retrieval-eval.md).

`web_search` is separate from the filing index: it calls Tavily and returns third-party,
unverified page excerpts as `[S#]`. `calculate` accepts references to current-turn table cells,
XBRL facts, earlier calculations or quoted web figures; it resolves and validates those inputs,
then performs the operation with `Decimal`. It does not accept free-form numeric inputs.

## State

`AgentState` (a `TypedDict`) holds one thread. `messages` keeps every turn; the other fields
describe the current turn and are reset by the input of the next one (`new_turn`).

| Field | Contents |
| --- | --- |
| `messages` | All messages of the thread (`add_messages` reducer) |
| `plan` | The `Plan` of this turn, or None |
| `tool_rounds` | Model turns that asked for tools in this turn |
| `sources` | `[S#]` id → `Source`: kind (filing or web), title, location (section path and pages, or URL), and the exact text the model was shown |
| `calculations` | `[C#]` id → `Calculation`: operation, formula, inputs, exact result, display value |
| `issues` | What the last citation check found |
| `corrections` | Answers sent back for correction (0 or 1) |
| `answer`, `status`, `warnings`, `error` | The outcome of the turn |

`sources` and `calculations` merge by id within a turn; `None` in the input resets them. The
checkpointer's serializer accepts the state's own types explicitly
(`memory_checkpointer`), not any type found in a checkpoint.

### Citation ids

Ids come from a `Ledger` held by the session's tools, not from the state. `ToolNode` gives every
call of one model turn the same state, so two calls in one turn could not count ids from it. The
ledger gives a source the same id for the whole session (a chunk found again keeps its id, and so
does a web page with the same excerpt; another excerpt of the page is another source, so a quoted
figure stays in the text of the source it cites), and never reuses an id, so an id quoted in an
earlier answer cannot be mistaken for a different source later. The calls of one model turn run one
after another (`max_concurrency=1`), so the same calls always get the same ids.

## Tools

| Tool | Input from the model | What runs | Result |
| --- | --- | --- | --- |
| `document_qa` | `query`; optional `items` (`["1A"]`, `["7", "8"]`) and `kind` (`text` or `table`) | M2 retrieval (`retrieve`: hybrid search, then cross-reference expansion), limited to the sections of the Items | Up to 12 passages and tables, each under a new or existing `[S#]` with its section path, pages and risk factor number. Tables are rendered from their stored JSON with row keys (`r10`), column keys (`c3`) and XBRL fact ids. |
| `web_search` | `query` | Tavily search, advanced depth, `WEB_SEARCH_RESULTS` results | Pages under `[S#]` with title, URL, date and the matching text, marked as third-party and unverified |
| `calculate` | `operation` (sum, difference, ratio, percentage, percent_change), `inputs` as references, `description` | Each reference is resolved and checked, then the operation runs in `Decimal` | A `[C#]` with formula, inputs (label, printed value, reference, source, page) and exact result |

`calculate` takes no numbers. Its references are:

- `cell:t00519/r10/c3`: a cell of a table that `document_qa` returned in this turn. The table,
  row and column must exist and the cell must hold a number. Money uses the value with its
  multiplier applied (45,765 in millions is 45,765,000,000); percentages are in points (39.3).
- `fact:f-91`: an XBRL fact, numeric, shown in a table returned in this turn. Its value comes
  from the XBRL fact; its label and printed value from the cell that shows it.
- `calc:C1`: an earlier result of this turn, so results can be combined (the change of a margin
  in points).
- `quote:S7/68.8%`: a figure from a web result of this turn, written as the page writes it
  (`68.8%`, `$245.1 billion`). It is accepted only if the text of that web source states the
  same figure, of the same kind: `68.8%` does not match "68.8 points", and `$245.1 billion`
  does not match "245.1 billion". This lets the agent compute a gap such as "Microsoft's margin is 20.01 points
  higher" instead of working it out itself. A quote makes the input traceable to the page, not
  verified: its label says "web, unverified", and the answer must say the result rests on a web
  figure.

Inputs must share a unit, except a `ratio` of a share price (USD) over a per-share amount
(USD/shares), which is how a P/E ratio is computed. Each input records the source that showed
it, so every result traces back to a table, its page and, where there is one, the XBRL fact, or
to the web page it quotes.

Expected failures come back to the model as an error `ToolMessage` it can act on: an unknown
Item, a reference that does not resolve, a missing Tavily key, a Tavily or database error.
Anything else is a bug and is raised.

## Citation check

`check_answer` (in `agent/citations.py`) is deterministic and runs on every answer:

1. Each `[S#]` must be a source of this turn and each `[C#]` a calculation of this turn.
2. Bracketed ids in another form (`[1]`, `[Source 2]`) are reported: they cite nothing.
3. Each cited calculation must have inputs whose sources (or earlier calculations) are in this
   turn.
4. If the turn found sources, the answer must cite at least one.
5. The answer is split into claims: lines, then sentences. A claim that contains a figure must
   cite something, and each figure in it must be supported by what it cites:
   - a number in the text of a cited source, rounded or cut to the figure's precision, in the
     same or a smaller unit ("$45.8 billion" is supported by 45,765 in a table in millions);
   - or the result, display value or an input of a cited calculation.

A figure is a percentage or a number of points (basis points count as hundredths), an amount of
money, a number with a scale word (million, billion, M, B), or a number with a thousands separator
or decimals. Years and small whole numbers ("3 risk factors", "Item 7", "Note 8") are not figures.
This catches the failure seen in the provider spike: a percentage the model works out itself has no
`[C#]`, and the table it cites does not state it.

On issues, the answer goes back to the agent once with the list; the agent may call tools
again within the budget. If issues remain after that, the turn ends as `partial` with the
issues as warnings.

## Statuses

| Status | When | Answer |
| --- | --- | --- |
| `answered` | The answer passed the citation check | Shown |
| `partial` | Issues remain after the one correction, or the budget ran out while correcting an answer | Shown, with warnings |
| `exhausted` | The model asked for a tool after the budget, before any answer | None; the reason |
| `failed` | A provider error (after the SDK's retries), a planner failure, or no answer text even after the correction | None; the reason |
| `declined` | The scope check found the message outside the assistant's scope | The fixed reply |

Provider errors are botocore's `ClientError` and `BotoCoreError` and the `anthropic` SDK's
`APIError`; they are caught in the nodes that call the model and described with their code and
HTTP status. Retries are the SDKs' own: botocore's `standard` mode with 3 attempts on Bedrock,
2 retries in the `anthropic` SDK. The graph has no retry of its own.

## Conversation history

A CLI session is one thread with LangGraph's in-memory checkpointer; nothing outlives the
process. A turn starts at the user's question; the validator's feedback is a human message
named `citation_check` and belongs to the turn it corrects. The model sees the current turn
whole and, of the last `HISTORY_TURNS` earlier turns, the question and the final answer only:
no tool calls or results, and no turns that ended without an answer. Citations of earlier turns
are not valid in a new one; the agent searches again.

## CLI flow

1. `fin-assist ask "..."` or `fin-assist chat` (also `fin-assist` alone, or
   `python src/main.py`) reads the settings; invalid settings end with a short message naming
   the variable.
2. `open_session` builds the chat model, loads the embedding model, connects to Postgres,
   checks that a filing is indexed, creates the tools and compiles the graph. Configuration and
   database errors end here, before any question.
3. Each question is one `graph.stream(new_turn(question))` on the session's thread. The steps
   are printed to stderr as they happen: the scope check, the plan, each tool call, the
   citation check.
4. The result is printed to stdout: the answer, the sources and calculations it cites, and the
   status with its warnings or reason. With tracing on, the link to the question's trace follows
   on stderr.
5. Ctrl+C during a question stops it; in `chat` the session continues and the stopped turn
   is left out of the history. Ctrl+D, an empty line or `exit` ends `chat`.

`ask` exits with 0 when an answer was shown (`answered` or `partial`) and 1 otherwise.

## Logging and tracing

Python's `logging` writes to stderr. By default only warnings and errors show: a tool error
sent back to the model, a provider error, a Langfuse failure. `--verbose` adds the
application's own steps: each model call (its graph node, the model, input and output tokens,
time, and what it decided: the scope, the plan's length, the tools asked for, or an answer),
each tool call with what it returned (ids, pages, URLs), each calculation with its result, the
citation check, the final status, and the turn's usage (model calls, tokens, time). The prompts
themselves are not logged; Langfuse keeps them. The handler that logs model calls
(`agent/usage.py`) is a LangChain callback, so it works the same with every provider, and the
answer evaluation takes its token counts from it. On a terminal, info lines are dim, warnings
yellow and errors red; `NO_COLOR` turns colour off. Library loggers stay at warning level.

```
INFO fin_assist.agent.usage: llm: guard claude-haiku-5-5 1,008 in / 36 out 0.8 s -> in_scope
INFO fin_assist.agent.usage: llm: plan claude-haiku-5-5 1,347 in / 164 out 1.1 s -> 2 steps
INFO fin_assist.agent.usage: llm: agent claude-haiku-5-5 3,484 in / 113 out 1.1 s -> document_qa
...
INFO fin_assist.agent.session: usage: 6 model calls, 31,729 input / 695 output tokens, 6.3 s
```

With `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` set, each question is one trace in
Langfuse:

```
ask | chat (agent span)      input: the question; output: status, answer, warnings
  LangGraph                  the graph run, recorded by Langfuse's LangChain callback handler
    guard                    the scope check's model call
    plan                     the planner's model call (generation: model, tokens, cost)
    agent                    each model call, with the prompts it was sent
    tools                    each tool call with its arguments and result
    validate, finalize
```

The trace carries the model, planning, the scope check and tool budget as metadata, and the tags `fin-assist`,
the command and `status:<status>`; a `failed` turn is marked as an error. The questions of one
`chat` share a Langfuse session, so they read as one conversation. Without keys nothing is set
up; `doctor` checks the keys when they are set. Tracing sends the questions, the prompts and the
tool results (filing passages, web pages) to the Langfuse server in `LANGFUSE_BASE_URL`.


## Evaluation and observability

Evaluation is run separately from the live question graph. It measures retrieval and answer
quality offline; model judges are an optional evaluation step, not a node in normal answering.

```mermaid
flowchart TD
    subgraph RUNTIME["Runtime observability · per question"]
        QUESTION["CLI question"] --> GRAPH["LangGraph run"]
        GRAPH --> EVENTS["Model calls · tool calls · calculations · status"]
        EVENTS --> LOG["--verbose · local stderr logs"]
        EVENTS --> TRACE{"Langfuse keys configured?"}
        TRACE -->|"Yes"| LANGFUSE["Langfuse trace · optional"]
        TRACE -->|"No"| LOCAL["No remote trace"]
    end
    subgraph EVAL["Offline evaluation"]
        RETRIEVAL["24 retrieval questions · 27 targets"] --> RETRIEVE["Retrieval evaluation"]
        RETRIEVE --> METRICS["Recall@k · MRR"]
        ANSWERS["2 golden + 25 regression questions"] --> RUNS["Run candidate model(s)"]
        RUNS --> CODE["Deterministic checks · status / figures / citations / tools"]
        CODE --> REPORT["Evaluation report"]
        RUNS --> JUDGES["Optional model judges · faithfulness + completeness"]
        JUDGES --> REPORT
    end
```

- **Runtime logging:** `--verbose` logs model calls, token usage, duration, tool activity,
  calculations, citation-check results and final status locally. Prompts are not written to
  these logs.
- **Langfuse:** when both keys are configured, one trace is recorded per question, including
  prompts, model calls, tool calls and results, and the final status. A CLI chat session shares
  one Langfuse session. Without keys, no Langfuse client is created and nothing is sent.
- **Retrieval evaluation:** 24 questions with 27 evidence targets compare full-text, vector and
  hybrid retrieval. The accepted hybrid configuration reaches recall@8 of 0.96 and MRR of 0.88.
- **Answer evaluation:** two golden example questions and 25 regression questions are checked
  by code for status, figures, cited sections, web sources, tool use and required wording.
  Across 54 answers per model, Claude Haiku 5.5 passed 53, MiniMax M2.1 passed 52, Kimi K2.5
  passed 50 and Ministral 3 14B passed 48.
- **Model judges:** optional Claude Sonnet 4.6 and Kimi K2.5 judges review cited claims for
  faithfulness and question coverage. They are diagnostic signals alongside code checks, not
  part of the production answer path; agreement with a human-labelled sample has not been
  measured.

See [retrieval evaluation](research/retrieval-eval.md) and
[answer evaluation](research/answer-eval.md) for methods, results and limitations.

## Known limits

- One filing: Apple's 10-K for fiscal 2026 ([ADR 0006](adr/0006-edgartools-behind-an-adapter.md)).
- The figure check is a heuristic: it finds figures by their form and checks them against the
  cited text. A figure that happens to appear in a cited source for another reason passes, and
  a claim with no figure (a wrong reason, a wrong name) is not checked beyond its citation.
- A table cell gets its unit from its own printed form: in a column where only the first and
  total rows print "$", the rows between have no unit. `calculate` then refuses to combine
  them with a USD fact rather than guess, and the model uses the XBRL fact or another cell.
  Inheriting "$" from the column would be wrong in tables that mix amounts and share counts.
- A quoted web figure is checked against the page text the search returned, not against the
  company's own filing; the period and definition behind it are the page's.
- The model sometimes adds a sentence about its own work to a corrected answer ("I need to
  compute ..."). The prompts forbid it; nothing removes it.
- The scope check is a model's judgment and a topical rail, not a security boundary: it reads
  the user's message only, not tool results or web pages, and a crafted prompt may get past it.
  A wrong refusal of a financial question is the worse error, so the prompt leans to in scope
  ([ADR 0011](adr/0011-scope-check-before-the-agent.md)).
- Sessions live in memory; there are no saved sessions or approval pauses yet (ADR 0007).
- The prompts give the model the date the session started, so "current" web searches look
  for recent data; a session left open past midnight keeps the earlier date.
- Calls of one model turn run one after another, for stable ids; a slow web search is not
  overlapped with filing searches.
