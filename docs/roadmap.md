# KnowledgeForge roadmap

Status: Stages 1–6 merged into main. Free-tier deployment preparation is in progress on `feature/neon-document-storage`.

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

## 4. Hybrid search and reranking — complete
Branch: `feature/hybrid-retrieval`

- [x] PostgreSQL full-text search and GIN migration
- [x] Reciprocal rank fusion and deduplication
- [x] Optional TEI cross-encoder provider
- [x] Comparison benchmark and automated tests
- [x] Live PostgreSQL retrieval and TEI reranking verification
- [x] Ruff and formatting checks passed; 50 tests passed
- [x] Two-query smoke benchmark documented with limitations
- [x] Merged into main

## 5. Grounded assistant — complete
Branch: `feature/grounded-answer-generation`

- [x] LLM provider interface and configuration
- [x] Context selection and source identifiers
- [x] Grounded answers with resolvable page citations
- [x] Insufficient-evidence abstention
- [x] Workspace-scoped answer endpoint
- [x] Conversation persistence and tests
- [x] Ordered message history and concurrent sequence allocation
- [x] Live verification with local Ollama and PostgreSQL

### Scope and limitations

- Conversation history is persisted but is not yet included in LLM prompts.
- Follow-up questions are currently answered independently.
- Citation validation checks source identifiers, not factual entailment.
- Broader answer quality and faithfulness evaluation remains Stage 7.

## 6. Product interface — complete
Branch: `feature/knowledge-workspace`

- [x] Workspace creation and switching
- [x] Document library, PDF upload and processing status
- [x] Safe document deletion with original-file and indexed-chunk cleanup
- [x] Per-document retrieval and chat source filtering
- [x] Persistent chat, rename/delete and conversation navigation
- [x] Citation viewer with retrieved source passages
- [x] Responsive desktop/mobile layout and API error handling
- [x] Frontend lint, typecheck, production build and local API verification
- [x] Merged through PR #3

## 7. Evaluation, observability and deployment — in progress
Branch: `feature/neon-document-storage`

- [ ] Curated benchmark and held-out cases
- [ ] Recall@K, MRR, faithfulness and citation checks
- [ ] Latency, token usage and tracing
- [x] PostgreSQL-backed persistent PDF storage adapter for hosted deployments
- [x] Gemini hosted embedding provider (1,024 dimensions)
- [x] Single-process ingestion worker mode for free web hosting
- [x] Render Docker deployment blueprint and environment documentation
- [x] Hosted storage uses the existing SQLAlchemy/PostgreSQL dependencies
- [x] Google OpenID Connect sign-in, revocable server-side sessions, and workspace ownership enforcement
- [ ] Add rate limiting, upload quotas, and abuse controls before unrestricted public exposure
- [x] Local backend/frontend checks and Docker image build
- [ ] Live Gemini provider integration tests and hosted deployment smoke tests
- [ ] Deploy to free providers and run production smoke tests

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

### Stage 5 verification

- Ruff lint and formatting checks passed; 82 tests passed.
- One non-blocking Starlette test-client deprecation warning.
- PostgreSQL migrations applied through `007_message_ordering`.
- Real database integration verified conversation creation, message ordering,
  JSONB citations and cross-workspace rejection.
- Six concurrent requests completed successfully with 16 unique,
  consecutive message sequence numbers across eight question/answer pairs.
- Temporary integration workspaces were deleted after verification.
- Live Qwen3 1.7B generation with hybrid retrieval returned a grounded
  answer citing the relevant page and an additional contextual page.
- An unsupported annual revenue question correctly abstained.
- Live conversation history and temporary conversation cleanup verified.

## Tooling convention

Use pnpm exclusively for Node.js dependencies and scripts, and uv for Python environments, dependencies and commands. Commit `frontend/pnpm-lock.yaml` and `backend/uv.lock` after local installation. Do not commit npm or Yarn lockfiles.

## Dependency refresh

Foundation dependencies refreshed to current stable lines before initial local installation. Resolve and verify with pnpm and uv; commit lockfiles after successful checks. TypeScript is constrained to the version range supported by the Next.js ESLint configuration.

- Replaced the hosted R2 requirement with PostgreSQL-backed PDF storage so the demo does not require a separate object-storage account or payment card. Original PDF bytes now persist in Neon alongside metadata and embeddings; monitor the shared database storage quota.
