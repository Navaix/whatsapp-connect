"""Enroll a WhatsApp group for archiving (Org Admin action).

Bot must already be a participant. Get the group JID from gateway logs (…@g.us).
On enrolment the consent notice is posted to the group (DPDP) — the bot is
already present, so no participant event fires to trigger it otherwise.
Usage: python -m scripts.seed_group <org_id> <number_id> <group_jid> <name>
"""
import sys

from sqlalchemy import text

from app import consent
from app.db import SessionLocal
from app.outbox import enqueue


def main() -> None:
    if len(sys.argv) != 5:
        sys.exit("usage: python -m scripts.seed_group <org_id> <number_id> <group_jid> <name>")
    org_id, number_id, jid, name = sys.argv[1:5]
    with SessionLocal() as db:
        row = db.execute(
            text(
                "INSERT INTO groups (org_id, number_id, wa_group_jid, name) "
                "VALUES (:o, :n, :j, :nm) "
                "ON CONFLICT (wa_group_jid) DO UPDATE SET is_active = true "
                "RETURNING id, consent_posted_at"
            ),
            {"o": org_id, "n": number_id, "j": jid, "nm": name},
        ).fetchone()
        gid, consent_posted_at = row
        posted = False
        if consent_posted_at is None:
            enqueue(jid, "group", consent.FULL_NOTICE, dedupe_key=f"consent:{gid}:first")
            db.execute(text("UPDATE groups SET consent_posted_at = now() WHERE id = :g"), {"g": gid})
            posted = True
        db.commit()
    note = "consent queued" if posted else "consent already posted"
    print(f"GROUP_ID={gid} enrolled: {name} ({jid}) — {note}")


if __name__ == "__main__":
    main()
