"""core schema — DATA-MODEL.md v1.0

Revision ID: 0001
Revises:
Create Date: 2026-07-06
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

DDL = """
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS citext;

CREATE TABLE orgs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  settings jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES orgs(id),
  email citext UNIQUE,
  password_hash text,
  full_name text NOT NULL,
  wa_jid text UNIQUE,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE wa_numbers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES orgs(id),
  phone text UNIQUE NOT NULL,
  status text NOT NULL CHECK (status IN ('warming','active','standby','banned','retired')),
  warmup_until date,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE wa_sessions (
  number_id uuid NOT NULL REFERENCES wa_numbers(id),
  key text NOT NULL,
  value jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (number_id, key)
);

CREATE TABLE groups (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id uuid NOT NULL REFERENCES orgs(id),
  wa_group_jid text UNIQUE NOT NULL,
  name text NOT NULL,
  number_id uuid REFERENCES wa_numbers(id),
  is_active boolean NOT NULL DEFAULT true,
  consent_posted_at timestamptz,
  settings jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE role_assignments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id),
  role text NOT NULL CHECK (role IN ('org_admin','group_manager','member','viewer')),
  group_id uuid REFERENCES groups(id),
  granted_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, role, group_id)
);

CREATE TABLE group_members (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id uuid NOT NULL REFERENCES groups(id),
  wa_jid text NOT NULL,
  user_id uuid REFERENCES users(id),
  joined_at timestamptz NOT NULL,
  left_at timestamptz,
  UNIQUE (group_id, wa_jid, joined_at)
);

CREATE TABLE ingest_gaps (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  number_id uuid NOT NULL REFERENCES wa_numbers(id),
  started_at timestamptz NOT NULL,
  ended_at timestamptz,
  reason text NOT NULL
);

CREATE TABLE media (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id uuid NOT NULL,
  object_key text NOT NULL,
  mime_type text NOT NULL,
  size_bytes bigint NOT NULL,
  sha256 text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id uuid NOT NULL,
  group_id uuid NOT NULL REFERENCES groups(id),
  wa_msg_id text NOT NULL,
  sender_jid text NOT NULL,
  sender_user uuid REFERENCES users(id),
  type text NOT NULL,
  text text,
  media_id uuid REFERENCES media(id),
  quoted_wa_msg_id text,
  sent_at timestamptz NOT NULL,
  ingested_at timestamptz NOT NULL DEFAULT now(),
  is_deleted boolean NOT NULL DEFAULT false,
  raw jsonb NOT NULL,
  UNIQUE (group_id, wa_msg_id)
);
CREATE INDEX idx_messages_group_sent ON messages (group_id, sent_at DESC);
CREATE INDEX idx_messages_text_fts ON messages USING gin (to_tsvector('simple', coalesce(text, '')));

CREATE TABLE message_versions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  message_id uuid NOT NULL REFERENCES messages(id),
  event text NOT NULL CHECK (event IN ('edit','delete')),
  prev_text text,
  occurred_at timestamptz NOT NULL
);

CREATE TABLE update_policies (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id uuid NOT NULL REFERENCES groups(id),
  name text NOT NULL,
  description text NOT NULL,
  deadline time NOT NULL,
  days_of_week int[] NOT NULL,
  applies_to text NOT NULL DEFAULT 'all',
  member_jids text[],
  remind_after_minutes int NOT NULL DEFAULT 30,
  escalate_after_minutes int NOT NULL DEFAULT 120,
  is_active boolean NOT NULL DEFAULT true
);

CREATE TABLE update_submissions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  policy_id uuid NOT NULL REFERENCES update_policies(id),
  due_date date NOT NULL,
  member_jid text NOT NULL,
  message_id uuid REFERENCES messages(id),
  status text NOT NULL CHECK (status IN ('submitted','missed','excused','pending_review')),
  confidence real,
  detected_at timestamptz,
  UNIQUE (policy_id, due_date, member_jid)
);

CREATE TABLE reminders (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  policy_id uuid NOT NULL REFERENCES update_policies(id),
  due_date date NOT NULL,
  target_jid text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('member_dm','manager_escalation')),
  status text NOT NULL CHECK (status IN ('queued','sent','failed','superseded')),
  sent_at timestamptz,
  outcome text
);

CREATE TABLE digests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id uuid NOT NULL REFERENCES groups(id),
  digest_date date NOT NULL,
  content_md text NOT NULL,
  message_count int NOT NULL,
  posted_wa_msg_id text,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (group_id, digest_date)
);

CREATE TABLE summaries (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id uuid NOT NULL REFERENCES groups(id),
  period_start timestamptz NOT NULL,
  period_end timestamptz NOT NULL,
  title text NOT NULL,
  content_md text NOT NULL,
  topics text[] NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE embeddings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id uuid NOT NULL,
  group_id uuid NOT NULL REFERENCES groups(id),
  source_type text NOT NULL CHECK (source_type IN ('message_chunk','summary')),
  source_id uuid NOT NULL,
  chunk_text text NOT NULL,
  embedding vector(1024) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_embeddings_hnsw ON embeddings USING hnsw (embedding vector_cosine_ops);

CREATE TABLE metrics (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id uuid NOT NULL REFERENCES groups(id),
  metric_key text NOT NULL,
  member_jid text,
  value numeric NOT NULL,
  metric_date date NOT NULL,
  message_id uuid REFERENCES messages(id),
  UNIQUE NULLS NOT DISTINCT (group_id, metric_key, member_jid, metric_date)
);

CREATE TABLE audit_log (
  id bigserial PRIMARY KEY,
  org_id uuid NOT NULL,
  user_id uuid,
  action text NOT NULL,
  resource_type text,
  resource_id text,
  group_id uuid,
  ip inet,
  detail jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);
"""

TABLES = [
    "audit_log", "metrics", "embeddings", "summaries", "digests", "reminders",
    "update_submissions", "update_policies", "message_versions", "messages",
    "media", "ingest_gaps", "group_members", "role_assignments", "groups",
    "wa_sessions", "wa_numbers", "users", "orgs",
]


def upgrade() -> None:
    op.execute(DDL)


def downgrade() -> None:
    for t in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
