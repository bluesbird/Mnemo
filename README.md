# Mnemo

**A personal knowledge hub for storing notes, generating AI summaries, and finding grounded answers from your own content.**

Mnemo is a self-hosted polyglot microservice application: the Knowledge service
manages source data, the RAG service builds a derived vector index, and the UI
provides note management and source-backed chat.

**Open the live demo**: https://mnemo-hub.duckdns.org

## System architecture

![Mnemo production deployment architecture](docs/assets/mnemo_architecture_diagram.png)

Mnemo is deployed on a self-hosted VPS with a same-origin web gateway. A separate
`vps-infra` stack runs Caddy independently of the application deployments. Caddy
handles HTTPS termination, while Nginx serves the UI and proxies API requests
to the Knowledge and RAG services over the private network.

The Knowledge service is the source of truth for notes and summaries in PostgreSQL.
The RAG service builds a ChromaDB index from note chunks, retrieves relevant
context and answers with references to the source notes.

User actions (CRUD, summarization, chat, and manual reconcile or rebuild) go over
HTTP through the UI proxy. The Knowledge service also publishes note-change and
rebuild events to RabbitMQ, which the RAG service uses to keep its index in sync.

In the deployment, Ollama generates embeddings and Groq generates summaries and
chat answers.

### Failure handling

| Failure | How it is handled |
| --- | --- |
| Crash between the database write and the event publish | Transactional outbox: the note and its event are committed in one transaction |
| Broker unavailable | The outbox retries with exponential backoff and deletes a row only after a publisher confirm |
| Duplicate or out-of-order delivery | Events only trigger a fetch of the note's current state; unchanged content is skipped by hash |
| Malformed or repeatedly failing event | Bounded retries, then the event goes to a dead-letter queue |
| Index drift, e.g. after dead-lettered events | Reconciliation every 15 minutes re-indexes or deletes only what differs |

## What this project demonstrates

- **Full-stack, polyglot development:** React/TypeScript, Java/Spring Boot, and
  Python/FastAPI working as separate services.
- **Reliable asynchronous integration:** database-backed transactional outbox,
  at-least-once RabbitMQ delivery, idempotent consumers, dead-letter handling,
  and reconciliation for recovery.
- **Grounded RAG:** versioned note indexing, semantic retrieval, and answers
  linked to their source notes.
- **Production-minded delivery:** containerized services, automated CI/CD, and
  a live HTTPS deployment with private backend services and bounded requests.

## Technology stack

| Area | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| Knowledge API | Java 25, Spring Boot 4, Spring Data JPA, Flyway |
| RAG API | Python 3.12+, FastAPI, ChromaDB, tokenizers |
| Data and messaging | PostgreSQL, RabbitMQ |
| AI | Ollama embeddings and local models; Groq generation in the public demo |
| Delivery | Docker Compose, Nginx, Caddy, GitHub Actions |

## See it in action

<p align="center">
  <img src="docs/assets/mnemo-notes-view.png" width="100%" alt="Mnemo notes view showing a note and its AI summary">
</p>
<p align="center">
  <img src="docs/assets/mnemo-chat-view.png" width="100%" alt="Mnemo chat showing grounded answers with linked source notes">
</p>

## Design decisions and trade-offs

- **Three services for a small app.** A single service would be enough for a
  100-note demo. The split is deliberate: it is where I practise reliable
  asynchronous integration across a Java/Python boundary.
- **Events trigger, they don't carry data.** The RAG service always fetches the
  note's current state, so duplicates and out-of-order events are harmless.
- **The index is disposable.** Notes and summaries live in PostgreSQL; the vector
  index can always be rebuilt from them.

Known limits:

- The demo is anonymous and shared. Database reset is the only authenticated
  operation, and there is no multi-user model.
- Concurrent edits to the same note are last-write-wins.
- Reconcile and rebuild are public so they can be tried in the demo; a rebuild
  empties the index until it finishes.
- Deployment is a single VPS that builds images on the host, with no automatic
  rollback or backups.

## Service documentation

- [Knowledge service](knowledge-service/README.md)
- [RAG service](rag-service/README.md)
- [UI](ui/README.md)
- [Deployment and operations](deploy/README.md)

## Run locally

Prerequisites: Docker Compose and [Ollama](https://ollama.com). Pull the local
models, then start the full application from the repository root:

```sh
ollama pull qwen3-embedding:0.6b
ollama pull qwen3:4b
docker compose up -d --build
```

Open **http://localhost:5173**. Compose starts the UI, both APIs, PostgreSQL,
RabbitMQ, and starter data; Ollama runs on the host. See the
[deployment guide](deploy/README.md) for public hosting and operations.

## Testing

The CI workflow builds and tests the services and runs isolated cross-service
integration checks without downloading real AI models. Run the end-to-end
integration scenario locally with Docker Compose and Python 3.12+:

```sh
python tests/e2e/run.py
```

See the [evaluation snapshot](evaluation/README.md) and
[RAG sanity-check results](evaluation/results.md) for reproducibility details
and limitations.
