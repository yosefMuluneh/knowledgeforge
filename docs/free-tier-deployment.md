# Free-tier deployment

This is a portfolio/demo deployment, not a production SaaS service. The intended recurring infrastructure budget is $0. Free plans have quotas, cold starts, and no service-level guarantees.

## Architecture

- **Frontend:** Vercel Hobby, connected to the GitHub repository.
- **API:** Render free Docker web service, defined in `render.yaml`.
- **Database:** Neon Free PostgreSQL with pgvector enabled.
- **Original PDFs:** stored as binary data in Neon PostgreSQL; no separate object-storage account is required.
- **Embeddings:** Gemini API `gemini-embedding-001`, configured to return 1,024 dimensions to match the existing pgvector schema.
- **Answer generation:** Groq API using the OpenAI-compatible endpoint.
- **Ingestion:** one polling thread inside the single Render web-service process. The service must run one Uvicorn worker.

## Provider setup

### Neon

1. Create a Neon Free project and database.
2. Enable pgvector: `CREATE EXTENSION IF NOT EXISTS vector;`
3. Copy the pooled or direct PostgreSQL connection string into Render as `DATABASE_URL`. Prefer the pooled connection string for the application.
4. Keep SSL enabled (Neon connection strings normally include `sslmode=require`).

Neon Free currently includes 100 CU-hours per project/month, 1 GB database storage per project, 5 GB monthly public transfer, and scale-to-zero after five minutes of inactivity. Check the current plan limits before launch.

### PDF storage

The hosted deployment sets `STORAGE_BACKEND=postgres`. Original PDF bytes are stored in the `document_files` table in the same Neon database as document metadata, chunks and embeddings. This keeps files persistent across Render restarts without a separate object-storage provider or credentials. PDFs, extracted content and embeddings all consume the Neon database storage allowance, so keep the demo corpus small and monitor usage.

### Gemini and Groq

Create API keys and add them as Render secrets. Never prefix these variables with `NEXT_PUBLIC_` or put them in the frontend environment.

Gemini embeddings are configured for 1,024 dimensions to preserve compatibility with the current `vector(1024)` column. The embedding model identity changes from local Qwen, so documents must be re-ingested or re-embedded before semantic search can return results from the new provider. Do not mix vectors from different models.

Gemini API data-handling terms depend on the Google Cloud project's billing status, not only on whether a request uses free quota. Requests made through a project with an active billing account are treated as a Paid Service under Google's Gemini API terms, even when a free quota is available. For projects without active billing, the API is an Unpaid Service: submitted content and responses may be used to improve Google products, and human reviewers may process them. Do not submit sensitive, confidential, or personal information. Review the [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms) and current data-use terms for the project before enabling the provider.

### Render

1. Connect the GitHub repository and select the `main` branch after the deployment-preparation PR is merged.
2. Use the repository's `render.yaml` blueprint.
3. Set `DATABASE_URL`, `GEMINI_API_KEY` and `LLM_API_KEY`. The blueprint sets `STORAGE_BACKEND=postgres`; no R2 credentials are needed.
4. Deploy and check `/health/ready`.
5. Confirm the logs show the ingestion worker starting and the database connection succeeding.

The free web service sleeps after 15 minutes without inbound traffic, has an ephemeral filesystem, and can take about a minute to wake. Its 512 MB memory limit and service-initiated traffic policy also constrain workloads. Do not use local filesystem storage in this environment.

## Vercel

Import the repository into Vercel, set the project root to `frontend`, and configure:

- `KNOWLEDGEFORGE_API_URL`: the Render API URL, without a trailing slash.

Deploy the frontend only after the API is healthy.

## Local environment variables

See the root `.env.example` for local defaults and the cloud variables required for the hosted deployment. Run `uv lock` after dependency changes, then commit the updated `backend/uv.lock`.

## Known release blockers

- **Authentication and workspace ownership are not implemented.** Current API routes allow anonymous workspace, document, conversation, upload, and delete operations. Do not expose real or private documents. Before opening this deployment to arbitrary visitors, implement authentication and enforce user ownership on every workspace-scoped route. A portfolio demo must use synthetic documents only until then.
- Free services are not suitable for sensitive or important documents. Free service restarts can interrupt ingestion; the persisted pending job will be retried when the service is active again. Original PDFs share Neon storage with extracted content and embeddings.
- Gemini, Groq, Neon, Render, and Vercel free allowances and terms can change. Free usage is not an unconditional guarantee of zero charges.
- There is no managed backup/restore guarantee in this architecture. Keep a local export of any data that matters.

## Release smoke tests

1. Apply migrations and verify readiness.
2. Upload a small synthetic PDF and confirm it reaches `completed`.
3. Restart/redeploy the API and confirm the original PDF still opens from Neon after the API restarts.
4. Verify lexical and semantic search, citations, source passages, and PDF viewing.
5. Confirm a failed or interrupted ingestion remains recoverable.
6. Verify that anonymous users cannot access another user's data before public launch.
