# Data Model — whatsapp-connect

**Version:** 1.0 · **Date:** 2026-07-06
**Database:** PostgreSQL 16 (shared instance, database `whatsapp_connect`), extensions: `pgvector`, `pgcrypto`

All tables carry `org_id` for future multi-tenancy even though v1 is single-org. Timestamps are `timestamptz`. Nothing is hard-deleted except via the data-subject deletion flow.

## 1. Entity Overview

```mermaid
erDiagram
    orgs ||--o{ users : has
    orgs ||--o{ wa_numbers : owns
    orgs ||--o{ groups : archives
    users ||--o{ role_assignments : holds
    groups ||--o{ role_assignments : scopes
    groups ||--o{ group_members : tracks
    users |o--o{ group_members : "linked via wa_jid"
    groups ||--o{ messages : contains
    messages |o--o| media : attaches
    messages ||--o{ message_versions : "edits/deletes"
    groups ||--o{ update_policies : configures
    update_policies ||--o{ update_submissions : evaluates
    update_policies ||--o{ reminders : triggers
    groups ||--o{ digests : receives
    groups ||--o{ summaries : distills
    messages ||--o{ embeddings : indexed_by
    groups ||--o{ metrics : extracted_from
    wa_numbers ||--o{ ingest_gaps : logs
```

## 2. Tables

### Identity & tenancy

```sql
orgs (
  id            uuid PK DEFAULT gen_random_uuid(),
  name          text NOT NULL,
  settings      jsonb NOT NULL DEFAULT '{}',  -- activity hours, retention, llm budget
  created_at    timestamptz NOT NULL DEFAULT now()
)

users (
  id            uuid PK,
  org_id        uuid FK -> orgs,
  email         citext UNIQUE,                -- null for WhatsApp-only participants
  password_hash text,                          -- null until dashboard access granted
  full_name     text NOT NULL,
  wa_jid        text UNIQUE,                   -- linked WhatsApp identity, e.g. 9198xxx@s.whatsapp.net
  is_active     boolean NOT NULL DEFAULT true,
  created_at    timestamptz NOT NULL DEFAULT now()
)

role_assignments (
  id         uuid PK,
  user_id    uuid FK -> users,
  role       text NOT NULL CHECK (role IN ('org_admin','group_manager','member','viewer')),
  group_id   uuid FK -> groups,               -- NULL = org-scoped (org_admin, org-wide viewer)
  granted_by uuid FK -> users,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, role, group_id)
)
```

### WhatsApp connection

```sql
wa_numbers (
  id           uuid PK,
  org_id       uuid FK -> orgs,
  phone        text UNIQUE NOT NULL,
  status       text NOT NULL CHECK (status IN ('warming','active','standby','banned','retired')),
  warmup_until date,
  created_at   timestamptz NOT NULL DEFAULT now()
)

wa_sessions (                                  -- Baileys auth state, keyed storage
  number_id  uuid FK -> wa_numbers,
  key        text NOT NULL,                    -- creds / app-state-sync keys etc.
  value      jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (number_id, key)
)

groups (
  id           uuid PK,
  org_id       uuid FK -> orgs,
  wa_group_jid text UNIQUE NOT NULL,           -- e.g. 1203...@g.us
  name         text NOT NULL,
  number_id    uuid FK -> wa_numbers,          -- which bot number sits in it
  is_active    boolean NOT NULL DEFAULT true,
  consent_posted_at timestamptz,
  settings     jsonb NOT NULL DEFAULT '{}',    -- digest time, digest enabled, qa enabled
  created_at   timestamptz NOT NULL DEFAULT now()
)

group_members (                                -- current + historical membership
  id         uuid PK,
  group_id   uuid FK -> groups,
  wa_jid     text NOT NULL,
  user_id    uuid FK -> users,                 -- null until linked
  joined_at  timestamptz NOT NULL,
  left_at    timestamptz,                      -- null = still in group
  UNIQUE (group_id, wa_jid, joined_at)
)

ingest_gaps (
  id         uuid PK,
  number_id  uuid FK -> wa_numbers,
  started_at timestamptz NOT NULL,
  ended_at   timestamptz,
  reason     text NOT NULL                     -- 'session_drop' | 'ban' | 'protocol_break'
)
```

### Messages & media

```sql
messages (
  id          uuid PK,
  org_id      uuid NOT NULL,
  group_id    uuid FK -> groups,
  wa_msg_id   text NOT NULL,                   -- idempotency key
  sender_jid  text NOT NULL,
  sender_user uuid FK -> users,                -- resolved at ingest if linked
  type        text NOT NULL,                   -- text|image|video|document|audio|sticker|system
  text        text,                            -- body or caption
  media_id    uuid FK -> media,
  quoted_wa_msg_id text,                       -- reply threading
  sent_at     timestamptz NOT NULL,            -- WhatsApp timestamp
  ingested_at timestamptz NOT NULL DEFAULT now(),
  is_deleted  boolean NOT NULL DEFAULT false,  -- soft flag; content retained
  raw         jsonb NOT NULL,                  -- original envelope for reprocessing
  UNIQUE (group_id, wa_msg_id)
)
-- indexes: (group_id, sent_at DESC); GIN on to_tsvector(text) for keyword search

message_versions (                             -- edit/delete history
  id         uuid PK,
  message_id uuid FK -> messages,
  event      text NOT NULL CHECK (event IN ('edit','delete')),
  prev_text  text,
  occurred_at timestamptz NOT NULL
)

media (
  id          uuid PK,
  org_id      uuid NOT NULL,
  object_key  text NOT NULL,                   -- MinIO: {org}/{group}/{yyyy-mm}/{wa_msg_id}.{ext}
  mime_type   text NOT NULL,
  size_bytes  bigint NOT NULL,
  sha256      text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
)
```

### Compliance (Phase 2)

```sql
update_policies (
  id          uuid PK,
  group_id    uuid FK -> groups,
  name        text NOT NULL,                   -- "Daily delivery update"
  description text NOT NULL,                   -- natural-language spec fed to the classifier
  deadline    time NOT NULL,                   -- local org time
  days_of_week int[] NOT NULL,                 -- 1=Mon..7=Sun
  applies_to  text NOT NULL DEFAULT 'all',     -- 'all' | 'listed'
  member_jids text[],                          -- when applies_to='listed'
  remind_after_minutes int NOT NULL DEFAULT 30,
  escalate_after_minutes int NOT NULL DEFAULT 120,
  is_active   boolean NOT NULL DEFAULT true
)

update_submissions (
  id          uuid PK,
  policy_id   uuid FK -> update_policies,
  due_date    date NOT NULL,
  member_jid  text NOT NULL,
  message_id  uuid FK -> messages,             -- the message that satisfied it
  status      text NOT NULL CHECK (status IN ('submitted','missed','excused','pending_review')),
  confidence  real,                            -- classifier confidence
  detected_at timestamptz,
  UNIQUE (policy_id, due_date, member_jid)
)

reminders (
  id          uuid PK,
  policy_id   uuid FK -> update_policies,
  due_date    date NOT NULL,
  target_jid  text NOT NULL,
  kind        text NOT NULL CHECK (kind IN ('member_dm','manager_escalation')),
  status      text NOT NULL CHECK (status IN ('queued','sent','failed','superseded')),
  sent_at     timestamptz,
  outcome     text                              -- 'submitted_after' | 'no_response'
)
```

### Knowledge (Phases 1 & 3)

```sql
digests (
  id          uuid PK,
  group_id    uuid FK -> groups,
  digest_date date NOT NULL,
  content_md  text NOT NULL,
  message_count int NOT NULL,
  posted_wa_msg_id text,                       -- null if posting failed/disabled
  created_at  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (group_id, digest_date)
)

summaries (                                    -- rolling knowledge articles
  id          uuid PK,
  group_id    uuid FK -> groups,
  period_start timestamptz NOT NULL,
  period_end  timestamptz NOT NULL,
  title       text NOT NULL,
  content_md  text NOT NULL,
  topics      text[] NOT NULL DEFAULT '{}',
  created_at  timestamptz NOT NULL DEFAULT now()
)

embeddings (
  id          uuid PK,
  org_id      uuid NOT NULL,
  group_id    uuid FK -> groups,
  source_type text NOT NULL CHECK (source_type IN ('message_chunk','summary')),
  source_id   uuid NOT NULL,
  chunk_text  text NOT NULL,
  embedding   vector(1024) NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
)
-- index: HNSW on embedding; always filtered by group_id list before similarity

metrics (                                      -- structured extraction time series
  id          uuid PK,
  group_id    uuid FK -> groups,
  metric_key  text NOT NULL,                   -- 'orders_delivered', 'returns'
  member_jid  text,                            -- null = group-level
  value       numeric NOT NULL,
  metric_date date NOT NULL,
  message_id  uuid FK -> messages,             -- provenance
  UNIQUE (group_id, metric_key, member_jid, metric_date)
)
```

### Audit

```sql
audit_log (
  id            bigserial PK,
  org_id        uuid NOT NULL,
  user_id       uuid,
  action        text NOT NULL,
  resource_type text,
  resource_id   text,
  group_id      uuid,
  ip            inet,
  detail        jsonb NOT NULL DEFAULT '{}',
  created_at    timestamptz NOT NULL DEFAULT now()
)
-- append-only: app DB role has INSERT/SELECT only
```

## 3. Retention & Deletion

- Default retention: indefinite (organizational memory is the product), configurable per org in `orgs.settings`.
- Data-subject deletion (DPDP): `org_admin`-only flow that hard-deletes a person's `messages.text`, media objects, and embeddings, replacing text with `[deleted per request]`; the row skeleton remains for thread integrity. Logged in `audit_log`.
- WhatsApp-side deletions ("delete for everyone") set `is_deleted = true` and record a `message_versions` row — content is retained per the consent notice.
