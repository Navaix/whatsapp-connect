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
    # RBAC lands with auth in Phase 1; Phase 0 smoke endpoint
    rows = db.execute(
        text("SELECT id, name, wa_group_jid, is_active FROM groups ORDER BY name")
    ).mappings().all()
    return {"groups": [dict(r) for r in rows]}
