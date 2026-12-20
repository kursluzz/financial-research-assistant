# Architecture decision records

Each file records one decision: the context, what was decided, what it costs, and what was rejected.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-claude-through-the-anthropic-sdk.md) | Claude through the Anthropic SDK; Amazon Bedrock by default, the Anthropic API as a switch | Accepted |
| [0002](0002-postgres-pgvector.md) | Postgres with pgvector, run by Docker Compose | Accepted |
| [0003](0003-own-tool-use-loop.md) | Our own tool-use loop, no agent framework | Accepted |
| [0004](0004-packaging-and-layout.md) | One installable package, `python src/main.py` kept; uv for development, pip supported | Accepted |
| [0005](0005-python-version-support.md) | Python 3.11 or newer; CI tests the oldest and the newest | Accepted |
| [0006](0006-edgartools-behind-an-adapter.md) | EdgarTools for parsing, behind an adapter | Accepted |
