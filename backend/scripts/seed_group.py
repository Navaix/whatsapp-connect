"""Enroll a WhatsApp group for archiving (Org Admin action).

Bot must already be a participant. Get the group JID from gateway logs (…@g.us).
Usage: python -m scripts.seed_group <org_id> <number_id> <group_jid> <name>
"""
import sys

from sqlalchemy import text

from app.db import SessionLocal


def main() -> None:
    if len(sys.argv) != 5:
        sys.exit("usage: python -m scripts.seed_group <org_id> <number_id> <group_jid> <name>")
    org_id, number_id, jid, name = sys.argv[1:5]
    with SessionLocal() as db:
        gid = db.execute(
            text(
                "INSERT INTO groups (org_id, number_id, wa_group_jid, name) "
                "VALUES (:o, :n, :j, :nm) "
                "ON CONFLICT (wa_group_jid) DO UPDATE SET is_active = true RETURNING id"
            ),
            {"o": org_id, "n": number_id, "j": jid, "nm": name},
        ).scalar()
        db.commit()
    print(f"GROUP_ID={gid} enrolled: {name} ({jid})")


if __name__ == "__main__":
    main()
