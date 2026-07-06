"""Phase 0 bootstrap: create one org + one warming number, print WA_NUMBER_ID for .env.

Usage: python -m scripts.seed_phase0 "My Org" "+919812345678"
Enroll a group later (once the bot is in it) via seed_group.py.
"""
import sys

from sqlalchemy import text

from app.db import SessionLocal


def main() -> None:
    org_name = sys.argv[1] if len(sys.argv) > 1 else "Default Org"
    phone = sys.argv[2] if len(sys.argv) > 2 else None
    if not phone:
        sys.exit("usage: python -m scripts.seed_phase0 <org_name> <phone>")

    with SessionLocal() as db:
        org_id = db.execute(
            text("INSERT INTO orgs (name) VALUES (:n) RETURNING id"), {"n": org_name}
        ).scalar()
        number_id = db.execute(
            text(
                "INSERT INTO wa_numbers (org_id, phone, status, warmup_until) "
                "VALUES (:o, :p, 'warming', now()::date + 18) RETURNING id"
            ),
            {"o": org_id, "p": phone},
        ).scalar()
        db.commit()

    print(f"ORG_ID={org_id}")
    print(f"WA_NUMBER_ID={number_id}  # put this in .env")


if __name__ == "__main__":
    main()
