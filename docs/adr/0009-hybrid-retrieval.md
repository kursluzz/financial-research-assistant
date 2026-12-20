# 0009. Hybrid retrieval with rank fusion and one level of cross-references

Status: Proposed

## Context

Questions about a 10-K mix wording and exact tokens. "Why did the effective tax rate rise?" is a
matter of meaning; "45,765", "Note 8" or "Epic Games" are exact strings that a small embedding
model blurs. Answers also hide behind references: an MD&A paragraph says "refer to Note 8", and
the explanation is in the note.

## Decision

- **Two lists, one query.** Full-text search (`tsvector`, `english` configuration, `ts_rank_cd`)
  and vector search (cosine distance) each take their 40 best chunks under the same filters.
- **OR, not AND.** The question becomes an OR of its lexemes, built from `to_tsvector` with each
  lexeme quoted; `plainto_tsquery` and `websearch_to_tsquery` require every word and find nothing
  for most questions. A question of stop words gives no full-text list, and the vector list
  answers alone.
- **Reciprocal rank fusion** (k = 60) merges the lists by rank, since their scores are not
  comparable. Every hit keeps its rank in each list, so a ranking can be explained. The fusion
  runs in Python over the candidates of one SQL query.
- **Exact search**, no approximate index: at a few hundred chunks a scan takes milliseconds, and
  filters cannot cut recall the way they do after an approximate search.
- **Filters**: section ids, chunk kind (text or table), and a section path prefix.
- **Cross-reference expansion, one level.** For each reference in the top hits ("Note 8", "Part
  II, Item 7"), the same question is searched within the referenced scope: a note is the chunks
  under its heading, an Item the whole Item. Each reference adds at most 2 chunks that are not
  already hits, at most 4 in all, in the order of the hits that refer to them. An added chunk
  records `via`: which hit and which reference led to it. Added chunks are not expanded again.
- Defaults are settings: `RETRIEVAL_TOP_K=8`, `RETRIEVAL_CANDIDATES=40`, `RRF_K=60`.

## Consequences

- On the evaluation questions, fusion beats either list alone: recall@8 is 0.96 against 0.85 for
  each list, MRR 0.83 against 0.54 (full text) and 0.71 (vectors).
- `fin-assist search` prints each hit with both ranks, its pages and its `via`, which makes
  ranking problems visible without a debugger.
- Expansion changed no metric on the current questions: the chunks it adds were already in the
  top 8 or were not targets. It adds up to 4 chunks of context per question, and its value
  depends on questions that need the referenced text; those belong in the question set.
- Full-text ranking is not BM25 (ADR 0002), and the `english` stemmer splits some tokens
  ("per-share" is one lexeme). Fusion makes both matter less.

## Alternatives

- **Vector search only**: misses exact figures and names; recall@8 0.85 on the evaluation.
- **Weighted score sum**: needs normalised scores and a tuned weight; RRF has one robust
  constant.
- **A reranker model**: another model to download and run per question; worth measuring if the
  evaluation shows ordering problems that fusion cannot fix.
- **Following references recursively**: more context, but cycles and drift; one level covers the
  "refer to Note N" pattern of the filing.
