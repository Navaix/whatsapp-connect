# Phase 0 Runbook — pair a number, archive first messages

Prereqs: shared `cloud-dap-net` up (postgres/redis/minio); `.env` filled from `.env.example`.

## 1. Migrate DB
```bash
cp .env.example .env      # then edit secrets
docker compose run --rm wa-migrate
```

## 2. Register org + number
```bash
docker compose run --rm wa-backend python -m scripts.seed_phase0 "Acme Ops" "+919812345678"
# copy WA_NUMBER_ID into .env
```

## 3. Start gateway + pair
```bash
docker compose up -d wa-gateway
# fetch QR (admin token from .env), scan from the dedicated phone:
curl -H "Authorization: Bearer $GATEWAY_ADMIN_TOKEN" http://localhost:8090/qr -o qr.png && open qr.png
```
`GET /health` shows `connection: open` once paired.

## 4. Enroll a group
Add the bot number to a WhatsApp group, then grab its `…@g.us` JID from gateway logs:
```bash
docker compose logs -f wa-gateway | grep g.us
docker compose run --rm wa-backend python -m scripts.seed_group <ORG_ID> <WA_NUMBER_ID> <GROUP_JID> "Ops North"
```

## 5. Start ingest + backend, verify capture
```bash
docker compose up -d wa-backend wa-ingest
# send a message in the group, then:
curl http://localhost:8091/api/v1/groups
docker compose run --rm wa-backend python -c \
  "from app.db import SessionLocal; from sqlalchemy import text; \
   print(SessionLocal().execute(text('SELECT count(*) FROM messages')).scalar())"
```

**Exit criteria met** when the count rises as messages arrive and media lands in the `wa-media` MinIO bucket.

## Notes
- Number is created in `warming` status → gateway applies warmup send caps automatically.
- Logged-out/ban closes gateway with exit 1 (no auto re-pair) — see `RISKS-AND-COMPLIANCE.md` §5.
- Consent notice auto-post is Phase 1; for now post it manually before enrolling a real group.
