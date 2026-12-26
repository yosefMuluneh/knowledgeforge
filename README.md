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

Foundation setup instructions will be added as the implementation is verified.
