# KnowledgeForge

A document intelligence workspace for evidence-grounded question answering. The project builds a reproducible RAG pipeline from PDF ingestion through hybrid retrieval, reranking, cited answers and evaluation.

## Planned stack

- FastAPI, Python, SQLAlchemy and Alembic
- PostgreSQL with pgvector and full-text search
- Next.js, TypeScript and Tailwind
- Background jobs for ingestion; provider abstractions for embeddings and generation
- Docker Compose, pytest and frontend checks

## Development

Work on feature branches, run checks locally, review changes and merge only after verification. See [roadmap](docs/roadmap.md) for progress and acceptance criteria and [architecture](docs/architecture.md) for decisions.

## Foundation setup

Requirements: Docker with Compose, Python 3.12+, uv, Node.js 26 LTS and pnpm 12.

From the repository root:

```bash
cp .env.example .env
docker compose up -d db
cd backend
uv sync
uv run alembic upgrade head
uv run pytest
uv run ruff check .
uv run uvicorn app.main:app --reload
```

API: http://127.0.0.1:8000/health and /health/ready.

Run the ingestion worker in another terminal so uploaded PDFs are processed:

```bash
cd backend
uv run python -m app.worker
```

In a third terminal, start the frontend:

```bash
cd frontend
pnpm install
pnpm lint
pnpm typecheck
pnpm build
pnpm dev
```

Web: http://localhost:3000. The frontend proxies API requests through a same-origin Next.js route to FastAPI, avoiding browser CORS configuration. The proxy defaults to http://127.0.0.1:8000; set KNOWLEDGEFORGE_API_URL in frontend/.env.local if the backend runs elsewhere. The database uses host port 5435 by default. Adjust both POSTGRES_PORT and DATABASE_URL in .env if needed.

## Implemented capabilities

- Workspace-scoped PDF ingestion and page-aware chunking.
- Background document processing and status tracking.
- Vector search using PostgreSQL and pgvector.
- Hybrid retrieval using full-text search and reciprocal rank fusion.
- Optional cross-encoder reranking.
- Grounded answer generation with page-level citations.
- Insufficient-evidence abstention.
- Persistent conversations with ordered message history.
- Google OpenID Connect sign-in with revocable server-side sessions.
- Per-user workspace ownership and isolation across document, PDF, search, and conversation routes.

## Grounded assistant

KnowledgeForge supports both stateless question answering and persistent
conversations using a locally hosted language model.

See [Grounded assistant](docs/grounded-assistant.md) for model configuration,
API endpoints, verification results and current limitations.

## Deployment

The free-tier deployment architecture and provider setup are documented in
[Free-tier deployment](docs/free-tier-deployment.md). The hosted stack uses Render, Neon PostgreSQL-backed PDF storage, Gemini embeddings, and Groq answer generation. Google sign-in and workspace-level ownership enforcement are implemented on the authentication branch; see the deployment guide for OAuth configuration and migration notes.

## Project status

Stages 1–6 are merged into main. Free-tier deployment preparation is in progress
on `feature/free-tier-deployment`. See the [roadmap](docs/roadmap.md) for progress.
