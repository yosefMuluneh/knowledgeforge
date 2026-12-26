# Architecture and decisions

## Product scope

Users upload PDFs into workspaces, ask questions over selected documents and receive answers with citations resolving to original pages. Begin with text PDFs; OCR and complex table extraction are later experiments.

## Proposed architecture

- Next.js frontend communicates with a FastAPI backend.
- PostgreSQL stores workspace, document, chunk, conversation and citation metadata; pgvector stores embeddings.
- Original PDFs live in local storage during development, behind a storage interface.
- Background workers handle parsing, chunking and embedding; job state is persisted.
- Retrieval combines dense vector search and PostgreSQL full-text search with reciprocal rank fusion, followed by cross-encoder reranking.
- Generation receives selected evidence and returns citations to stored chunks. It should abstain when evidence is insufficient.

## Initial experiments

Start with approximately 500-token chunks and 75-token overlap, preserving page and document metadata. Compare fixed, recursive and structure-aware chunking. These are hypotheses, not measured optimal values.

Compare vector-only, lexical-only, hybrid RRF and hybrid plus reranking on the same benchmark. Track Recall@K, MRR, latency, citation correctness and answer faithfulness.

## Scope boundaries

No billing, autonomous agents, audio/video ingestion or microservices in the initial MVP. Add complexity only when measurements justify it.

## Package management

Node.js: pnpm. Python: uv. Keep their respective lockfiles in version control.

## Dependency version policy

Start with current stable releases, not prereleases. Prefer the newest mutually compatible versions; keep TypeScript within the range supported by eslint-config-next. Pin the package manager and commit pnpm and uv lockfiles after verification. Review upgrades explicitly rather than floating production installs.
