# Risks, Compliance & Pros/Cons — whatsapp-connect

**Version:** 1.0 · **Date:** 2026-07-06

## 1. Approach Comparison (decision record)

| | **Unofficial client (Baileys) — CHOSEN** | Official Cloud API | Hybrid |
|---|---|---|---|
| Read group messages | ✅ Full access | ❌ Impossible | ✅ (via unofficial half) |
| Human-like group member | ✅ Real number, real participant | ❌ Business account, 1:1 only | Partially |
| Team behavior change | None | Members must DM the bot | None for reading |
| ToS compliance | ❌ Violates WhatsApp ToS | ✅ Compliant | ❌ (unofficial half) |
| Ban risk | Present, mitigable | None | Present |
| Cost | Free (infra only) | Per-conversation fees | Fees + infra |
| Maintenance | Protocol churn risk | Stable, versioned API | Both burdens |

**Decision:** Unofficial client. Group reading is the product; the official API cannot do it. Hybrid rejected — it doubles integration surface while keeping the same ban risk, and outbound volumes here (digests + a few reminders/day) don't need the official API's scale.

## 2. Pros of the chosen approach

1. **Zero workflow change** — teams keep using WhatsApp groups exactly as today; the bot is just another participant.
2. **Complete capture** — every message, edit, reaction, media file, and membership change in the group.
3. **No per-message fees** — cost is infrastructure + LLM tokens only.
4. **Full data sovereignty** — everything self-hosted; no data shared with Meta beyond normal WhatsApp usage.
5. **Human-like presence** — the bot can participate naturally (digests in-group, polite 1:1 nudges) without feeling like corporate software.

## 3. Cons / Risks and Mitigations

### 3.1 Platform risk — number ban (HIGH, primary risk)

WhatsApp detects and bans automated clients. Violating ToS is an accepted business decision; the engineering job is minimizing detection probability and blast radius.

**Detection avoidance (see ARCHITECTURE.md §2.1 human-behavior engine):**
- Dedicated numbers used *only* for this purpose; ideally aged SIMs with prior organic use
- 14–21 day warm-up ramp for new numbers
- Randomized delays, typing indicators, read receipts, human activity hours
- Hard daily send caps; the bot is >95% listener, <5% sender by design
- Never: bulk sends, marketing content, link spam, messaging strangers (all sends go to known group members)

**Blast-radius control:**
- History is number-independent — a ban loses the *connection*, never the *data*
- One standby number kept pre-warmed (paired, sitting in a canary group)
- Ban runbook: activate standby → admin adds it to groups → gateway re-pointed → consent notice re-posted. Target recovery < 4 hours
- Per-group number sharding possible later (one number per N groups) to cap blast radius

**Residual risk:** a ban wave can still take a number down. Recovery is hours, data loss is zero.

### 3.2 Protocol churn — Baileys breakage (MEDIUM)

Meta rotates the multi-device protocol; Baileys occasionally breaks until the community patches (typically 1–3 days).

- Pin Baileys version; upgrade only after canary-number validation
- Redis Streams buffer nothing during a hard protocol break (the socket is down), so gaps are logged in `ingest_gaps` and surfaced on the dashboard — no silent data loss illusions
- Subscribe to Baileys release channel; treat upgrades as scheduled maintenance

### 3.3 Single-session fragility (MEDIUM)

One number = one live socket. Phone going offline is fine (multi-device), but session state corruption forces re-pairing.

- Auth state in Postgres with point-in-time backup
- Health monitoring with 10-minute silence alarm
- Documented re-pairing procedure (QR endpoint) — minutes, not hours

### 3.4 Privacy & legal — employee chat retention (HIGH, non-technical)

Recording and permanently retaining employee conversations is a data-protection matter, in India governed by the **DPDP Act 2023**.

**Required before rollout (Org responsibility, product-supported):**
- Internal policy: employees informed in writing that designated work groups are recorded for organizational-memory purposes
- **Consent notice**: the bot posts a clear message when it joins any group ("This group is archived by <Org> for team knowledge retention…") and re-posts when new members join
- Groups are opt-in per group by an Org Admin — the bot never joins silently
- Personal groups are out of scope; only designated work groups

**Product-level safeguards:**
- RBAC strictly limits who reads history (see `RBAC-SPEC.md`)
- Full audit log of every history/search/export access
- Configurable retention policy per org (default: indefinite, since retention is the point — but deletable per data-subject request)
- Media and DB encrypted at rest (MinIO SSE, disk encryption); TLS everywhere in transit

### 3.5 LLM accuracy (LOW-MEDIUM)

- Wrong "who missed their update" → embarrassing false reminders. Mitigation: classifier includes sender attribution from message metadata (not inferred); low-confidence classifications flagged for manager review instead of auto-reminding; reminders phrased softly ("Did I miss your update today?")
- Q&A hallucination → answers must cite source messages; no citation, no claim
- Digest errors → digests labeled as AI-generated summaries with a dashboard link to raw history

### 3.6 Cost creep (LOW)

LLM tokens scale with message volume. Mitigations: batch digest generation, embed once, cache summaries, use the cheapest adequate model per pipeline (classification ≠ digest ≠ Q&A), per-org monthly token budget with alerts.

## 4. Risk Register (summary)

| # | Risk | Likelihood | Impact | Mitigation status |
|---|---|---|---|---|
| R1 | Bot number banned | Medium | High (connection outage, no data loss) | Behavior engine + standby number + runbook |
| R2 | Baileys protocol break | Medium | Medium (1–3 day ingest gap) | Version pinning, canary, gap logging |
| R3 | Employee privacy complaint / DPDP exposure | Low-Med | High | Consent notice, policy prerequisite, RBAC, audit |
| R4 | Session corruption | Low | Low (re-pair in minutes) | Postgres auth state, health alarms |
| R5 | False reminder / bad extraction | Medium | Low | Confidence thresholds, soft phrasing, citations |
| R6 | LLM cost overrun | Low | Low | Budgets, model tiering, caching |

## 5. Ban-Recovery Runbook

1. Alert fires (session logged out / ban message detected).
2. Org Admin verifies ban on the device; opens incident on dashboard.
3. Activate standby number: gateway env switched to standby session (already paired and warmed).
4. Admin adds standby number to all affected groups (list from dashboard).
5. Bot re-posts consent notice in each group.
6. Backend marks gap window in `ingest_gaps`; members can be asked to forward anything critical from the gap.
7. Procure + begin warming a new standby.
8. Post-incident: review send volumes/patterns preceding the ban; tighten caps if implicated.
