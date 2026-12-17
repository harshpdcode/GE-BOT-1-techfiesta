"""Role-based access, scoped ownership helpers, CSRF enforcement, robot bearer auth, and rate limiting."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import TypeVar

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Query, Session

from apps.api.database import get_db
from apps.api.models import Robot, User
from apps.api.services.auth_service import decode_access_token, hash_token, verify_csrf_double_submit

VALID_ROLES = {"farmer", "admin"}
ACCESS_COOKIE_NAME = "gebot_access"
REFRESH_COOKIE_NAME = "gebot_refresh"
CSRF_COOKIE_NAME = "gebot_csrf"

TModel = TypeVar("TModel")


class Actor:
    def __init__(self, user_id: str, role: str, is_agronomist: bool = False) -> None:
        self.user_id = user_id
        self.role = role
        self.is_agronomist = is_agronomist


def _actor_from_request(request: Request, db: Session | None = None) -> Actor | None:
    token = request.cookies.get(ACCESS_COOKIE_NAME)
    if not token:
        return None
    data = decode_access_token(token)
    if not data:
        return None
    role = str(data.get("role", "")).strip().lower()
    uid = str(data.get("sub", "")).strip()
    if role not in VALID_ROLES or not uid:
        return None
    if db is not None:
        u = db.query(User).filter(User.id == uid).first()
        if not u or not u.is_active:
            return None
        return Actor(user_id=u.id, role=u.role, is_agronomist=bool(u.is_agronomist))
    return Actor(user_id=uid, role=role, is_agronomist=bool(data.get("is_agronomist", False)))


def get_current_actor(request: Request, db: Session = Depends(get_db)) -> Actor:
    """Authenticate strictly via signed JWT HttpOnly cookie + CSRF double-submit on unsafe methods.

    X-Role and X-User-Id headers are completely ignored.
    """
    actor = _actor_from_request(request, db=db)
    if not actor:
        raise HTTPException(status_code=401, detail="Authentication required.")

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
        csrf_header = request.headers.get("X-CSRF-Token")
        if csrf_cookie and not verify_csrf_double_submit(csrf_cookie, csrf_header):
            raise HTTPException(status_code=403, detail="Invalid or missing CSRF token.")

    return actor


def get_optional_actor(request: Request, db: Session = Depends(get_db)) -> Actor | None:
    return _actor_from_request(request, db=db)


def require_roles(*allowed_roles: str):
    def _dep(actor: Actor = Depends(get_current_actor)) -> Actor:
        if actor.role not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"Role '{actor.role}' is not authorized for this action.")
        return actor

    return _dep


def scoped_query(db: Session, model: type[TModel], actor: Actor, owner_field: str = "user_id") -> Query:
    """Filter queries by authenticated owner unless actor is an admin."""
    q = db.query(model)
    if actor.role == "admin":
        return q
    return q.filter(getattr(model, owner_field) == actor.user_id)


def require_owned(record: Any, actor: Actor, owner_field: str = "user_id", label: str = "Resource") -> Any:
    if record is None:
        raise HTTPException(status_code=404, detail=f"{label} not found.")
    if actor.role == "admin":
        return record
    if getattr(record, owner_field, None) != actor.user_id:
        raise HTTPException(status_code=403, detail=f"You do not have access to this {label.lower()}.")
    return record


def get_robot_actor(request: Request, db: Session = Depends(get_db)) -> Robot:
    """Device bearer-token authentication for GE-BOT-1 robot and simulator endpoints."""
    auth_hdr = request.headers.get("Authorization", "")
    if not auth_hdr.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Robot bearer token required.")
    raw_token = auth_hdr[7:].strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="Robot bearer token empty.")
    robot = db.query(Robot).filter(Robot.token_hash == hash_token(raw_token)).first()
    if not robot:
        raise HTTPException(status_code=401, detail="Invalid or revoked robot token.")
    return robot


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
