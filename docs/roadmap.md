# KnowledgeForge roadmap

Status: Stage 1 complete. Stage 2 in progress.

## 1. Project foundation — complete
Branch: `feature/project-foundation`

- [x] Repository structure and documentation (initial implementation)
- [x] FastAPI health and readiness endpoints
- [x] PostgreSQL + pgvector local infrastructure
- [x] Database migration and configuration
- [x] Next.js application shell
- [x] Backend tests and frontend lint/typecheck/build
- [x] Local verification

## 2. Document ingestion — in progress
Branch: `feature/document-ingestion`

- [x] Workspace and document models (locally verified)
- [x] PDF upload and original file storage (locally verified)
- [x] Page-aware parsing, normalization and chunking (locally verified)
- [ ] Background jobs, status and failure handling
- [ ] Tests for upload and ingestion (33 tests passed; worker verification pending)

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

- Foundation implementation committed on `feature/project-foundation`.
- PostgreSQL and pgvector verified locally; Alembic migration applied.
- FastAPI health and readiness endpoints passed.
- Backend pytest and Ruff checks passed.
- Frontend lint, typecheck and production build passed.
- ESLint peer dependency conflicts resolved using ESLint 9.
- uv and pnpm lockfiles committed.
- Foundation verified and merged into main.
- Stage 2 models, storage, upload and failure handling: 20 tests passed; Ruff passed.
- PDF extraction and page-aware chunking verified; 30 tests passed.
- Ingestion service and retry transitions verified; 33 tests passed.
- Standalone polling worker and status endpoint implemented; verification pending.

## Tooling convention

Use pnpm exclusively for Node.js dependencies and scripts, and uv for Python environments, dependencies and commands. Commit `frontend/pnpm-lock.yaml` and `backend/uv.lock` after local installation. Do not commit npm or Yarn lockfiles.

## Dependency refresh

Foundation dependencies refreshed to current stable lines before initial local installation. Resolve and verify with pnpm and uv; commit lockfiles after successful checks. TypeScript is constrained to the version range supported by the Next.js ESLint configuration.
