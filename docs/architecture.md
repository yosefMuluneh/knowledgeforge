# Architecture and decisions

## Product scope

KnowledgeForge is a portfolio document-intelligence demo. Users upload synthetic/example PDFs into workspaces, ask questions over selected documents and receive evidence-grounded answers with page-level citations. It is not a production SaaS and must not be used for confidential documents until authentication and workspace ownership are implemented.

## Application architecture

- Next.js frontend communicates with a FastAPI backend through the same-origin proxy.
- PostgreSQL stores workspaces, documents, chunks, conversations and citation metadata; pgvector stores 1,024-dimensional embeddings.
- Original PDFs use local storage in development and a PostgreSQL `BYTEA`-backed `document_files` table in the hosted environment.
- Development runs a standalone ingestion worker. The free Render deployment runs one polling worker thread inside the single API process because free background workers are not available.
- Retrieval combines dense vector search and PostgreSQL full-text search with reciprocal rank fusion. Cross-encoder reranking remains optional and disabled in the free deployment.
- Answer generation uses Groq in the hosted environment. Gemini Embedding generates hosted vectors; local development continues to support the OpenAI-compatible Ollama endpoint.
- Gemini uses RETRIEVAL_DOCUMENT for indexed passages and RETRIEVAL_QUERY for query vectors. Provider/model identity is persisted with each vector; vectors from different embedding models are never mixed.

## Free-tier deployment decisions

- Frontend: Vercel Hobby.
- API: Render Free Docker web service (512 MB RAM, sleeps after inactivity, ephemeral filesystem).
- Database: Neon Free PostgreSQL with pgvector.
- Original PDF storage: Neon PostgreSQL (`BYTEA`), avoiding a separate object-storage provider.
- Embeddings: Gemini API.
- Generation: Groq API.
- Secrets remain server-side; no provider keys are exposed to browser code.

See [free-tier deployment](free-tier-deployment.md) for provisioning, environment variables, limitations and release checks.

## Security boundary

The current API does not authenticate users or associate workspaces with owners. Workspace IDs are identifiers, not authorization. A public deployment must not contain private documents or personal data. Before opening the app to arbitrary users, add authentication and enforce ownership on every workspace, document, search, conversation, citation and file route. Add request throttling and abuse controls before enabling unrestricted public uploads.

## Initial experiments

Start with approximately 500-token chunks and 75-token overlap, preserving page and document metadata. Compare fixed, recursive and structure-aware chunking. These are hypotheses, not measured optimal values.

Compare vector-only, lexical-only, hybrid RRF and hybrid plus reranking on the same benchmark. Track Recall@K, MRR, latency, citation correctness and answer faithfulness.

## Scope boundaries

No billing, autonomous agents, audio/video ingestion or microservices in the initial MVP. Add complexity only when measurements justify it.

## Package management

Node.js: pnpm. Python: uv. Keep their respective lockfiles in version control.

## Dependency version policy

Start with current stable releases, not prereleases. Prefer the newest mutually compatible versions; keep TypeScript within the range supported by eslint-config-next. Pin the package manager and commit pnpm and uv lockfiles after verification. Review upgrades explicitly rather than floating production installs.
