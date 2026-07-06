# whatsapp-connect

WhatsApp group knowledge bot for Operations and Sales teams. A real WhatsApp number joins team groups as a human-like participant, permanently archives all conversations, posts daily digests, tracks daily-update compliance with 1:1 reminders, and turns chat history into searchable organizational memory that survives employee exits.

## Status

**Design phase — approved.** Documentation complete; implementation not yet started. See `docs/ROADMAP.md` for the delivery plan.

## How it works

```
WhatsApp groups ⇄ wa-gateway (Node/TS + Baileys) ⇄ Redis Streams ⇄ wa-backend (FastAPI + Claude API)
                                                                        ↕
                                              PostgreSQL(+pgvector) · MinIO · wa-dashboard (React)
```

- **wa-gateway** — the only component touching WhatsApp. Maintains the Baileys session, ingests every group message, and sends outbound messages through a human-behavior engine (typing indicators, randomized delays, activity hours, send caps).
- **wa-backend** — ingestion, LLM pipelines (digests, summaries, update classification, metric extraction, grounded Q&A), reminder engine, RBAC-enforced REST API.
- **wa-dashboard** — knowledge browser, semantic search, compliance matrix, metrics, admin.
- **wa-crm-connector** (Phase 4) — separate module syncing extracted data to external CRMs.

Runs on Docker Compose against shared infra (PostgreSQL, Redis, MinIO on `cloud-dap-net`).

## Documentation

| Document | Contents |
|---|---|
| [docs/PRD.md](docs/PRD.md) | Problem, personas, use cases, features by phase, success metrics |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Services, data flow, deployment, key decisions, failure modes |
| [docs/DATA-MODEL.md](docs/DATA-MODEL.md) | Full PostgreSQL schema |
| [docs/RBAC-SPEC.md](docs/RBAC-SPEC.md) | Roles, permission matrix, enforcement, audit |
| [docs/RISKS-AND-COMPLIANCE.md](docs/RISKS-AND-COMPLIANCE.md) | Approach pros/cons, ban-risk mitigation, privacy/DPDP, runbooks |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phased delivery plan with milestones |

## Key design decisions

1. **Unofficial client (Baileys), deliberately.** Meta's official Business API cannot read group chats — group reading requires emulating a real client. This violates WhatsApp ToS; the risk is accepted and engineered around (warm-up, human-like pacing, standby number, number-independent storage). Full analysis in `docs/RISKS-AND-COMPLIANCE.md`.
2. **Gateway is a dumb pipe.** All business logic lives in the backend; the gateway only moves messages and enforces human-like sending.
3. **Consent is built in.** The bot announces itself in every group it joins; rollout is gated on an internal consent policy (India DPDP Act).

## Prerequisites before first pilot

- Two dedicated WhatsApp numbers (primary + standby), warm-up started
- Internal consent policy signed off
- Claude API key; access to shared `cloud-dap-net` infra
