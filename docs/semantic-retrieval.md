# Semantic retrieval

## Setup

From the repository root, configure `EMBEDDING_API_KEY` in your untracked
.env file. Defaults are OpenAI-compatible API URL and text-embedding-3-small.
Set `EMBEDDING_BASE_URL` and `EMBEDDING_MODEL` for another compatible provider
that returns 1536-dimensional vectors. Never commit keys.

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run ruff check .
uv run pytest -v
```

The worker embeds new chunks during ingestion. Existing completed documents
can be backfilled after configuring the provider:

```bash
uv run python -m app.backfill
uv run python -m app.worker
```

Backfill only fills missing embeddings; changing models requires an explicit
re-embedding migration. Search filters by workspace, completed status and
embedding model. Cosine distance is lower for closer matches. Approximate
HNSW search may return fewer results with restrictive filters; evaluate
recall on realistic workspace sizes before tuning.

## Search

POST `/workspaces/{workspace_id}/search` with JSON:

```json
{"query": "What is the leave policy?", "limit": 5}
```

Each result includes document ID, filename, page number, chunk index, content
and distance. A missing workspace returns 404. Blank queries are rejected.
A provider or search failure returns 503.

## Baseline evaluation

Create a local JSON file with actual workspace and relevant document UUIDs:

```json
[
  {
    "workspace_id": "00000000-0000-0000-0000-000000000001",
    "query": "What is the leave policy?",
    "relevant_document_ids": ["00000000-0000-0000-0000-000000000002"]
  }
]
```

```bash
uv run python -m app.evaluate_retrieval path/to/cases.json --k 5
```

Replace the example IDs with real IDs. Include multiple questions with
independently labeled relevant documents, paraphrases and distractors.
The evaluator reports document-level recall@K, MRR@K and mean latency
(including query embedding). K is the number of retrieved chunks; duplicate
documents are collapsed before scoring. Record corpus, labels, model and
results before comparing with hybrid retrieval. Do not treat example cases
as measured benchmark results.
