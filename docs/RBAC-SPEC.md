# RBAC Specification — whatsapp-connect

**Version:** 1.0 · **Date:** 2026-07-06

## 1. Principles

1. **Group-scoped by default.** Chat history is sensitive; access is granted per group, not org-wide (Org Admin excepted).
2. **Dashboard-side enforcement.** WhatsApp itself has no access control — anyone in a group sees its live messages. RBAC governs the *retained* data: history, search, digests, exports, metrics.
3. **Deny by default.** No role assignment → no access. Every permission check is explicit.
4. **Everything audited.** Reads of history, searches, and exports are logged, not just writes.

## 2. Roles

| Role | Scope | Intended for |
|---|---|---|
| `org_admin` | Organization | IT owner / founder. Full control including number & group onboarding, role assignment, org settings |
| `group_manager` | Per group | Ops lead / Sales manager. Operates their groups: history, compliance, reminder policies, exports |
| `member` | Per group | Team member. Sees own group's digests and own compliance status only — not full history |
| `viewer` | Per group or org | Leadership / audit. Read-only digests, metrics, compliance reports. No raw history, no exports |

A user can hold different roles in different groups (e.g., `group_manager` of "Ops North", `member` of "All Hands"). Org-level `viewer` grants viewer access to all groups.

## 3. Permission Matrix

| Permission | org_admin | group_manager | member | viewer |
|---|:---:|:---:|:---:|:---:|
| **WhatsApp / onboarding** |
| Pair/manage bot numbers | ✅ | — | — | — |
| Enroll bot into a group | ✅ | — | — | — |
| Configure group settings | ✅ | ✅ (own) | — | — |
| **History & knowledge** |
| Read raw message history | ✅ | ✅ (own) | — | — |
| View media archive | ✅ | ✅ (own) | — | — |
| Semantic search | ✅ | ✅ (own) | — | — |
| View summaries / knowledge articles | ✅ | ✅ (own) | — | ✅ (scoped) |
| View digests | ✅ | ✅ (own) | ✅ (own) | ✅ (scoped) |
| **Compliance** |
| Create/edit update policies | ✅ | ✅ (own) | — | — |
| View compliance matrix | ✅ | ✅ (own) | own row only | ✅ (scoped) |
| Trigger manual reminder | ✅ | ✅ (own) | — | — |
| **Data** |
| View extracted metrics | ✅ | ✅ (own) | — | ✅ (scoped) |
| Export data | ✅ | ✅ (own) | — | — |
| Delete data (data-subject request) | ✅ | — | — | — |
| **Administration** |
| Manage users & role assignments | ✅ | — | — | — |
| View audit log | ✅ | own groups' entries | — | — |
| Configure CRM connector | ✅ | — | — | — |
| Org settings (retention, LLM budget, activity hours) | ✅ | — | — | — |

*(own) = only in groups where the user holds that role; (scoped) = groups covered by the viewer grant.*

## 4. Identity & Authentication

- **Dashboard users** authenticate with email + password (bcrypt) → short-lived JWT access token (15 min) + rotating refresh token. JWT carries `user_id` and `org_id` only — role checks always hit the DB (`role_assignments`) so revocation is immediate.
- **WhatsApp identities** (`sender_jid` / phone) are linked to org users via the `users.wa_jid` column. Linking is done by Org Admin (import or manual match). Unlinked senders still get archived, shown as "unmapped participant" until linked.
- Group Manager on-WhatsApp powers (e.g., receiving escalations) key off the *linked* WhatsApp identity.

## 5. Enforcement Design

- FastAPI dependency `require(permission, group_id=None)` on every route; resolves the user's effective role for the target group and checks the matrix (stored as code, not DB — the matrix is product design, only *assignments* are data).
- Query-level scoping: list endpoints filter by the caller's authorized group IDs — never fetch-then-filter.
- Service tokens (gateway → backend, CRM connector) are separate machine credentials with a narrow fixed scope; they are not user roles.

## 6. Audit Log

Every entry: `timestamp, user_id, action, resource_type, resource_id, group_id, ip, detail`.

Logged actions include: login, history read (per group per session), search query text, export (with row counts), policy change, role assignment, manual reminder, data deletion, number pairing, group enrollment.

Audit rows are append-only (no update/delete grants on the table, enforced at the DB role level).

## 7. In-Group Bot Interactions

Anyone in a WhatsApp group can see whatever the bot posts there, so in-group output is designed to be safe for the whole group:

- Digests posted to a group contain only that group's content.
- `@bot` Q&A answers in a group draw **only from that group's history** — never cross-group.
- 1:1 answers to a linked user respect that user's dashboard role (a `member` asking 1:1 gets digests/own-status, not history retrieval).
- Unlinked/unknown 1:1 senders get a polite refusal.
