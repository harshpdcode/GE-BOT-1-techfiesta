"""Role-based access helpers and sliding-window rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Depends, Header, HTTPException, Request

VALID_ROLES = {"farmer", "expert", "admin"}


class Actor:
    def __init__(self, user_id: str, role: str) -> None:
        self.user_id = user_id
        self.role = role


def get_current_actor(
    x_role: str | None = Header(default="farmer"),
    x_user_id: str | None = Header(default="farmer_demo"),
) -> Actor:
    role = (x_role or "farmer").strip().lower()
    if role not in VALID_ROLES:
        raise HTTPException(status_code=403, detail=f"Invalid role '{role}'.")
    uid = (x_user_id or f"{role}_demo").strip() or f"{role}_demo"
    return Actor(user_id=uid, role=role)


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
