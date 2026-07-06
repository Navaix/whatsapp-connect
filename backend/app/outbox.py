"""Helper to queue outbound messages to the gateway (wa:outbound stream)."""
import json

import redis as redis_lib

from .config import STREAM_OUTBOUND, settings

_redis: redis_lib.Redis | None = None


def _r() -> redis_lib.Redis:
    global _redis
    if _redis is None:
        _redis = redis_lib.from_url(settings.redis_url, decode_responses=True)
    return _redis


def enqueue(to_jid: str, kind: str, text: str, dedupe_key: str, not_before_ms: int | None = None) -> None:
    """Queue a send. dedupe_key must be stable for the logical message so retries
    and redeliveries never double-send (gateway dedupes on it)."""
    payload = {
        "dedupe_key": dedupe_key,
        "to_jid": to_jid,
        "kind": kind,  # 'group' | 'dm'
        "text": text,
    }
    if not_before_ms is not None:
        payload["not_before"] = not_before_ms
    # Gateway reads the entry's first field value; keep the "payload" name
    # consistent with wa:inbound.
    _r().xadd(STREAM_OUTBOUND, {"payload": json.dumps(payload)})
