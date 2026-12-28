# Grounded assistant

KnowledgeForge generates answers from workspace-scoped document retrieval,
with page-level citations and insufficient-evidence abstention.

## Pipeline

1. Validate the workspace and question.
2. Retrieve document chunks using lexical or hybrid search.
3. Optionally rerank hybrid results when configured.
4. Assign source identifiers such as S1 and S2.
5. Generate an answer using the retrieved evidence.
6. Validate cited source identifiers.
7. Return the answer and citation metadata, or abstain.

The answer endpoint is stateless. The conversation endpoint additionally
persists question/answer pairs and their citation metadata.

## Hybrid model configuration

KnowledgeForge uses a local-first generation strategy with an optional
Groq fallback. Local Ollama is attempted first; if its request fails or
exceeds the configured timeout, the same grounded prompt is sent to Groq.
If Groq is not configured, the application remains local-only.

Example configuration:

```env
# Local Ollama answer model
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen3:1.7b
LLM_API_KEY=ollama
LLM_TIMEOUT=20

# Remote Groq fallback
LLM_FALLBACK_ENABLED=true
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL=llama-3.3-70b-versatile
GROQ_API_KEY=your-groq-api-key
GROQ_TIMEOUT=45
```

Set `GROQ_API_KEY` in the root `.env` file. Do not commit the key.
The backend reads it server-side; it must not be exposed through frontend
environment variables or sent to the browser.

Get a Groq API key from the Groq Console. The remote provider is only
activated when a non-empty key is configured and fallback is enabled.

The local embedding configuration remains independent and continues to
use Qwen3 embedding 0.6B with 1024-dimensional vectors. Document ingestion
and query embedding therefore remain local; only the retrieved passages
and question are sent to Groq when fallback is used. Do not enable remote
fallback for workspaces whose document contents must remain on-device.

The local timeout is intentionally shorter than the previous 120-second
setting. If local inference does not complete within that window, the
request proceeds to Groq. The remote request has its own timeout. A local
request that times out at the client may take a short time to stop inside
Ollama, so fallback does not guarantee immediate release of local CPU/RAM.

Both providers receive the same evidence-constrained prompt. Existing
source-ID citation validation and insufficient-evidence abstention remain
in place regardless of which provider generates the answer.

Pull the local generation model:

```bash
ollama pull qwen3:1.7b
```

Optional reranking requires a configured TEI reranker.

## Stateless question answering

```http
POST /workspaces/{workspace_id}/ask
```

Example request:

```json
{
  "query": "What does the document say about retrieval?",
  "limit": 5,
  "mode": "hybrid",
  "rerank": false
}
```

The response contains:

- `answer`: generated answer or abstention message.
- `abstained`: whether evidence was insufficient.
- `citations`: source identifiers and document, chunk, filename and page metadata.

## Conversations

Create a conversation:

```http
POST /workspaces/{workspace_id}/conversations
```

List conversations:

```http
GET /workspaces/{workspace_id}/conversations
```

Ask a question and persist the exchange:

```http
POST /workspaces/{workspace_id}/conversations/{conversation_id}/ask
```

The request body matches the stateless ask endpoint. The response also
includes the conversation ID and both message IDs.

Retrieve ordered history:

```http
GET /workspaces/{workspace_id}/conversations/{conversation_id}/messages
```

## Persistence and ordering

Each successful conversation request stores a user message and an
assistant message in one transaction. Assistant messages retain
abstention status and citation metadata in JSONB.

A conversation row lock serializes sequence allocation after generation.
A unique constraint on conversation ID and sequence number prevents
duplicate positions. Concurrent requests are ordered by persistence,
not necessarily by arrival time.

Failed generation does not persist a partial exchange.

Conversation access is scoped to the workspace. This is not a substitute
for user authentication or authorization.

## Verification

- 82 automated tests passed before the hybrid provider change.
- Ruff lint and formatting checks passed before the hybrid provider change.
- PostgreSQL integration verified sequential and concurrent persistence.
- Six concurrent requests produced 16 consecutive messages including
  two earlier exchanges.
- Cross-workspace conversation access returned 404.
- Live Ollama generation returned a cited answer and abstained on an
  unsupported question.

## Limitations

- Stored history is not currently included in model prompts.
- Citation validation checks source identifiers, not factual entailment.
- The live model sometimes includes additional contextual citations.
- The smoke tests do not establish broad answer quality.
- Held-out evaluation and faithfulness measurement are planned for Stage 7.
