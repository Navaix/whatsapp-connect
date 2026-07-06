"""wa:inbound consumer — persists gateway envelopes. Idempotent on (group_id, wa_msg_id)."""
import json
import logging
import time

import redis as redis_lib
from sqlalchemy import text

from .config import CONSUMER_GROUP, STREAM_EVENTS, STREAM_INBOUND, settings
from .db import SessionLocal

log = logging.getLogger("ingest")

UPSERT_MESSAGE = text("""
WITH grp AS (
    SELECT id, org_id FROM groups WHERE wa_group_jid = :group_jid
), med AS (
    INSERT INTO media (org_id, object_key, mime_type, size_bytes, sha256)
    SELECT grp.org_id, :object_key, :mime_type, :size_bytes, :sha256 FROM grp
    WHERE :object_key IS NOT NULL
    RETURNING id
)
INSERT INTO messages
    (org_id, group_id, wa_msg_id, sender_jid, sender_user, type, text,
     media_id, quoted_wa_msg_id, sent_at, raw)
SELECT grp.org_id, grp.id, :wa_msg_id, :sender_jid,
       (SELECT id FROM users WHERE wa_jid = :sender_jid),
       :type, :text, (SELECT id FROM med), :quoted, to_timestamp(:ts_ms / 1000.0),
       cast(:raw AS jsonb)
FROM grp
ON CONFLICT (group_id, wa_msg_id) DO NOTHING
RETURNING id
""")


def process_envelope(payload: dict) -> None:
    with SessionLocal() as db:
        media = payload.get("media") or {}
        row = db.execute(
            UPSERT_MESSAGE,
            {
                "group_jid": payload["group_jid"],
                "wa_msg_id": payload["wa_msg_id"],
                "sender_jid": payload["sender_jid"],
                "type": payload["type"],
                "text": payload.get("text"),
                "object_key": media.get("objectKey"),
                "mime_type": media.get("mimeType"),
                "size_bytes": media.get("sizeBytes"),
                "sha256": media.get("sha256"),
                "quoted": payload.get("quoted_wa_msg_id"),
                "ts_ms": payload["ts"],
                "raw": payload["raw"],
            },
        ).fetchone()
        db.commit()
        if row is None:
            # Unknown group (not enrolled) or duplicate — both fine, log the former
            log.debug("skipped %s in %s", payload["wa_msg_id"], payload["group_jid"])


def run() -> None:
    r = redis_lib.from_url(settings.redis_url, decode_responses=True)
    for stream in (STREAM_INBOUND, STREAM_EVENTS):
        try:
            r.xgroup_create(stream, CONSUMER_GROUP, id="0", mkstream=True)
        except redis_lib.exceptions.ResponseError:
            pass  # group exists

    log.info("ingest consumer up")
    while True:
        entries = r.xreadgroup(
            CONSUMER_GROUP, "ingest-1",
            {STREAM_INBOUND: ">", STREAM_EVENTS: ">"},
            count=50, block=10000,
        )
        if not entries:
            continue
        for stream, items in entries:
            for entry_id, fields in items:
                try:
                    payload = json.loads(fields["payload"])
                    if stream == STREAM_INBOUND:
                        process_envelope(payload)
                    # wa:events handling (membership, session state) lands in Phase 1
                    r.xack(stream, CONSUMER_GROUP, entry_id)
                except Exception:
                    log.exception("failed entry %s on %s — left pending", entry_id, stream)
                    time.sleep(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
