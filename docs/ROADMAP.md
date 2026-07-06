# Roadmap — whatsapp-connect

**Version:** 1.0 · **Date:** 2026-07-06
Estimates assume 1–2 engineers working with AI assistance. Each phase ships something usable.

## Phase 0 — Foundations (Week 1)

**Goal:** infrastructure and scaffolding ready; a paired number receiving events.

- [ ] Repo scaffolding: `gateway/` (Node/TS), `backend/` (FastAPI), `dashboard/` (React/Vite), `docker-compose.yml` joining `cloud-dap-net`
- [ ] Database migrations (Alembic) for core schema (`DATA-MODEL.md`)
- [ ] Procure 2 dedicated numbers (primary + standby); begin warm-up on both
- [ ] Gateway: Baileys session with auth state in Postgres; QR pairing endpoint; `/health`
- [ ] Redis Streams wiring: `wa:inbound` → backend consumer skeleton
- [ ] Internal consent policy drafted & signed off by org (legal prerequisite — blocks Phase 1 group rollout, not development)

**Exit criteria:** bot number paired, joins a test group, raw messages land in Postgres.

## Phase 1 — Memory / MVP (Weeks 2–4)

**Goal:** permanent archive + daily digest in production groups.

- [x] Ingest pipeline complete: dedupe, sender resolution, edits/deletes as versions, membership tracking
- [x] Media pipeline: download → MinIO → linked `media` rows *(Phase 0)*
- [x] Consent notice: auto-post at enrolment and on new-member join
- [x] Digest pipeline: daily LLM digest per group, posted in-group + stored (TZ-aware, idempotent)
- [x] Human-behavior engine v1: delays, typing presence, activity hours, send caps, warm-up mode *(Phase 0)*
- [x] Dashboard v1: group list, message timeline browser, digest archive *(login/JWT deferred to RBAC PR)*
- [x] Monitoring: `ingest_gaps` logging on session drop/ban *(silence alarm still TODO — see below)*
- [ ] Session-drop / silence **alarm** (email/standby-number notification) — `ingest_gaps` is logged but not yet alerted
- [ ] Dashboard login (JWT) — folded into the RBAC PR (Phase 4 auth, pulled earlier)
- [ ] Pilot: 2–3 real Ops groups

**Exit criteria:** ≥99.5% capture over 2 pilot weeks; digests rated useful by pilot managers.

**Phase 1 caveats to close before pilot:** read APIs (`/messages`, `/digests`) are unauthenticated — keep internal-only until the RBAC PR. Edit detection is best-effort (deletes are reliable; edits depend on Baileys surfacing `editedMessage`).

## Phase 2 — Compliance (Weeks 5–7)

**Goal:** update tracking with human-like reminders.

- [ ] Update-policy CRUD (API + dashboard)
- [ ] LLM update classifier with confidence thresholds; `pending_review` queue for low confidence
- [ ] Reminder engine: deadline sweep → 1:1 DMs (paced, soft phrasing) → manager escalation on collective miss
- [ ] Compliance matrix dashboard (member × day) + member self-view
- [ ] Reminder outcome tracking (submitted-after-reminder conversion metric)

**Exit criteria:** pilot group runs a real daily-update policy for 2 weeks; false-reminder rate < 5%.

## Phase 3 — Knowledge (Weeks 8–11)

**Goal:** the archive becomes queryable organizational memory.

- [ ] Embedding worker: chunk + embed messages and summaries into pgvector
- [ ] Semantic search in dashboard (group-scoped, RBAC-filtered)
- [ ] `@bot` in-group Q&A: retrieval (similarity + recency) → grounded, citation-backed answers, group-scoped
- [ ] Rolling summaries → knowledge articles with topics
- [ ] Metric extraction: configurable metric keys per policy; time-series charts on dashboard

**Exit criteria:** manager finds a 3-week-old decision via search in <1 min; Q&A answers carry real citations.

## Phase 4 — Administration & CRM (Weeks 12–14)

**Goal:** full RBAC surface + first external integration.

- [ ] RBAC admin UI: user management, role assignments, WhatsApp-identity linking
- [ ] Audit log viewer; export flows (with audit)
- [ ] Org settings UI: retention, activity hours, LLM budget
- [ ] `wa-crm-connector` service: event subscription, first CRM adapter (target CRM TBD), retry + DLQ
- [ ] Data-subject deletion flow (DPDP)

**Exit criteria:** non-admin roles used in production; metrics flowing into one external CRM.

## Later / Backlog

- Voice-note transcription (Whisper) and image OCR into searchable text
- Per-group number sharding to cap ban blast radius
- Weekly leadership rollups across groups (viewer-facing)
- Sentiment/escalation detection ("group is on fire" alerts)
- Multi-org SaaS hardening (schema is already org-scoped)

## Milestone Summary

| Milestone | Target | Proves |
|---|---|---|
| M0: First message archived | End W1 | Pipeline works end-to-end |
| M1: Pilot groups live with digests | End W4 | Core value, capture reliability |
| M2: Reminders in production | End W7 | Compliance loop, human-like sending at small scale |
| M3: Search + Q&A live | End W11 | Knowledge-retention promise delivered |
| M4: RBAC + CRM connector | End W14 | Enterprise-ready, integration story |

## Carried-Over Tech Debt (from Phase 0 scaffolding)

- **Outbound head-of-line blocking** (`gateway/src/outbound.ts`): single-message `COUNT 1` + in-loop wait stalls the queue behind any held message. Redesign to scheduled/priority queue **before Phase 2 reminders** (which use future `not_before`).
- **No pending-entry reclaim**: both stream consumers read `>` only, no `XAUTOCLAIM`. A crash between process and `xack` strands the entry. Add reclaim in Phase 1, or soften the "no loss" wording in `ARCHITECTURE.md` §7.
- **wa:events consumed** ✅ (Phase 1): membership, edit/delete versioning, and session-gap logging now applied in `app/events.py`.

## Standing Risks to Watch (from `RISKS-AND-COMPLIANCE.md`)

- Number warm-up must start **Week 1** — it gates Phase 1 pilot timing.
- Consent policy sign-off gates any real-group rollout.
- Any Baileys upgrade goes through the canary number first.
