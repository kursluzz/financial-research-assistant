# 0002. Postgres with pgvector, run by Docker Compose

Status: Accepted

## Context

The 10-K is split into a few hundred chunks. Retrieval needs vector similarity, keyword matching
(exact figures and terms such as "Note 8"), and filters on metadata such as the section a chunk
belongs to.

## Decision

- Store chunks, their metadata and their embeddings in Postgres with the `pgvector` extension.
- `docker-compose.yml` runs `pgvector/pgvector:pg18`, published only on `127.0.0.1:5433`, so it
  does not clash with a Postgres already on port 5432.
- Development, tests and CI use the same image.

## Consequences

- One store answers vector search, full-text search (`tsvector`) and SQL filters on metadata in a
  single query, and the results can be joined with ordinary tables (sections, cross-references).
- Running the agent needs Postgres with pgvector: the Compose service by default, or any server
  named in `DATABASE_URL` (managed services such as Amazon RDS offer the extension). The extension
  must already be installed in that database, or the database user must be allowed to create it.
  `fin-assist doctor` reports when the database is not reachable or has no pgvector.
- Postgres full-text ranking (`ts_rank`) is not BM25; this matters little for one document.

## Alternatives

- **An embedded store (Qdrant local mode, Chroma, LanceDB)**: no Docker, but metadata filters and
  joins are weaker than in SQL.
- **A managed vector service**: an account and network dependency for a single document.
