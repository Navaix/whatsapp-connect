# Architecture — whatsapp-connect

**Version:** 1.0 · **Date:** 2026-07-06

## 1. Overview

Four services around shared infrastructure. The WhatsApp gateway is a deliberately dumb pipe: it moves messages between WhatsApp and Redis and knows nothing about business logic. All intelligence lives in the FastAPI backend.

```mermaid
flowchart LR
    subgraph WhatsApp
        WG[WhatsApp Groups]
        DM[1:1 Chats]
    end

    subgraph wa-gateway [wa-gateway · Node/TS + Baileys]
        BC[Baileys client<br/>session per number]
        HB[Human-behavior engine<br/>delays · typing · pacing]
    end

    subgraph infra [Shared infra · cloud-dap-net]
        RQ[(Redis<br/>streams + cache)]
        PG[(PostgreSQL<br/>+ pgvector)]
        MO[(MinIO<br/>media)]
    end

    subgraph wa-backend [wa-backend · FastAPI]
        ING[Ingest consumer]
        PIPE[LLM pipelines<br/>digest · summary · extract · Q&A]
        REM[Reminder engine]
        API[REST API + RBAC]
    end

    DASH[wa-dashboard · React]
    CRM[wa-crm-connector · Phase 4]

    WG -->|all group msgs| BC --> RQ
    RQ --> ING --> PG
    ING -->|media| MO
    PIPE --> PG
    REM -->|outbound queue| RQ --> HB
    HB -->|digests to groups| WG
    HB -->|reminders 1:1| DM
    API --> DASH
    API -.-> CRM
```

## 2. Services

### 2.1 `wa-gateway` (Node.js / TypeScript + Baileys)

The only component that talks to WhatsApp. One process per WhatsApp number (singleton — WhatsApp allows one live socket per linked device).

**Responsibilities**
- Maintain the Baileys multi-device session (auth state persisted to Postgres, not files, so the container is disposable)
- Receive every event from joined groups: messages, edits, deletions, reactions, membership changes
- Download media, upload to MinIO, attach the object key to the message envelope
- Normalize events into a JSON envelope and publish to Redis Stream `wa:inbound`
- Consume Redis Stream `wa:outbound` and send messages through the human-behavior engine
- Expose `/health` (session state, last-event timestamp) for monitoring

**Human-behavior engine** (all outbound traffic passes through it)
- Randomized delay before responding (jittered, context-dependent: 5–40 s)
- `composing` (typing) presence sent for a duration proportional to message length before sending
- Activity window: sends only within configured human hours (default 08:00–21:00 IST); outside the window, messages queue until morning
- Rate limits: per-minute, per-hour, and per-day caps per number; 1:1 reminders spread out, never burst
- Warm-up mode: a newly paired number gets sharply reduced caps that ramp to normal over 14–21 days
- Read receipts and occasional presence updates to look like a normal client

**Explicitly not in the gateway:** parsing update content, deciding who to remind, generating digests. It executes send-orders from the backend, nothing more.

### 2.2 `wa-backend` (Python / FastAPI)

- **Ingest consumer** — consumer group on `wa:inbound`; persists messages idempotently (dedupe on WhatsApp message ID), resolves sender → org user, handles edits/deletes as versioned rows (nothing is hard-deleted)
- **LLM pipelines** (Claude API, latest models):
  - *Digest*: daily per-group summary → queued to `wa:outbound` + stored
  - *Summarizer*: rolling conversation summaries stored as knowledge articles
  - *Update classifier*: does this message satisfy the group's update policy, and for whom?
  - *Extractor*: pull configured metrics (e.g., orders delivered) into `metrics` time series
  - *Q&A*: on bot mention, retrieve relevant history (pgvector similarity + recency) and answer grounded in citations
- **Reminder engine** — APScheduler; at each policy deadline, computes missing members, queues 1:1 reminders (paced), escalates to Group Manager on collective miss
- **REST API** — JWT auth, RBAC enforcement (see `RBAC-SPEC.md`), serves the dashboard and the CRM connector
- **Embedding worker** — embeds new messages/summaries into pgvector asynchronously

### 2.3 `wa-dashboard` (React + Vite)

Knowledge browser (per-group timeline, media), semantic search, digest archive and config, compliance matrix, metrics charts, RBAC admin, audit log viewer. Talks only to the backend REST API.

### 2.4 `wa-crm-connector` (FastAPI · Phase 4)

Separate deployable. Subscribes to backend events (extracted metrics, update submissions) and maps them to external CRM APIs. Per-CRM adapter pattern; retries with dead-letter queue. Kept out of the core so CRM outages or API churn never affect ingestion.

## 3. Data Flow Contracts

**Redis Streams** (chosen over pub/sub for replay + consumer groups + at-least-once delivery):

| Stream | Producer → Consumer | Payload |
|---|---|---|
| `wa:inbound` | gateway → backend | `{wa_msg_id, group_jid, sender_jid, type, text, media_key?, quoted?, ts, raw}` |
| `wa:outbound` | backend → gateway | `{dedupe_key, to_jid, kind: group\|dm, text, priority, not_before?}` |
| `wa:events` | gateway → backend | membership changes, session state changes |

Idempotency: inbound deduped on `wa_msg_id`; outbound deduped on `dedupe_key` so retries never double-send.

## 4. Storage

All on shared infra (`cloud-dap-net` network), service names prefixed `wa-`:

- **PostgreSQL** — one database `whatsapp_connect`; full schema in `DATA-MODEL.md`; `pgvector` extension for embeddings; Baileys auth state in a `wa_sessions` table
- **Redis** — streams (above), rate-limit counters, dashboard cache
- **MinIO** — bucket `wa-media`, keyed `{org}/{group}/{yyyy-mm}/{wa_msg_id}.{ext}`

## 5. Deployment

Docker Compose joining the existing `cloud-dap-net` external network (shared postgres/redis/minio — no new stateful services).

```
wa-gateway    # Node 22 alpine; 1 replica per WhatsApp number
wa-backend    # Python 3.12; API + workers (single image, role via command)
wa-dashboard  # static build behind nginx
```

- Secrets via `.env` (Claude API key, DB URL, MinIO creds, JWT secret)
- Gateway pairing: on first boot it exposes the QR at an authenticated endpoint; Org Admin scans from the dedicated phone
- Monitoring: gateway `/health` polled by the backend; session drop or 10-min event silence triggers an alert to the Org Admin (email/1:1 message from standby number)

## 6. Key Decisions & Rationale

| Decision | Rationale |
|---|---|
| Baileys over whatsapp-web.js | Direct protocol implementation, no headless Chrome → ~10x lighter, faster reconnects, cleaner multi-device auth |
| Baileys over building our own protocol client | Same ban risk, months of reverse-engineering, permanent maintenance burden as Meta rotates the protocol. Customization happens in the behavior layer, not the protocol layer |
| Gateway/backend split (Node + Python) | Baileys forces Node at the edge; Python is the right tool for LLM pipelines and matches existing team stack (FastAPI) |
| Redis Streams over direct HTTP between services | Gateway stays up and buffers when backend restarts; replay on consumer failure; natural back-pressure |
| Auth state in Postgres, not volume files | Gateway container fully disposable; session survives redeploys; one source of truth for backup |
| Soft-delete only | The product is organizational memory; deletions/edits are versioned, originals retained (noted in consent policy) |

## 7. Failure Modes

| Failure | Behavior |
|---|---|
| Backend down | Gateway keeps ingesting; messages buffer in Redis Stream; backend replays on recovery — no loss |
| Gateway down / session dropped | Alert fires; on reconnect Baileys syncs missed group messages (app-state sync covers short gaps); gaps logged in `ingest_gaps` |
| Number banned | Standby pre-warmed number activated per runbook (`RISKS-AND-COMPLIANCE.md` §5); history intact since storage is number-independent |
| Baileys broken by protocol change | Pin versions; canary number on newer Baileys before upgrading production number; expect 1–3 day community-patch windows |
| LLM API outage | Digests/reminders degrade gracefully (skipped and backfilled); ingestion unaffected |
