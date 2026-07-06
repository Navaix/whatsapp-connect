# Changelog

All notable changes to whatsapp-connect are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added — Phase 1 (Memory)
- **`wa:events` consumption**: the ingest worker now processes membership changes (tracked in `group_members`), message edits/deletes (versioned in `message_versions`, `is_deleted` flag set), and session drops/bans (logged as `ingest_gaps`).
- **Consent auto-post (DPDP)**: the full consent notice is posted to a group at enrolment (`seed_group`); a shorter re-notice is posted when new members join (deduped per group per day).
- **Daily digest pipeline**: `wa-digest` worker summarizes each group's day with Claude (Haiku) at 07:00 local, stores it in `digests` (idempotent per group+date), and queues it to be posted in-group. Digest day boundaries use `settings.tz` so the window matches the label.
- **Outbound path**: `outbox.enqueue` publishes to `wa:outbound` (wire contract verified against the gateway consumer).
- **Read API**: `/groups/{id}/messages` (timeline) and `/groups/{id}/digests`. **Unauthenticated — internal-network only until the RBAC PR.**
- **Dashboard v1**: per-group timeline + digest archive, consent-pending indicator.

### Added
- **Dashboard now builds and deploys.** Added `vite.config.ts` (React plugin + `/api` dev proxy), `tsconfig.json`, nginx `Dockerfile`, and a `wa-dashboard` service in docker-compose (port 8092). Previously the scaffold had no build config and was absent from compose.

### Fixed
- **Bot no longer archives its own messages.** Gateway skips `from_me` group messages so digests/reminders it posts don't re-enter as `messages` rows and inflate digest counts.
- **Gateway reconnect leaked outbound consumers and inbound listeners.** `connect()` re-ran the outbound loop and re-registered handlers on every reconnect, stacking duplicate consumers (duplicate sends, resource leak). Long-lived consumers now start once in `main()` and read the live socket from a holder; `connect()` only (re)creates the socket and its per-socket listeners.
- **Ingest created orphan `media` rows on redelivery.** The media insert ran before the `ON CONFLICT DO NOTHING` on `messages`, so at-least-once redelivery of a media message inserted a new `media` row each time while the message was skipped. Media is now inserted only when the message row is actually inserted (verified: 3 deliveries → 1 message, 1 media).
- **Outbound could silently drop a message after a crash.** Dedupe key was claimed before the (up-to-minutes) send-wait; a crash mid-wait blocked the legitimate retry. Key is now set after a successful send (single consumer → no double-send race).

## [0.1.0] — 2026-07-06 — Phase 0 scaffolding

### Added
- **Design docs**: PRD, ARCHITECTURE, DATA-MODEL, RBAC-SPEC, RISKS-AND-COMPLIANCE, ROADMAP, Phase-0 runbook.
- **wa-gateway** (Node/TS + Baileys): Postgres-backed auth state (disposable container), group-message ingest to Redis Streams, human-behavior engine (jittered delays, typing presence, activity hours, warmup/rate caps), QR pairing + `/health`. Media archived only for enrolled groups (DPDP).
- **wa-backend** (FastAPI): core schema migration (19 tables, `pgvector`/HNSW, `citext`), idempotent `wa:inbound` ingest consumer, health + groups API, Phase-0 seed scripts.
- **wa-dashboard**: Phase-0 group smoke view (React/Vite).
- **Infra**: docker-compose against external `cloud-dap-net`; `.env.example`.
- Schema migration verified upgrade + downgrade on `pgvector/pg16`.
