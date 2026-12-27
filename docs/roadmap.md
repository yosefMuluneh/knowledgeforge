# KnowledgeForge roadmap

Status: Stages 1–3 complete and merged into main. Stage 4 in progress.

## 1. Project foundation — complete
Branch: `feature/project-foundation`

- [x] Repository structure and documentation (initial implementation)
- [x] FastAPI health and readiness endpoints
- [x] PostgreSQL + pgvector local infrastructure
- [x] Database migration and configuration
- [x] Next.js application shell
- [x] Backend tests and frontend lint/typecheck/build
- [x] Local verification

## 2. Document ingestion — complete
Branch: `feature/document-ingestion`

- [x] Workspace and document models (locally verified)
- [x] PDF upload and original file storage (locally verified)
- [x] Page-aware parsing, normalization and chunking (locally verified)
- [x] Background jobs, status and failure handling
- [x] Tests for upload and ingestion (34 tests passed)
- [x] Live API, worker and PostgreSQL chunk persistence verified with a two-page PDF

## 3. Semantic retrieval — complete
Branch: `feature/semantic-retrieval`

- [x] Embedding provider contract and configuration (37 tests passed locally)
- [x] Vector persistence, migration and backfill (verified with local Qwen3 0.6B, 1024 dimensions)
- [x] Workspace-scoped search endpoint and discovery endpoints (Swagger verified)
- [x] Vector-only benchmark runner, smoke cases and metric unit tests implemented
- [x] Run live benchmark and review results (Recall@2 1.0, MRR@2 1.0; two cases)

### Verification required
- Smoke benchmark passed locally; larger held-out evaluation remains Stage 7.

## 4. Hybrid search and reranking — implemented, verification pending
Branch: `feature/hybrid-retrieval`

- [x] PostgreSQL full-text search and GIN migration (local verification pending)
- [x] Reciprocal rank fusion and deduplication
- [x] Optional TEI cross-encoder provider (live verification pending)
- [x] Comparison benchmark and initial tests
- [ ] Run local migration, Ruff, pytest and live API checks
- [ ] Compare retrieval configurations on live corpus
- [ ] Verify optional reranker service and review before merge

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
- Standalone polling worker and status endpoint verified; Ruff passed and 34 tests passed (one Starlette test-client deprecation warning).
- Live two-page PDF ingestion verified: pending to completed, original storage key persisted, two chunks on pages 1 and 2 with expected text, no error message.

- Stage 3: local Qwen3 embedding provider, 1024-dimensional migration and two-chunk backfill verified; live search ranked the retrieval-related page first.
- Discovery endpoints and workspace-isolation tests added; Swagger verified, Ruff passed and 40 tests passed (one non-blocking Starlette deprecation warning).

- Vector benchmark: Ruff passed, 41 tests passed (one non-blocking Starlette warning). Live two-case smoke benchmark: Recall@2 1.0, MRR@2 1.0; latencies 1763.98 ms and 146.22 ms, mean 955.10 ms. Limited to two chunks; no steady-state latency or broader quality claim. Stage 3 merged via PR #1.

## Tooling convention

Use pnpm exclusively for Node.js dependencies and scripts, and uv for Python environments, dependencies and commands. Commit `frontend/pnpm-lock.yaml` and `backend/uv.lock` after local installation. Do not commit npm or Yarn lockfiles.

## Dependency refresh

Foundation dependencies refreshed to current stable lines before initial local installation. Resolve and verify with pnpm and uv; commit lockfiles after successful checks. TypeScript is constrained to the version range supported by the Next.js ESLint configuration.
