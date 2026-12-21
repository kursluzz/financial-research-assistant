# fin-assist: financial research assistant

A command-line agent that answers questions about Apple's 10-K filing. It searches the filing,
adds web search when the filing is not enough (current prices, competitors, news), does the
arithmetic in code, and cites a section and page for every claim.

> Work in progress. Setup, the database and parsing of the filing work; the search index and the
> agent come next.

## Requirements

- Python 3.11 or newer
- Postgres with pgvector: Docker runs one with `docker compose up -d`, or set `DATABASE_URL`
  to your own server
- Access to Claude on Amazon Bedrock, or an Anthropic API key
- A Tavily API key (free tier) for web search

## Setup

```bash
git clone https://github.com/kursluzz/financial-research-assistant.git
cd financial-research-assistant
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then fill in the values
docker compose up -d          # Postgres with pgvector on 127.0.0.1:5433
python src/main.py doctor     # checks the model, the database and the Tavily key
```

With [uv](https://docs.astral.sh/uv/): `uv sync`, then `uv run fin-assist doctor`.

## Parsing the filing

The 10-K is in [data/](data/README.md). To see what the parser makes of it:

```bash
python src/main.py parse data/aapl-20260926.htm --out chunks.jsonl --tables tables.jsonl
```

It prints a summary (Items, tables, XBRL facts, risk factors, printed pages, diagnostics) and
writes one JSON object per chunk and per table. The parser
([EdgarTools](https://github.com/dgunning/edgartools), behind an adapter) works offline and
leaves the source file unchanged. On top of it the project adds:

- printed page numbers, read from the page footers and checked for sequence;
- page footers, kept out of the chunks;
- risk factors and their categories in Item 1A, scored from style and position;
- tables as JSON: header path per column, the printed value and the exact number, the scale
  ("in millions") from XBRL or the surrounding text, and the linked XBRL fact;
- cross-references such as "Note 8" or "Part II, Item 7", resolved to their targets;
- chunks within one section path (Part > Item > category > risk factor), one chunk per table.

## Indexing and search

```bash
python src/main.py index data/aapl-20260926.htm     # parse, embed, store in Postgres
python src/main.py search "What was Apple's effective tax rate?"
```

`index` embeds the chunks with a local model (`BAAI/bge-small-en-v1.5` through fastembed; about
65 MB, downloaded on first use into `EMBEDDING_CACHE_DIR`) and replaces any earlier copy of the
same filing. No chunk is truncated: chunks are sized with the model's tokenizer. Tables are
stored as JSON next to their chunks.

`search` prints the best chunks with their pages, section path and their rank in each list:

- full-text search and vector search each rank 40 candidates, and reciprocal rank fusion merges
  them ([ADR 0009](docs/adr/0009-hybrid-retrieval.md));
- references in the top hits ("Note 8", "Part II, Item 7") bring in up to 4 more chunks from the
  referenced section, each marked with the reference that led to it (`--no-expand` turns it off);
- `--section`, `--kind text|table` and `--mode fts|vector|hybrid` narrow or change the search.

`make eval-retrieval` measures search on a set of questions with known answers
([results](docs/research/retrieval-eval.md)).

## Configuration

| Variable | Meaning |
| --- | --- |
| `LLM_PROVIDER` | `bedrock` (default) or `anthropic` |
| `LLM_MODEL` | Optional; default Claude Sonnet 4.6 for the chosen provider |
| `AWS_REGION` | Bedrock region |
| `AWS_PROFILE` | Optional named AWS profile; without it the standard AWS chain is used |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Optional explicit keys, set both; `AWS_SESSION_TOKEN` too for temporary keys |
| `ANTHROPIC_API_KEY` | Only for `LLM_PROVIDER=anthropic` |
| `TAVILY_API_KEY` | Web search |
| `DATABASE_URL` | Default matches `docker-compose.yml` |
| `EMBEDDING_CACHE_DIR` | Where the embedding model is stored; default `~/.cache/fin-assist/models` |
| `EMBEDDING_QUERY_INSTRUCTION` | Prefix questions with the model's search instruction; default `true` |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_CANDIDATES`, `RRF_K` | Search: hits returned (8), candidates per list (40), fusion constant (60) |

## Development

`make` lists the developer commands; each runs through uv.

```bash
make install            # .venv with the locked dependencies and dev tools
make db-up              # Postgres + pgvector, waits until healthy (db-down, db-reset, db-psql)
make doctor             # model, database and Tavily key
make format             # ruff format + safe fixes
make check              # lint, pyright, requirements check, tests: what CI runs
make test-unit          # fast, no services
make test               # everything except AI evals, which call the model
make test-eval          # quality evals; answer evals call the model and cost money
make eval-retrieval     # search metrics on the indexed filing (local, free)
```

Tests live in `tests/unit`, `tests/integration`, `tests/eval` and `tests/e2e`; the folder sets
the marker of the same name, so `uv run pytest -m unit` works the same way.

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
