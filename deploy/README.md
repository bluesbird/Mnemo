# Deployment Compose

This Compose project is separate from the local-development stack in the
repository root. It keeps PostgreSQL, RabbitMQ and both application services
off host-published ports. The separate `vps-infra` stack runs Caddy on ports
80 and 443 and forwards HTTPS traffic to the UI's nginx server over the external
`deploy_proxy` network. Nginx serves the frontend and proxies API requests to Knowledge service and RAG service.
The UI is also available on `127.0.0.1:8081` for local diagnostics.

Both services expose Prometheus metrics for the `vps-infra` monitoring stack,
which scrapes them over this project's default network: Knowledge service at
`/actuator/prometheus` (Spring Boot Actuator; nginx does not proxy
`/actuator`), RAG service on port 9000 (`RAG_METRICS_PORT`). Neither is
published. Besides HTTP metrics, the RAG service reports its Groq calls and
tokens under the same names Spring AI uses in the Knowledge service
(`gen_ai_client_*`), and the dead-letter queue depth (`rag_dead_letter_messages`).

Set up `vps-infra` before starting this stack; its deploy script creates the
shared network. Mnemo neither starts Caddy nor manages its certificates or
Pixle's files. Updating Mnemo does not redeploy either Caddy or Pixle.

Point the domain's DNS A record to the VPS public IPv4
address and allow inbound TCP ports 80/443 through the host firewall and any
provider firewall. Caddy cannot issue certificates until the domain resolves
to that server and those ports are reachable.

## Resource limits

Rate limits, set in Nginx and turned off in the local Compose stack:

| What | Limit |
| --- | --- |
| Chat | 30 requests/minute per IP (burst 20) |
| Note summarization | 10 requests/minute per IP (burst 5) |
| Note writes (any non-GET request, including reset attempts) | 20 requests/minute per IP (burst 10) |
| Reconcile, rebuild | 1 request/minute each, across all users |
| Model-backed requests running at once | 2, across all users |
| Request size | 256 KiB |

Limits that apply everywhere:

| What | Limit |
| --- | --- |
| Notes in the shared collection | 100, including starter notes (HTTP 409 at the limit) |
| Note title / body | 70 / 5,000 characters |
| Chat question | 500 characters |
| Chat history per request | 50 messages |
| Chat answer | 256 tokens |
| Chat recap | 4 model calls; long chats are summarized from their most recent part |
| Note summary | 2,048 tokens in one call |

Groq reasoning is off for both services. An empty or incomplete summary returns
HTTP 502 and keeps the note's previous summary.

Caddy sets the client-IP header, and Nginx only trusts it from Caddy's fixed
address (`172.30.0.2`). Other containers get addresses from `172.30.0.128/25`,
so they cannot pose as Caddy. The proxy network belongs to `vps-infra`; do not
remove it when updating Mnemo.

## AI providers

Local development keeps Ollama for summarization, chat and embeddings; no Groq
key is needed. Deployment uses GroqCloud (`qwen/qwen3.8-27b`) for Knowledge service summarization
and RAG service answer generation. Knowledge service activates the `groq` Spring profile; RAG service sets
`RAG_CHAT_PROVIDER=groq`. Both read the same `GROQ_API_KEY` from `deploy/.env`
(mapped to `RAG_GROQ_API_KEY` for RAG service). Keys never belong in browser assets,
committed configuration or logs.

Groq receives the title/content of notes being summarized, and questions plus
retrieved note excerpts for RAG answers. Only use synthetic/non-sensitive data
in this public deployment.

All requests count against the shared Groq quota. A note summary is one request.
The first chat question is one request, follow-ups are two (one decides whether
the user wants a recap), and a recap adds up to four. An answer that cites
numbers missing from the notes costs one more request for a correction.
Failures are reported as errors; there is no retry or fallback to local models.
See the Groq account's Limits page for the current quota.

Embeddings remain on host Ollama (`qwen3-embedding:0.6b`) in both environments.
This preserves Chroma's embedding dimensions and indexing version; switching
generation providers needs no rebuild or data migration.

Ollama runs on the VPS host and is not managed by this Compose project. An
administrator must install Ollama using its official Linux installation
instructions before starting the application. RAG service connects through Docker's host
gateway, so a loopback-only Ollama listener is not sufficient.
Find the host's private Docker bridge address:

```sh
docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'
```

On the current VPS this is `172.17.0.1`. Use `sudo systemctl edit ollama` to
configure the listener and bounded parallelism/queueing (replace the address
if the command above returns a different one):

```ini
[Service]
Environment="OLLAMA_HOST=172.17.0.1:11434"
Environment="OLLAMA_NUM_PARALLEL=1"
Environment="OLLAMA_MAX_LOADED_MODELS=2"
Environment="OLLAMA_MAX_QUEUE=16"
```

Do not bind to a public address or publish/forward port 11434. Host firewall
rules must permit the application containers to reach this private listener
while keeping the port inaccessible from the internet. After saving the
override, restart Ollama and download the required embedding model:

```sh
sudo systemctl daemon-reload
sudo systemctl enable ollama
sudo systemctl restart ollama
export OLLAMA_HOST=http://172.17.0.1:11434
ollama pull qwen3-embedding:0.6b
curl --fail "$OLLAMA_HOST/api/tags"
```

The VPS no longer needs the Ollama chat model for application requests.

Create a private deployment environment file and set both passwords plus the
reset key to strong, unique values, and add your Groq API key as `GROQ_API_KEY`.
Preserve existing values when updating a deployment. Compose refuses to run
while any required value is empty:

```sh
cp deploy/.env.example deploy/.env
${EDITOR:-vi} deploy/.env
```

The reset key stays server-side only. Never inject it through Nginx/Caddy or
the browser. To run the reset from a trusted shell on the host:

```sh
MNEMO_RESET_API_KEY="$(sed -n 's/^MNEMO_RESET_API_KEY=//p' deploy/.env)"
curl --fail-with-body -X POST http://127.0.0.1:8081/api/v1/admin/reset-database \
  -H "X-Mnemo-Reset-Key: $MNEMO_RESET_API_KEY"
```

The endpoint returns `202 Accepted` after committing the replacement notes and
an outbox event requesting a RAG service full rebuild. Broker outages do not block reset;
the event remains in PostgreSQL for automatic delivery. Rebuilding is asynchronous.

Start or update the deployment from the repository root:

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml up -d --build --remove-orphans
```

The manual summary action is `POST /api/v1/notes/{id}/summarize`; saving notes
does not invoke AI and updating clears the previous summary. Deploy Knowledge
service and UI together so frontend/backend API contracts stay aligned.

## Automatic deployment

### Service-name migration

Use this only for older hosts that still run the pre-rename
`ms2-rag-service` container. Fresh deployments can skip this section.

Current deployment configuration uses `RAG_*` variables (including
`RAG_KNOWLEDGE_BASE_URL`) plus `UI_KNOWLEDGE_UPSTREAM` and
`UI_RAG_UPSTREAM`. `KNOWLEDGE_BASE_URL` is only used by the one-shot
`starter-data` job.

Before the first manual update of an existing host, run from the repository root:

```sh
python3 deploy/migrate-service-names.py
```

CD runs this automatically before updating containers. It finds the old RAG
container in the same Compose project and records its actual volume and queue
identities in private `deploy/.env` overrides (`RAG_DATA_VOLUME`,
`RAG_CACHE_VOLUME`, `RAG_EVENTS_QUEUE`, `RAG_EVENTS_DEAD_LETTER_QUEUE`). This
retains existing index data, cache, pending messages and dead letters without
copying or deleting them. Keep these overrides on subsequent deployments. The
migration refuses conflicting overrides or unexpected mounts.

### CI/CD

The GitHub Actions `CI` workflow deploys pushes to `main` only after all four
test jobs pass. Pull requests never deploy. Repository secrets required:
`VPS_HOST` (hostname/IP only), `VPS_USER`, `VPS_SSH_KEY` (a dedicated,
non-interactive SSH private key), and `VPS_KNOWN_HOSTS` (the verified OpenSSH
known-hosts entry for that host). Host verification is mandatory; do not use
an unverified key scanned during the workflow.

The SSH user must have write access to `/opt/mnemo/Mnemo` and Docker access.
The server's existing `deploy/.env` supplies application credentials, including
the Groq key; Actions neither prints nor replaces it. Deployments are serialized
and skip commits superseded on `main`. A dirty checkout or non-fast-forward
update fails rather than discarding server changes.

Images build before containers are updated. Normal updates preserve volumes,
but container recreation can briefly interrupt requests. The job checks the UI,
notes API and RAG service health locally and over public HTTPS without invoking AI.
There is no automatic rollback: a failed deployment/check is visible in Actions;
inspect container status/logs on the VPS before retrying. CI failures leave the
running deployment untouched. View deployment output in the workflow's
`Deploy to VPS` job.

The Compose project creates named volumes for PostgreSQL, RabbitMQ, ChromaDB,
and the RAG service tokenizer cache. Caddy's TLS certificates and state belong
to `vps-infra`. Normal
stop/start and image updates preserve them. Do not use `down --volumes` unless
deleting all stored Mnemo application/index data is intended. Keep
`deploy/.env` private and out of version control.

On first startup, the `starter-data` job reads the same canonical note catalog
used by reset and creates the fictional starter notes only if Knowledge service's note list is
empty. Existing notes are left untouched. The UI waits for this one-shot job to
complete before accepting public requests;
inspect its result with:

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml logs starter-data
```

Inspect service status and logs with:

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml ps
docker compose --env-file deploy/.env -f deploy/compose.yaml logs --tail 100
```

## Outbox and index recovery

Note create/update/delete and reset atomically commit pending events in PostgreSQL.
The dispatcher polls every second, holds one pending row lock while sending, and
deletes only after a positive RabbitMQ confirmation with no mandatory return.
Persistent messages and unique per-attempt correlations preserve at-least-once
delivery; duplicates can occur after broker acceptance and before database commit.
RAG service handles them by fetching the current note state. Failed sends retry indefinitely,
with exponential delays from two seconds up to five minutes. No extra service is needed.

Inspect pending work without changing it:

```sh
docker compose --env-file deploy/.env -f deploy/compose.yaml exec -T db \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) AS pending, min(occurred_at) AS oldest_event, max(attempts) AS max_attempts FROM note_outbox;"'
docker compose --env-file deploy/.env -f deploy/compose.yaml logs --tail 100 knowledge-service rag-service
docker compose --env-file deploy/.env -f deploy/compose.yaml exec -T rabbitmq \
  rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers
```

Pending rows survive Knowledge service/broker restarts and reset never clears them. Check broker
connectivity and the RAG service queue/bindings if rows keep retrying. Do not delete pending
rows to clear an error. An empty outbox means the broker accepted the events,
not that indexing has finished.

Events the RAG service keeps failing on go to `rag.note-events.dlq`. The index
repairs itself through the RAG service's reconciliation every 15 minutes; repairs
show up as warnings in its log. Dead letters are not replayed, so purge the queue
once the cause is fixed. The outbox is no substitute for volume backups and does
not give exactly-once delivery.

## Nightly index reconciliation

The VPS has a `mnemo-agent` user cron job at **04:00 in the server's timezone**
(`Europe/Berlin`, including daylight-saving changes). It calls the existing
reconcile endpoint through the loopback UI proxy, not the rebuild endpoint.
Unchanged notes are skipped; missing/changed notes and stale index entries are
repaired without regenerating the entire index. The RAG service already
reconciles every 15 minutes; this job is an extra daily check with its own log
outside the containers.

The source script is `deploy/reconcile-index.sh`. The installed copy and log
are outside the deployment checkout so normal Git updates do not remove them:

```sh
crontab -l
cat ~/.local/bin/mnemo-reconcile
tail -n 50 ~/.local/state/mnemo/reconcile.log
```

Automatic deployment refreshes the installed script from the tested checkout
after local application health checks pass. The replacement is atomic, so cron
cannot read a partially copied script. The existing schedule, log and lock are
preserved; cron installation is still a one-time host setup.

The script uses `flock` to prevent overlapping runs and a ten-minute HTTP timeout.
Failures are logged with a nonzero exit status; persistent errors still need
operator attention. To run it manually:

```sh
~/.local/bin/mnemo-reconcile >> ~/.local/state/mnemo/reconcile.log 2>&1
```

To install on another host or update the script after a manual deployment, run as the deployment
user from the repository root (requires `curl`, `flock`, and an active cron daemon):

```sh
install -d -m 700 ~/.local/bin ~/.local/state/mnemo
sh -n deploy/reconcile-index.sh
install -m 700 deploy/reconcile-index.sh ~/.local/bin/.mnemo-reconcile.new
mv -f ~/.local/bin/.mnemo-reconcile.new ~/.local/bin/mnemo-reconcile
(crontab -l 2>/dev/null | grep -v '# mnemo-nightly-reconcile$'; \
  printf '0 4 * * * %s/.local/bin/mnemo-reconcile >> %s/.local/state/mnemo/reconcile.log 2>&1 # mnemo-nightly-reconcile\n' "$HOME" "$HOME") | crontab -
```

Reconciliation is a safety net for the derived index, not a replacement for the
outbox, DLQ investigation, or backups. Its log is a small append-only daily log.
