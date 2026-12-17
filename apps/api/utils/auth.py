"""Role-based access helpers and sliding-window rate limiting (cookie-only; no header spoofing)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request

from apps.api.config import get_settings

VALID_ROLES = {"farmer", "admin"}
ACCESS_COOKIE_NAME = "gebot_access"


class Actor:
    def __init__(self, user_id: str, role: str, is_agronomist: bool = False) -> None:
        self.user_id = user_id
        self.role = role
        self.is_agronomist = is_agronomist


def sign_session_token(payload: dict, secret: str) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session_token(token: str, secret: str) -> dict | None:
    try:
        raw, sig = token.rsplit(".", 1)
        expected = hmac.new(secret.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if data.get("exp", 0) < time.time():
            return None
        return data
    except Exception:
        return None


def get_current_actor(request: Request) -> Actor:
    """Authenticate strictly via signed HttpOnly session cookie. X-Role / X-User-Id headers are ignored."""
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    settings = get_settings()
    data = verify_session_token(token, settings.jwt_secret)
    if not data:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")

    role = str(data.get("role", "")).strip().lower()
    uid = str(data.get("sub", "")).strip()
    if role not in VALID_ROLES or not uid:
        raise HTTPException(status_code=401, detail="Invalid session claims.")

    return Actor(user_id=uid, role=role, is_agronomist=bool(data.get("is_agronomist", False)))


def require_roles(*allowed_roles: str):
    def _dep(actor: Actor = Depends(get_current_actor)) -> Actor:
        if actor.role not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"Role '{actor.role}' is not authorized for this action.")
        return actor

    return _dep


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        dq = self._hits[key]
        while dq and (now - dq[0]) > window_seconds:
            dq.popleft()
        if len(dq) >= max_requests:
            raise HTTPException(status_code=429, detail="Too many requests; please wait a minute and retry.")
        dq.append(now)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(bucket: str, max_per_min: int):
    def _dep(request: Request) -> None:
        client_host = request.client.host if request.client else "local"
        rate_limiter.check(f"{bucket}:{client_host}", max_requests=max_per_min, window_seconds=60)

    return _dep
