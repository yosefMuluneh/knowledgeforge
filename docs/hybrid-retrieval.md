# Hybrid retrieval — Stage 4

## Design

Keep the semantic endpoint unchanged. Add lexical and hybrid retrieval with the same workspace scope, result identity and pagination/limit conventions as semantic retrieval.

1. PostgreSQL full-text search over chunk text using a matching text search configuration and GIN index. Use a migration and parameterized queries; handle empty or punctuation-only queries safely.
2. Retrieve candidates independently from vector and lexical search, each restricted to the requested workspace. Deduplicate by chunk ID.
3. Fuse ranks using reciprocal rank fusion: score = sum(1 / (k + rank)), with one-based ranks and default k=60. Use deterministic tie breaking. Never combine raw cosine and text ranking scores directly.
4. Add optional cross-encoder reranking behind a provider interface after fusion; keep the initial hybrid path usable without a reranker.
5. Extend the benchmark to compare semantic, lexical and hybrid on the same cases, reporting Recall@K, MRR@K and latency.

## Acceptance checks

- Exact keyword queries retrieve matching chunks.
- Conceptual queries continue to work through semantic retrieval.
- Fusion deduplicates overlapping candidates and handles empty lists.
- Workspace isolation is enforced in both candidate queries.
- Existing semantic endpoint and tests remain unchanged in behavior.
- Ruff, pytest and live PostgreSQL integration checks pass.
- Record benchmark results and limitations before merging.

## Implementation and local verification

The lexical index is a GIN expression index over English `to_tsvector`; queries use
`websearch_to_tsquery` and `ts_rank_cd`. English stemming is not multilingual
search or exact substring matching. The index is maintained by PostgreSQL.
Semantic search uses the configured embedding model; lexical search does not require
an embedding. Hybrid retrieval uses up to 100 candidates per retriever, RRF with
one-based ranks and k=60, and chunk ID tie breaking.

Apply migration and run checks from backend:

```bash
uv run alembic upgrade head
uv run ruff check .
uv run pytest -v
```

POST `/workspaces/{workspace_id}/search/hybrid` with
`{"query":"retrieval","limit":5,"mode":"hybrid"}`.
Set mode to `lexical` for lexical-only retrieval. The existing
`/workspaces/{workspace_id}/search` remains semantic-only.

Optional reranking: run a compatible Hugging Face Text Embeddings Inference
cross-encoder service and set `RERANKER_BASE_URL` to its base URL (no /rerank
suffix). Then pass `"rerank":true` in hybrid mode. The TEI adapter validates
scores and indices; configured reranking failures return 503 rather than silently
falling back. This service is not required for ordinary hybrid search.

Compare the same labeled cases using:

```bash
uv run python -m app.compare_retrieval --workspace-id <UUID> --cases benchmarks/smoke.json --k 2
```

Add `--rerank` only when the TEI service is configured and running.
The comparison reports per-case rankings, Recall@K, MRR@K and elapsed time.
Labels use filename and chunk index; filenames must be unique within the workspace.
Cold starts and fixed execution order can bias latency. Use a larger held-out
corpus for quality claims. Local verification and live reranker validation
remain pending.
