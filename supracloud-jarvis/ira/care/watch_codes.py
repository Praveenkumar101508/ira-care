"""Pairing a watch by the code the watch shows.

The usual way to pair is a long code made on the dashboard and typed on the watch (`cp1.…`,
about 55 characters). Nobody can type that on a watch face, least of all the older people
IRA CARE is for (8 December 2026, Galaxy Watch 4). This turns it round, the way a TV pairs:

1. the watch asks for a code (`start`) and shows it: six letters and digits, like ``K7P-4QX``;
2. someone in the family types it on the dashboard, on the person's page (`claim`);
3. the watch, asking every few seconds with a secret only it holds (`check`), is handed an
   ordinary pairing code for that person and pairs with it through ``/devices/pair``.

Why it holds together:

- The short code only names a request. It is never a credential: whoever types it must be
  signed in and allowed to manage watches for that person, and nothing that can pair is ever
  returned to them.
- What pairs is the ordinary pairing code, made by ``repository.create_device`` inside the
  family's own workspace, so its single use, its 15 minutes and the row-level security that
  keeps families apart are exactly those of the usual way.
- Only the watch can collect it: the check needs the watch's secret (32 random bytes, kept
  here as a SHA-256 hash), and it is handed over once.
- A short code is a request in Redis, not a database row: it belongs to no family until it
  is claimed, and it lasts ten minutes. A code is claimed at most once (GETDEL).
- Every step is rationed per address in ``routes`` (start, check, claim).
"""
from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any, Optional

from utils.redis_client import get_redis

#: How long a code on the watch can be typed on the dashboard.
CODE_TTL_S = 600
#: How often the watch is asked to check.
CHECK_EVERY_S = 3
#: Six characters from the alphabet of the long codes (no 0/O or 1/I/L): 32**6, about a
#: billion. Guessing is pointless without a sign-in that may manage the person's watches,
#: and claims are rationed.
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6

_CODE_KEY = "care:watchcode:code:"
_CHECK_KEY = "care:watchcode:check:"


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def shown(code: str) -> str:
    """The code as the watch shows it: ``K7P4QX`` → ``K7P-4QX``."""
    return f"{code[:3]}-{code[3:]}"


def normalise(typed: str) -> Optional[str]:
    """What was typed on the dashboard, as stored: upper case, without spaces or dashes.
    None when it cannot be a code (the alphabet has no 0, O, 1, I or L, so none is shown)."""
    code = "".join(ch for ch in (typed or "").upper() if not ch.isspace() and ch not in "-_.")
    if len(code) != CODE_LENGTH or any(ch not in ALPHABET for ch in code):
        return None
    return code


async def start(model: str = "", app_version: str = "") -> dict[str, Any]:
    """A new code for a watch to show, and the secret the watch checks with."""
    redis = get_redis()
    check_secret = secrets.token_urlsafe(32)
    check_hash = _hash(check_secret)
    for _ in range(8):
        code = new_code()
        request = json.dumps({"check": check_hash, "model": model[:80], "app_version": app_version[:40]})
        if await redis.set(_CODE_KEY + code, request, ex=CODE_TTL_S, nx=True):
            break
    else:  # eight collisions in a billion: something is wrong, say so rather than loop
        raise RuntimeError("could not find a free watch code")
    await redis.set(_CHECK_KEY + check_hash, json.dumps({"status": "waiting"}), ex=CODE_TTL_S)
    return {"code": shown(code), "check_secret": check_secret,
            "expires_in": CODE_TTL_S, "check_every_s": CHECK_EVERY_S}


async def check(check_secret: str) -> Optional[dict[str, Any]]:
    """Where the watch's request stands. None: unknown or expired. Once someone has typed
    the code, the pairing code is handed over, once."""
    redis = get_redis()
    key = _CHECK_KEY + _hash(check_secret)
    raw = await redis.get(key)
    if raw is None:
        return None
    state = json.loads(raw)
    if state.get("status") != "ready":
        ttl = await redis.ttl(key)
        return {"status": "waiting", "expires_in": max(int(ttl), 0)}
    raw = await redis.getdel(key)   # handed over once: a second check finds nothing
    if raw is None:
        return None
    return {"status": "ready", "pairing_code": json.loads(raw)["pairing_code"]}


async def take(typed: str) -> Optional[dict[str, Any]]:
    """The watch request a typed code names, taken so that no one else can claim it.
    None: no watch is showing that code (wrong, expired or already claimed)."""
    code = normalise(typed)
    if code is None:
        return None
    raw = await get_redis().getdel(_CODE_KEY + code)
    return json.loads(raw) if raw else None


async def put_back(typed: str, request: dict[str, Any]) -> None:
    """Undo `take` when the claim could not be finished, so the watch's code still works."""
    code = normalise(typed)
    if code is not None:
        await get_redis().set(_CODE_KEY + code, json.dumps(request), ex=CODE_TTL_S, nx=True)


async def hand_over(request: dict[str, Any], pairing_code: str) -> bool:
    """Leave the pairing code for the watch's next check. False if the watch has stopped
    waiting (its request expired between the claim and now)."""
    redis = get_redis()
    key = _CHECK_KEY + request["check"]
    ttl = await redis.ttl(key)
    if ttl is None or int(ttl) <= 0:
        return False
    # At least a minute left, so a code claimed in the last seconds still reaches the watch.
    await redis.set(key, json.dumps({"status": "ready", "pairing_code": pairing_code}), ex=max(int(ttl), 60), xx=True)
    return True
