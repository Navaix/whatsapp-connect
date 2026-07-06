from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import get_db

app = FastAPI(title="whatsapp-connect backend", version="0.1.0")


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/v1/groups")
def list_groups(db: Session = Depends(get_db)):
    # RBAC/auth lands in a later PR; internal-only for now.
    rows = db.execute(
        text("SELECT id, name, wa_group_jid, is_active, consent_posted_at FROM groups ORDER BY name")
    ).mappings().all()
    return {"groups": [dict(r) for r in rows]}


# NOTE: the endpoints below expose full retained group history with NO auth/RBAC.
# Internal-network only until the RBAC PR (RBAC-SPEC.md) lands — do not expose publicly.
@app.get("/api/v1/groups/{group_id}/messages")
def group_messages(group_id: str, limit: int = 100, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 500))
    rows = db.execute(
        text("""
            SELECT m.wa_msg_id, coalesce(u.full_name, m.sender_jid) AS sender,
                   m.type, m.text, m.sent_at, m.is_deleted
            FROM messages m
            LEFT JOIN users u ON u.id = m.sender_user
            WHERE m.group_id = :g
            ORDER BY m.sent_at DESC
            LIMIT :lim
        """),
        {"g": group_id, "lim": limit},
    ).mappings().all()
    return {"messages": [dict(r) for r in rows]}


@app.get("/api/v1/groups/{group_id}/digests")
def group_digests(group_id: str, limit: int = 30, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 90))
    rows = db.execute(
        text("""
            SELECT digest_date, content_md, message_count, created_at
            FROM digests WHERE group_id = :g
            ORDER BY digest_date DESC LIMIT :lim
        """),
        {"g": group_id, "lim": limit},
    ).mappings().all()
    return {"digests": [dict(r) for r in rows]}
