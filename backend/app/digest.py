"""Daily digest worker: for each active group, summarize the day's messages with
Claude, store the digest, and queue it to be posted in the group.

Idempotent per (group, date) via the digests unique constraint. Runs on a
schedule (APScheduler) and can also be invoked once for a given date."""
import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from .config import settings

TZ = ZoneInfo(settings.tz)

from .db import SessionLocal
from .llm import generate_digest
from .outbox import enqueue

log = logging.getLogger("digest")

ACTIVE_GROUPS = text(
    "SELECT id, wa_group_jid, name, settings FROM groups WHERE is_active = true"
)

DAY_MESSAGES = text("""
SELECT coalesce(u.full_name, m.sender_jid) AS sender, m.text, m.type
FROM messages m
LEFT JOIN users u ON u.id = m.sender_user
WHERE m.group_id = :g
  AND m.is_deleted = false
  AND m.sent_at >= :start AND m.sent_at < :end
ORDER BY m.sent_at
""")


def _transcript(rows) -> tuple[str, int]:
    lines = []
    for sender, body, mtype in rows:
        if body:
            lines.append(f"{sender}: {body}")
        elif mtype and mtype != "text":
            lines.append(f"{sender}: [{mtype.replace('Message', '')}]")
    return "\n".join(lines), len(lines)


def run_for_date(target: date) -> None:
    # target is a local calendar day (settings.tz); build tz-aware bounds so the
    # digest matches the label. sent_at is timestamptz, compared correctly.
    start = datetime.combine(target, time.min, TZ)
    end = start + timedelta(days=1)
    with SessionLocal() as db:
        groups = db.execute(ACTIVE_GROUPS).fetchall()

    for group_id, jid, name, gsettings in groups:
        gsettings = gsettings or {}
        if gsettings.get("digest_enabled") is False:
            continue
        with SessionLocal() as db:
            rows = db.execute(DAY_MESSAGES, {"g": group_id, "start": start, "end": end}).fetchall()
        transcript, count = _transcript(rows)
        if count == 0:
            continue

        try:
            content = generate_digest(name, transcript)
        except Exception:
            log.exception("digest generation failed for group %s on %s", name, target)
            continue

        with SessionLocal() as db:
            # Idempotent: skip if a digest already exists for this group+date.
            inserted = db.execute(
                text(
                    "INSERT INTO digests (group_id, digest_date, content_md, message_count) "
                    "VALUES (:g, :d, :c, :n) "
                    "ON CONFLICT (group_id, digest_date) DO NOTHING RETURNING id"
                ),
                {"g": group_id, "d": target, "c": content, "n": count},
            ).fetchone()
            db.commit()

        if inserted is None:
            continue  # already generated + queued on a prior run

        header = f"\U0001F4CB Daily digest — {target.isoformat()}\n\n"
        enqueue(jid, "group", header + content, dedupe_key=f"digest:{group_id}:{target.isoformat()}")
        log.info("digest queued for %s (%d messages)", name, count)


def main() -> None:
    """Run APScheduler; fire yesterday's digest daily at 07:00 local time."""
    from apscheduler.schedulers.blocking import BlockingScheduler

    logging.basicConfig(level=logging.INFO)
    sched = BlockingScheduler(timezone=TZ)

    @sched.scheduled_job("cron", hour=7, minute=0)
    def _daily():
        run_for_date(datetime.now(TZ).date() - timedelta(days=1))

    log.info("digest scheduler up")
    sched.start()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--once":
        logging.basicConfig(level=logging.INFO)
        target = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date.today()
        run_for_date(target)
    else:
        main()
