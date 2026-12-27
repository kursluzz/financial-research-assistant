# fin-assist: financial research assistant

A command-line agent that answers questions about Apple's 10-K filing. It searches the filing,
adds web search when the filing is not enough (current prices, competitors, news), does the
arithmetic in code, and cites a section and page for every claim. Each answer is checked before
it is shown: every figure must be stated by a source it cites or computed by a calculation tool.

An excerpt of a real run, on Claude Haiku 5.5 ([full output](docs/examples/q1-risk-factors-and-r-and-d.md)):

```text
$ python src/main.py ask "What are Apple's top 3 risk factors mentioned in their latest 10-K, and what percentage of total revenue did they spend on R&D?"
plan:
  1. document_qa: Retrieve the top risk factors Apple identifies in Item 1A (Risk Factors) ...
  2. document_qa: Retrieve the fiscal 2026 consolidated statement of operations table (Item 8) ...
  3. calculate: Compute R&D expense as a percentage of total net sales ...
-> document_qa(query='risk factors summary headings Apple business risks', items=['1A'])
-> document_qa(query='consolidated statements of operations total net sales research and development expense', items=['8'], kind='table')
-> calculate(operation='percentage', inputs=['cell:t00519/r10/c3', 'cell:t00519/r3/c3'], ...)
citation check: passed
Apple's 10-K does not rank its risk factors, so I picked three by how prominently they recur
across the filing: macroeconomic conditions, trade and geopolitical disruption, and artificial
intelligence. ...
On R&D: Apple's fiscal 2026 research and development expense was $45,765 million, against total
net sales of $478,834 million [S13]. That is 9.56% of total net sales [C1]. ...

Sources
  [S21] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Macroeconomic and Industry Risks > The Company’s operations and performance depend significantly on global and regional economic conditions., p. 6 (risk factor 1)
  ...
Calculations
  [C1] R&D expense as a percentage of total net sales, fiscal 2026 = 9.56% (a / b * 100)
       a = Research and development | Years Ended / September 26, 2026: 45,765 (cell:t00519/r10/c3, [S13], p. 32)
       b = Total net sales | Years Ended / September 26, 2026: 478,834 (cell:t00519/r3/c3, [S13], p. 32)

Status: answered (the answer passed the citation check)
```

Example outputs for both example questions and three more: [docs/examples/](docs/examples/README.md).

## Results at a glance

**Answers**, checked by code on [questions with known answers](tests/eval/answer_questions.toml)
(figures, required words, cited sections, web sources, tools, status), 2 answers per question:

| Model | Provider | Example questions + 25 more | Cost per answer |
| --- | --- | --- | --- |
| Claude Haiku 5.5 (default on the Anthropic API) | Anthropic API | 53/54 | $0.004 |
| MiniMax M2.1 | Bedrock | 52/54 | $0.007 |
| Kimi K2.5 (default on Bedrock) | Bedrock | 50/54 | $0.012 |
| Ministral 3 14B | Bedrock | 48/54 | $0.005 |

Every remaining failure is the model's: an uncited figure, a wrong page. Six of the questions
test the scope check: every model declined a recipe and a prompt injection without a tool, and
no financial question was declined. Details: [answer evaluation](docs/research/answer-eval.md).
Two model judges, Claude Sonnet 4.6 and Kimi K2.5, also check each claim against the sources it
cites: they agree on 21 of 23 answers and caught three errors seeded into a real answer
([model judge](docs/research/answer-eval.md#model-judge)).

**Cost.** The first version ran on Claude Sonnet 4.6: about $0.09 per answer on average, and
$0.45 to $0.97 for the second example question, which takes the most tool rounds. A comparison
of 17 models on the same agent and checks ([model comparison](docs/research/model-eval.md))
showed that Claude Haiku 5.5 passes every check that Sonnet 4.6 passes at 4% of its cost, and
Kimi K2.5 at 16%; they became the defaults ([ADR 0010](docs/adr/0010-default-models-from-the-answer-evaluation.md)).
The comparison also found defects in the agent that only some models trigger, fixed since.

**Retrieval**, on 24 questions with 27 known passages: hybrid search finds 96% of them in the
top 8 (full text alone 93%, vectors alone 89%), MRR 0.88
([retrieval evaluation](docs/research/retrieval-eval.md)).

**Parsing** of the 10-K: 23 Items, 63 printed pages, 28 risk factors in 5 categories and 68
tables, checked against the filing in [tests/integration](tests/integration/ingest/test_apple_10k.py).

## Requirements

- Python 3.11 or newer
- Postgres with pgvector: Docker runs one with `docker compose up -d`, or set `DATABASE_URL`
  to your own server
- An Anthropic API key, or access to Amazon Bedrock
- A Tavily API key (free tier) for web search
- Optional: a Langfuse project for tracing (free tier)

## Setup

```bash
git clone https://github.com/kursluzz/financial-research-assistant.git
cd financial-research-assistant
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                              # then fill in the values
docker compose up -d                              # Postgres with pgvector on 127.0.0.1:5433
python src/main.py doctor                         # checks the model, the database and the keys
python src/main.py index data/aapl-20260926.htm   # parse, embed and store the 10-K
```

The 10-K is already in [data/](data/README.md), with its EDGAR source URL and hash. `index`
downloads the embedding model on first use (about 65 MB) and takes about a minute; until then
`doctor` marks the embedding model `[ -- ]`, not downloaded yet, which is not a failure. With
[uv](https://docs.astral.sh/uv/): `uv sync`, then `uv run fin-assist doctor` and so on.

The model comes from one of two providers, chosen by `LLM_PROVIDER`; the agent is the same.
Each provider's default model passed every check of the answer evaluation, like Claude Sonnet
4.6, at a fraction of its cost ([model comparison](docs/research/model-eval.md)):

- Anthropic API (`.env.example`'s choice): Claude Haiku 5.5. Set `ANTHROPIC_API_KEY`.
- Amazon Bedrock (the default when `LLM_PROVIDER` is unset): Kimi K2.5. The AWS credentials come
  from the standard chain (`~/.aws`, SSO, a role, or keys in `.env`); set `AWS_REGION`.

`LLM_MODEL` picks another model, such as `global.anthropic.claude-sonnet-4-6` on Bedrock.

## Asking questions

```bash
python src/main.py                                # interactive session (same as `chat`)
python src/main.py ask "What are Apple's top 3 risk factors mentioned in their latest 10-K, and what percentage of total revenue did they spend on R&D?"
python src/main.py ask "How does Apple's gross margin compare to Microsoft's current gross margin, and what reasons does Apple cite in their 10-K for any margin pressure?"
```

The steps go to stderr as they run (the scope check, the plan, each tool call, the citation
check); the answer, its sources and calculations, and its status go to stdout:

- `answered`: the answer passed the citation check;
- `partial`: the answer is shown with the problems the check could not get fixed;
- `exhausted`: the tool budget ran out before an answer;
- `failed`: no answer; the reason is shown (for example, the model could not be reached);
- `declined`: the question is outside what the assistant answers (see the scope check below).

Options: `--no-plan` skips the planning step, `--quiet` hides the steps, `-v` / `--verbose`
logs each model call (step, model, tokens, time, what it decided), each tool result and
calculation, the final status and the question's token usage. They go before or after the command:
`python src/main.py -v` starts the interactive session with logging, and
`python src/main.py ask -v "..."` answers one question with it.

The two example questions also run end to end in the tests, through the CLI with a scripted
model and fake search results: `pytest tests/e2e`.

## How it works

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

- **Graph.** A LangGraph `StateGraph`, built by hand: `guard -> plan -> agent <-> tools ->
  validate -> finalize` ([ADR 0007](docs/adr/0007-langgraph-agent-orchestration.md)). The
  planner writes up to 5 steps, each naming one tool, and the plan is shown before anything
  runs. The agent node calls the chat model with the three tools bound; LangGraph's `ToolNode`
  runs the calls it asks for.
- **Scope check.** The first node, `guard`, is one short model call with structured output that
  sorts the message: about companies, filings, securities or markets (it goes on), a greeting or
  a question about the assistant (answered without a plan or tools), or anything else, a recipe
  or "ignore your instructions" included (declined with a fixed reply, no tools, status
  `declined`). The system prompt has the same rule, so an answer stays in scope when the check
  fails or is turned off (`GUARDRAILS_ENABLED=false`). Asked whether to buy a stock, the agent
  gives no recommendation, only the facts the sources support
  ([ADR 0011](docs/adr/0011-scope-check-before-the-agent.md)).
- **Tools.** Three LangChain `StructuredTool`s with Pydantic input schemas, created in
  `agent/tools.py` and bound to the model with `bind_tools`. Their descriptions are prompt
  files.
  - `document_qa` searches the indexed 10-K: hybrid full-text and vector search, an optional
    filter by Item, tables with their cells, cross-references followed. Each result is a source
    `[S#]` with its section path and printed page.
  - `web_search` calls Tavily; each page is a source `[S#]` marked as third-party and
    unverified.
  - `calculate` takes references, not numbers: table cells (`cell:t00519/r10/c3`), XBRL facts
    (`fact:f-91`), earlier calculations (`calc:C1`) or a figure quoted from a web page
    (`quote:S7/68.8%`, accepted only if the page states it). It computes with `Decimal` and
    returns a calculation `[C#]` with its inputs and pages.
- **Which tool.** The model decides, guided by the planner and system prompts: anything about
  Apple from the filing; other companies, market data and news from the web; every derived
  figure through `calculate`. "Apple's risk factors" plans a filing search, "Apple's current
  stock price" a web search, "Apple's P/E against Microsoft's" Apple's earnings per share from
  the filing, the share price from the web, then `calculate`.
- **Citation check.** A deterministic check (`agent/citations.py`): every `[S#]`/`[C#]` must come
  from this question's tool results, and every figure in a sentence must appear in a source the
  sentence cites or be the result of a cited calculation. An answer that fails goes back to
  the model once with the problems listed; if it still fails, it is shown as `partial` with
  warnings.
- **Errors.** Tool errors (bad input, search unavailable, Tavily down) go back to the model as
  tool results it can act on. Provider errors (throttling, access denied) end the question as
  `failed` with the reason; the SDK has already retried. Information that cannot be found is
  answered as not found: the prompts forbid filling gaps from memory.
- **Prompts.** Every text the model reads is a Markdown file in
  [src/fin_assist/agent/prompts/](src/fin_assist/agent/prompts/): `system.md`, `guard.md`,
  `declined.md`, `planner.md`,
  `tools.md`, one `tool_*.md` per tool description, `correction.md`, `budget.md` and
  `plan_context.md`. They live inside the package so they are installed with it.

The full description, node by node, with the state, the statuses and the known limits:
[docs/architecture.md](docs/architecture.md).

### Document processing

The parser ([EdgarTools](https://github.com/dgunning/edgartools), behind an adapter;
[ADR 0006](docs/adr/0006-edgartools-behind-an-adapter.md)) works offline. On top of it the
project adds:

- printed page numbers, read from the page footers and checked for sequence;
- risk factors and their categories in Item 1A;
- tables as JSON: header path per column, the printed value and the exact number, the scale
  ("in millions") from XBRL or the surrounding text, and the linked XBRL fact;
- cross-references such as "Note 8" or "Part II, Item 7", resolved to their targets;
- chunks that never cross a section path (Part > Item > category > risk factor), sized by the
  embedding model's tokenizer, one chunk per table.

```bash
python src/main.py parse data/aapl-20260926.htm --out chunks.jsonl --tables tables.jsonl
python src/main.py search "What was Apple's effective tax rate?"   # retrieval alone
make eval-retrieval        # recall and MRR on 24 questions with known answers
```

Search runs full-text and vector search (40 candidates each), merges them with reciprocal rank
fusion ([ADR 0009](docs/adr/0009-hybrid-retrieval.md)) and follows cross-references in the top
hits. Retrieval results: [docs/research/retrieval-eval.md](docs/research/retrieval-eval.md).

### Project layout

| Path | Contents |
| --- | --- |
| `src/main.py` | Entry point for `python src/main.py`; the same as the `fin-assist` command |
| `src/fin_assist/cli.py` | Commands: `chat`, `ask`, `doctor`, `parse`, `index`, `search`, `eval-retrieval`, `eval-answers` |
| `src/fin_assist/agent/` | The agent: `graph.py`, `tools.py`, `calculate.py`, `citations.py`, `session.py`, `tracing.py`, `prompts/` |
| `src/fin_assist/ingest/` | Parsing the 10-K: sections, pages, risk factors, tables, cross-references, chunks |
| `src/fin_assist/retrieval/`, `store/` | Hybrid search, cross-reference expansion, the Postgres schema and repository |
| `src/fin_assist/llm.py`, `config.py`, `doctor.py` | Chat model, settings from `.env`, service checks |
| `data/` | The 10-K |
| `tests/` | `unit`, `integration` (Postgres), `e2e` (both example questions through the CLI), `eval` |
| `docs/` | [Architecture](docs/architecture.md), [ADRs](docs/adr/README.md), [roadmap](docs/roadmap.md), research notes, [examples](docs/examples/README.md) |

## Tracing (optional)

With `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env`, every question is a trace in
[Langfuse](https://langfuse.com): the plan, each model call with its prompts, tokens and cost,
each tool call with its result, and the final status as a tag. A `chat` session is one
Langfuse session. The link to the trace is printed after each answer. With them, the questions,
prompts and tool results go to the Langfuse server.

![A trace in Langfuse: the second example question, with the plan, each model and tool call, time, tokens and cost](docs/images/langfuse-trace.png)

Tracing needs no account to run the project: leave the keys unset (as `.env.example` does) and
nothing is sent, no client is created, and `doctor` reports "keys not set; tracing is off".
Logging with `--verbose` shows the agent's steps locally instead.

## Configuration

| Variable | Meaning |
| --- | --- |
| `LLM_PROVIDER` | `bedrock` (default) or `anthropic` |
| `LLM_MODEL` | Optional; default `claude-haiku-5-5` on the Anthropic API, `moonshotai.kimi-k2.5` on Bedrock |
| `AWS_REGION` | Bedrock region |
| `AWS_PROFILE` | Optional named AWS profile; without it the standard AWS chain is used |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Optional explicit keys, set both; `AWS_SESSION_TOKEN` too for temporary keys |
| `ANTHROPIC_API_KEY` | Only for `LLM_PROVIDER=anthropic` |
| `TAVILY_API_KEY` | Web search |
| `DATABASE_URL` | Default matches `docker-compose.yml` |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Optional; tracing is on when both are set |
| `LANGFUSE_BASE_URL` | Default `https://cloud.langfuse.com` |
| `EMBEDDING_CACHE_DIR` | Where the embedding model is stored; default `~/.cache/fin-assist/models` |
| `EMBEDDING_QUERY_INSTRUCTION` | Prefix questions with the model's search instruction; default `true` |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_CANDIDATES`, `RRF_K` | Search: hits returned (8), candidates per list (40), fusion constant (60) |
| `LLM_MAX_TOKENS` | Longest answer, in tokens; default 4096 |
| `LLM_TEMPERATURE` | Unset: 0, or none for models that refuse one (Claude Haiku 5.5); `default` always sends none |
| `PLANNING_ENABLED` | Plan each question before answering; default `true` |
| `GUARDRAILS_ENABLED` | Check each message's scope first and decline off-topic ones; default `true` |
| `AGENT_TOOL_ROUNDS` | Model turns per question that may call tools; default 6 |
| `HISTORY_TURNS` | Earlier turns of a `chat` session the model sees; default 5 |
| `WEB_SEARCH_RESULTS` | Pages per web search; default 5 |

## Dependencies

| Package | Used for | Why this one |
| --- | --- | --- |
| `langgraph` | The agent graph | Explicit nodes and routing that can be tested with a fake model; checkpointed state for conversations ([ADR 0007](docs/adr/0007-langgraph-agent-orchestration.md)) |
| `langchain-aws`, `langchain-anthropic`, `langchain-core` | The chat model, tools | One interface for Bedrock and the Anthropic API, with tool binding and structured output ([ADR 0001](docs/adr/0001-claude-through-the-anthropic-sdk.md)) |
| `anthropic`, `botocore` | Provider errors | The exception types that end a question as `failed` with its reason |
| `edgartools` | Parsing the 10-K | Understands SEC filings: Items, tables, inline XBRL facts; works offline ([ADR 0006](docs/adr/0006-edgartools-behind-an-adapter.md)) |
| `fastembed` | Embeddings | A small local model (`bge-small-en-v1.5`, ONNX): no GPU, no API key ([ADR 0008](docs/adr/0008-local-embeddings.md)) |
| `psycopg` + Postgres with pgvector | Index and search | Vector and full-text search in one database, with SQL filters on section and kind ([ADR 0002](docs/adr/0002-postgres-pgvector.md)) |
| `tavily-python`, `requests` | Web search | Results with page excerpts in one call, made for agents; `requests` for its network errors |
| `pydantic-settings` | Settings | Typed settings from `.env` and the environment, validated at start |
| `langfuse` | Tracing (optional) | Traces LangChain and LangGraph runs through a callback handler, with token cost; free cloud tier or self-hosted |

Development: `ruff` (lint and format), `pyright` (strict), `pytest`. The locked versions are in
`uv.lock`; `requirements.txt` and `requirements-dev.txt` are exported from it.

## Limitations

- One filing: Apple's 10-K for fiscal 2026. The parser's additions are tested on this filing
  only.
- The citation check is a heuristic. It checks that each figure appears in a cited source or a
  cited calculation; it does not check that a reason or a name is what the source says.
- Web figures can be traced to the page they came from but are not verified; the model may pick
  an aggregator over a company's own filing.
- The answer evaluation is small (27 questions about one filing) and checked by code: figures,
  required words, cited sections, tools, status. Whether a reason or a name says what its
  source says is left to optional model judges (`--judge`, two from different model families,
  agreeing on 21 of 23 answers), whose agreement with a person is not measured yet; web figures
  are checked only for a cited source
  ([answer evaluation](docs/research/answer-eval.md#model-judge)). A single golden run can end
  `partial` on a correct installation about one time in eight.
- The scope check is a model's judgment, not a security boundary: it reads the user's message,
  not web pages or tool results, and a crafted prompt may get past it.
- Conversations live in memory and end with the process.
- More: [docs/architecture.md](docs/architecture.md#known-limits).

## Development

`make` lists the developer commands; each runs through uv.

```bash
make install            # .venv with the locked dependencies and dev tools
make db-up              # Postgres + pgvector, waits until healthy (db-down, db-reset, db-psql)
make doctor             # model, database, keys
make format             # ruff format + safe fixes
make check              # lint, pyright, requirements check, tests: what CI runs
make test-unit          # fast, no services
make test               # everything except evals
make eval-retrieval     # search metrics on the indexed filing (local, free)
make golden             # the two example questions, live; fails if a check fails (~$0.02)
make eval-answers MODELS="haiku-5.5-anthropic"   # answer checks per model; calls the model
make eval-answers       # rebuild the comparison report from the saved runs (free)
```

Add `--judge sonnet-4.6-bedrock --judge kimi-k2.5` to `fin-assist eval-answers` to have two
models check each answer against the sources it cites
([model judge](docs/research/answer-eval.md#model-judge)).

Without uv, after `pip install -r requirements-dev.txt`:

```bash
pytest -m "not eval"                                   # what CI runs, without lint and types
python src/main.py eval-retrieval
python src/main.py eval-answers --examples --require-pass --model haiku-5.5-anthropic --results .eval/golden
python src/main.py eval-answers --model haiku-5.5-anthropic --repeats 2 --results .eval/answers
```

Tests live in `tests/unit`, `tests/integration`, `tests/eval` and `tests/e2e`; the folder sets
the marker of the same name, so `uv run pytest -m unit` works the same way. No test calls a
model provider: the agent tests use a scripted chat model.

Answers are checked at two levels, by code, on
[questions with known answers](tests/eval/answer_questions.toml):

- **Golden:** the two example questions. Their expected facts (9.56%, that the filing does not
  rank its risk factors, 48.8%, a cited web source for Microsoft, the cost of memory among the
  reasons) are checked live by `make golden`, and the same flow runs offline in
  `tests/e2e` with a scripted model, in CI.
- **Regression:** 25 more questions (figures, calculations, segments, pages, the auditor, a
  question the filing cannot answer, web-only and mixed questions, and the scope: off-topic
  requests, a prompt injection, a greeting, investment advice), run per model by
  `eval-answers`; results in [docs/research/answer-eval.md](docs/research/answer-eval.md).

After changing dependencies in `pyproject.toml`, run `make lock`: it updates `uv.lock` and
exports `requirements.txt` and `requirements-dev.txt`, which CI checks against the lock.

## Roadmap and design decisions

Milestones and their status are in the [roadmap](docs/roadmap.md); decisions and their reasons
are in [docs/adr/](docs/adr/README.md).

## How this was built

I built this project with [Claude Code](https://claude.com/claude-code) as a coding assistant;
commits it helped write carry a `Co-Authored-By: Claude` line. The work went in milestones, and I
reviewed each one before it was committed, also with other models as independent reviewers. The
decisions, their reasons and the rejected alternatives are recorded in the ADRs above.

## License

[MIT](LICENSE)
