# Architecture decision records

Each file records one decision: the context, what was decided, what it costs, and what was rejected.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-claude-through-the-anthropic-sdk.md) | Claude through LangChain chat models; Amazon Bedrock by default, the Anthropic API as a switch | Accepted, revised; default model revised by 0010 |
| [0002](0002-postgres-pgvector.md) | Postgres with pgvector, run by Docker Compose | Accepted |
| [0003](0003-own-tool-use-loop.md) | Our own tool-use loop, no agent framework | Superseded by 0007 |
| [0004](0004-packaging-and-layout.md) | One installable package, `python src/main.py` kept; uv for development, pip supported | Accepted |
| [0005](0005-python-version-support.md) | Python 3.11 or newer; CI tests the oldest and the newest | Accepted |
| [0006](0006-edgartools-behind-an-adapter.md) | EdgarTools for parsing, behind an adapter | Accepted |
| [0007](0007-langgraph-agent-orchestration.md) | LangGraph for agent orchestration | Accepted |
| [0008](0008-local-embeddings.md) | Local embeddings with fastembed (bge-small-en-v1.5) | Accepted |
| [0009](0009-hybrid-retrieval.md) | Hybrid retrieval with rank fusion and one level of cross-references | Accepted |
| [0010](0010-default-models-from-the-answer-evaluation.md) | Default models: Kimi K2.5 on Bedrock, Claude Haiku 5.5 on the Anthropic API | Accepted |
| [0011](0011-scope-check-before-the-agent.md) | A scope check before the agent: off-topic questions declined, no investment advice | Accepted |
