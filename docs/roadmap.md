# KnowledgeForge roadmap

Status: Stage 1 in progress. No stage is complete until local verification and review.

## 1. Project foundation — in progress
Branch: `feature/project-foundation`

- [x] Repository structure and documentation (initial implementation)
- [x] FastAPI health and readiness endpoints (verification pending)
- [x] PostgreSQL + pgvector local infrastructure (verification pending)
- [x] Database migration and configuration (verification pending)
- [x] Next.js application shell (verification pending)
- [ ] Backend tests and frontend lint/typecheck/build
- [ ] Local verification and merge

## 2. Document ingestion — planned
Branch: `feature/document-ingestion`

- [ ] Workspace and document models
- [ ] PDF upload and original file storage
- [ ] Page-aware parsing, normalization and chunking
- [ ] Background jobs, status and failure handling
- [ ] Tests for upload and ingestion

## 3. Semantic retrieval — planned
Branch: `feature/semantic-retrieval`

- [ ] Embedding provider and versioned configuration
- [ ] Vector persistence and similarity search
- [ ] Workspace-scoped search endpoint
- [ ] Vector-only baseline and initial benchmark

## 4. Hybrid search and reranking — planned
Branch: `feature/hybrid-retrieval`

- [ ] PostgreSQL full-text search
- [ ] Reciprocal rank fusion and deduplication
- [ ] Cross-encoder reranking
- [ ] Compare retrieval configurations

## 5. Grounded assistant — planned
Branch: `feature/grounded-assistant`

- [ ] LLM provider interface and context selection
- [ ] Answers with resolvable page citations
- [ ] Insufficient-evidence abstention
- [ ] Conversation persistence and tests

## 6. Product interface — planned
Branch: `feature/knowledge-workspace`

- [ ] Workspace and document library
- [ ] Upload and processing status
- [ ] Chat and source viewer
- [ ] Responsive UI and error states

## 7. Evaluation, observability and deployment — planned
Branch: `feature/evaluation-observability`

- [ ] Curated benchmark and held-out cases
- [ ] Recall@K, MRR, faithfulness and citation checks
- [ ] Latency, token usage and tracing
- [ ] Reproducible results and deployment documentation

## Tracking rules

Update this file with each completed task, verification results and blockers. Do not mark a stage complete until its acceptance checks pass. Review each feature branch before merging to main.

## Verification log

- Foundation files committed on `feature/project-foundation`.
- Local execution, dependency lockfiles, migration, tests and build remain pending.
- No merge to main yet.

## Tooling convention

Use pnpm exclusively for Node.js dependencies and scripts, and uv for Python environments, dependencies and commands. Commit `frontend/pnpm-lock.yaml` and `backend/uv.lock` after local installation. Do not commit npm or Yarn lockfiles.

## Dependency refresh

Foundation dependencies refreshed to current stable lines before initial local installation. Resolve and verify with pnpm and uv; commit lockfiles after successful checks. TypeScript is constrained to the version range supported by the Next.js ESLint configuration.
