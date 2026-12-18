# fin-assist: financial research assistant

A command-line agent that answers questions about Apple's 10-K filing. It searches the filing,
adds web search when the filing is not enough (current prices, competitors, news), does the
arithmetic in code, and cites a section and page for every claim.

> Work in progress. Setup and the database work; the document index and the agent come next.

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
make test-eval          # AI quality evals; cost money
```

Tests live in `tests/unit`, `tests/integration`, `tests/eval` and `tests/e2e`; the folder sets
the marker of the same name, so `uv run pytest -m unit` works the same way.

After changing dependencies in `pyproject.toml`, run `make lock`: it updates `uv.lock` and
exports `requirements.txt` and `requirements-dev.txt`, which CI checks against the lock.

## Design decisions

See [docs/adr/](docs/adr/README.md).

## How this was built

I built this project with [Claude Code](https://claude.com/claude-code) as a coding assistant;
commits it helped write carry a `Co-Authored-By: Claude` line. The work went in milestones, and I
reviewed each one before it was committed, also with other models as independent reviewers. The
decisions, their reasons and the rejected alternatives are recorded in the ADRs above.

## License

[MIT](LICENSE)
