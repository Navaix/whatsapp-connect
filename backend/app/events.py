"""wa:events consumer logic: membership tracking, message edit/delete versioning,
consent auto-post, and ingest-gap logging. Called from the ingest loop."""
import json
import logging
from datetime import date, datetime, timezone

from sqlalchemy import text

from . import consent
from .db import SessionLocal
from .outbox import enqueue

log = logging.getLogger("events")

GROUP = text("SELECT id, org_id, name, consent_posted_at FROM groups WHERE wa_group_jid = :jid AND is_active = true")


def _handle_participants(db, payload: dict) -> None:
    group_jid = payload.get("id")
    action = payload.get("action")
    participants: list[str] = payload.get("participants") or []
    if not group_jid or not action:
        return
    grp = db.execute(GROUP, {"jid": group_jid}).fetchone()
    if grp is None:
        return  # not enrolled — ignore
    group_id, org_id, name, consent_posted_at = grp
    now = datetime.now(timezone.utc)

    if action == "add":
        for jid in participants:
            db.execute(
                text(
                    "INSERT INTO group_members (group_id, wa_jid, user_id, joined_at) "
                    "VALUES (:g, :j, (SELECT id FROM users WHERE wa_jid = :j), :t) "
                    "ON CONFLICT (group_id, wa_jid, joined_at) DO NOTHING"
                ),
                {"g": group_id, "j": jid, "t": now},
            )
        # Consent: full notice the first time (join/enrolment), else a short re-notice.
        if consent_posted_at is None:
            enqueue(group_jid, "group", consent.FULL_NOTICE, dedupe_key=f"consent:{group_id}:first")
            db.execute(
                text("UPDATE groups SET consent_posted_at = :t WHERE id = :g"),
                {"t": now, "g": group_id},
            )
        else:
            # Dedupe per group per day so repeated joins don't spam the group.
            enqueue(
                group_jid, "group", consent.NEW_MEMBER_NOTICE,
                dedupe_key=f"consent:{group_id}:{date.today().isoformat()}",
            )
    elif action == "remove":
        for jid in participants:
            db.execute(
                text(
                    "UPDATE group_members SET left_at = :t "
                    "WHERE group_id = :g AND wa_jid = :j AND left_at IS NULL"
                ),
                {"t": now, "g": group_id, "j": jid},
            )


def _handle_message_update(db, payload: dict) -> None:
    upd = payload.get("update") or {}
    key = upd.get("key") or {}
    group_jid = key.get("remoteJid")
    wa_msg_id = key.get("id")
    if not group_jid or not wa_msg_id:
        return
    change = upd.get("update") or {}

    row = db.execute(
        text(
            "SELECT m.id, m.text FROM messages m JOIN groups g ON g.id = m.group_id "
            "WHERE g.wa_group_jid = :jid AND m.wa_msg_id = :mid"
        ),
        {"jid": group_jid, "mid": wa_msg_id},
    ).fetchone()
    if row is None:
        return  # message not archived (gap / pre-enrolment)
    message_id, prev_text = row
    now = datetime.now(timezone.utc)

    # Deletion ("delete for everyone"): message body cleared or revoke stub.
    is_delete = change.get("message") is None and (
        "message" in change or change.get("messageStubType") is not None
    )
    if is_delete:
        db.execute(
            text(
                "INSERT INTO message_versions (message_id, event, prev_text, occurred_at) "
                "VALUES (:m, 'delete', :p, :t)"
            ),
            {"m": message_id, "p": prev_text, "t": now},
        )
        db.execute(text("UPDATE messages SET is_deleted = true WHERE id = :m"), {"m": message_id})
        return

    # Edit: an editedMessage payload carries the new text.
    edited = (change.get("message") or {}).get("editedMessage")
    if edited:
        db.execute(
            text(
                "INSERT INTO message_versions (message_id, event, prev_text, occurred_at) "
                "VALUES (:m, 'edit', :p, :t)"
            ),
            {"m": message_id, "p": prev_text, "t": now},
        )


def _handle_session(db, payload: dict) -> None:
    number_id = payload.get("number_id")
    state = payload.get("state")
    if not number_id:
        return
    if state == "close":
        reason = "ban" if payload.get("logged_out") else "session_drop"
        # Open a gap if one isn't already open for this number.
        open_gap = db.execute(
            text("SELECT 1 FROM ingest_gaps WHERE number_id = :n AND ended_at IS NULL LIMIT 1"),
            {"n": number_id},
        ).fetchone()
        if open_gap is None:
            db.execute(
                text("INSERT INTO ingest_gaps (number_id, started_at, reason) VALUES (:n, now(), :r)"),
                {"n": number_id, "r": reason},
            )
    elif state == "open":
        db.execute(
            text("UPDATE ingest_gaps SET ended_at = now() WHERE number_id = :n AND ended_at IS NULL"),
            {"n": number_id},
        )


def process_event(payload: dict) -> None:
    kind = payload.get("kind")
    with SessionLocal() as db:
        if kind == "participants":
            _handle_participants(db, payload)
        elif kind == "message_update":
            _handle_message_update(db, payload)
        elif kind == "session":
            _handle_session(db, payload)
        db.commit()
