# 0008. Local embeddings with fastembed

Status: Accepted

## Context

Search needs an embedding for each of about 300 chunks once, and for each question. The model
access of the Bedrock account covers Claude only, and a second provider would add a key, a
network call per question and a cost. The chunks are English, short (median 109 tokens for text,
196 for tables) and few.

## Decision

- Embed locally with [fastembed](https://github.com/qdrant/fastembed) (ONNX Runtime, CPU), model
  `BAAI/bge-small-en-v1.5` (fastembed serves a quantized ONNX build): 384 dimensions, a 512-token
  window. The column is `vector(384)`, and each filing records the model that embedded it; search
  refuses a filing embedded with another model.
- The model is downloaded once into `EMBEDDING_CACHE_DIR` (default `~/.cache/fin-assist/models`,
  about 65 MB), not fastembed's default under `/tmp`. `fin-assist doctor` checks that it is there
  without downloading it.
- Nothing is truncated silently. Chunks are sized with the model's own tokenizer, special tokens
  included, and a text chunk over the window is split at indexing time. An input still over the
  window is reported in the indexing summary.
- A table chunk is embedded as a description: its section path, title, units, column headers and
  row labels, without the values. Numbers carry little meaning for an embedding; full-text search
  matches them exactly (ADR 0009).
- Questions and passages are embedded by separate calls (`query_embed`, `passage_embed`). The
  query instruction that BGE models document ("Represent this sentence for searching relevant
  passages: ") is a setting, `EMBEDDING_QUERY_INSTRUCTION`, on by default.

## Consequences

- Indexing takes about 20 seconds on a laptop CPU; a question embeds in milliseconds. After the
  first download nothing goes over the network.
- The small model is weaker than large hosted ones. The retrieval evaluation
  ([results](../research/retrieval-eval.md)) measures whether that matters here: on its questions
  vector search alone reaches recall@8 of 0.89, and hybrid search 0.96.
- The token counter is the tokenizer fastembed loads, reached through an attribute that is not
  public API. A test on the real model checks the counts; a fastembed upgrade can break it.
- The query instruction makes no difference to hybrid search (the same recall and MRR, 0.88)
  and finds one more target with vectors alone (recall@8 0.89 against 0.85). It stays on, as
  the model's documentation recommends, and stays a setting.

## Alternatives

- **Bedrock embeddings (Titan, Cohere)**: the same provider as the model, but a model access
  request, a network call per question and a cost per call.
- **sentence-transformers**: the same models, but PyTorch adds about 2 GB to the install.
- **A larger local model (bge-base, bge-large)**: 768 or 1,024 dimensions and slower indexing;
  worth trying with the same evaluation if recall falls short.
