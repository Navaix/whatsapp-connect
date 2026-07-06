# Changelog

All notable changes to whatsapp-connect are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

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
