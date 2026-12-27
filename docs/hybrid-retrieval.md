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
