# RAG Service

Python/FastAPI service that maintains the vector index and answers questions with grounded sources.

## Role in the system

- Builds and updates ChromaDB index entries from Knowledge service notes.
- Consumes note change events from RabbitMQ for incremental sync.
- Serves retrieval-augmented chat answers with source note references.
- Summarizes submitted conversation history separately from note retrieval.
- Reconciles the index every 15 minutes to repair changes the event path missed.
- Offers manual reconcile and rebuild for recovery.

## Periodic reconciliation

If an event keeps failing, for example while Ollama restarts, it ends up in the
dead-letter queue. To repair such gaps, the service reconciles 30 seconds after
startup and then every 15 minutes. Reconcile compares hashes, so it only
re-embeds notes that changed.

Repairs and changes in the dead-letter queue depth are logged as warnings.
Dead letters are not replayed; purge them once the cause is fixed. The e2e stack
turns reconciliation off so its checks test the event path alone.

## Main API

- `GET /api/v1/health`
- `POST /api/v1/chat/query`
- `POST /api/v1/index/reconcile`
- `POST /api/v1/index/rebuild`

FastAPI docs: `/docs`

## Conversation summaries

`POST /api/v1/chat/query` accepts up to 50 earlier messages (2,000 characters
each) besides the current question. When there is history, a short model call
decides whether the user wants a recap of the chat or an answer from the notes.
This works in any language, without a list of trigger phrases. A first question
skips that call.

Answers from notes use the latest 10 messages as context. A recap returns no
note sources and summarizes the chat in at most `RAG_CHAT_SUMMARY_MAX_CALLS`
model calls, carrying a running summary from one call to the next. If a long
chat does not fit, only its most recent part is summarized. A provider failure
returns an error, never a partial summary. Nothing is stored on the server.

## Key configuration

All variables are `RAG_`-prefixed.

- `RAG_KNOWLEDGE_BASE_URL`
- `RAG_OLLAMA_BASE_URL`
- `RAG_CHAT_PROVIDER=ollama|groq`
- `RAG_GROQ_API_KEY` (required when `RAG_CHAT_PROVIDER=groq`), `RAG_GROQ_BASE_URL`
- `RAG_CHAT_TIMEOUT_SECONDS` (default `60`): per request to Groq and Ollama
- `RAG_EMBEDDING_MODEL` (default `qwen3-embedding:0.6b`)
- `RAG_CHAT_MODEL` (default `qwen3:4b`)
- `RAG_CHAT_NUM_CTX` (default `4096`), `RAG_CHAT_NUM_PREDICT` (default `256`)
- `RAG_CHAT_SUMMARY_MAX_CALLS` (default `4`)
- `RAG_RECONCILE_INTERVAL_SECONDS` (default `900`, `0` turns it off),
  `RAG_RECONCILE_INITIAL_DELAY_SECONDS` (default `30`)
- `RAG_CHUNK_SIZE_TOKENS`, `RAG_CHUNK_OVERLAP_TOKENS`
- `RAG_RABBITMQ_ENABLED` + RabbitMQ host/queue settings
- `RAG_LOG_FORMAT=text|json`

## Run and test

From `rag-service`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[dev]"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Optional real-model checks for paraphrases and multi-topic summaries (local
Ollama with `qwen3:4b` must be running):

```powershell
$env:MNEMO_LIVE_CHAT_TESTS = "1"
.\.venv\Scripts\python.exe -m pytest tests\services\test_chat_summary_live.py -q
```
