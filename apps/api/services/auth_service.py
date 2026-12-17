"""Real authentication service: Argon2id passwords, JWT access, rotating refresh tokens, CSRF, lockout."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException, Response
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.models import RefreshToken, User

ph = PasswordHasher()

PHONE_RE = re.compile(r"^[6-9]\d{9}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not PHONE_RE.match(digits):
        raise HTTPException(status_code=400, detail="Enter a valid 10-digit Indian mobile number starting with 6-9.")
    return digits


def normalize_email(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().lower()
    if not EMAIL_RE.match(cleaned):
        raise HTTPException(status_code=400, detail="Invalid email address.")
    return cleaned


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    return ph.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return bool(ph.verify(password_hash, password))
    except (VerifyMismatchError, Exception):
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "role": user.role,
        "is_agronomist": bool(user.is_agronomist),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def issue_auth_session(db: Session, response: Response, user: User) -> str:
    settings = get_settings()
    access_jwt = create_access_token(user)
    raw_refresh = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)

    rt = RefreshToken(
        id=f"rt_{uuid.uuid4().hex[:16]}",
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days),
        revoked=False,
    )
    db.add(rt)
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    response.set_cookie(
        key="gebot_access",
        value=access_jwt,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.access_token_minutes * 60,
        path="/",
    )
    response.set_cookie(
        key="gebot_refresh",
        value=raw_refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.refresh_token_days * 86400,
        path="/",
    )
    response.set_cookie(
        key="gebot_csrf",
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.refresh_token_days * 86400,
        path="/",
    )
    return csrf_token


def clear_auth_cookies(response: Response) -> None:
    for name in ("gebot_access", "gebot_refresh", "gebot_csrf"):
        response.delete_cookie(key=name, path="/")


def rotate_refresh_token(db: Session, response: Response, raw_refresh: str | None) -> User:
    if not raw_refresh:
        raise HTTPException(status_code=401, detail="Refresh token missing.")
    hashed = hash_token(raw_refresh)
    rt = db.query(RefreshToken).filter(RefreshToken.token_hash == hashed).first()
    if not rt or rt.revoked:
        if rt and rt.revoked:
            # Refresh token reuse detected -> revoke all active tokens for this user
            db.query(RefreshToken).filter(RefreshToken.user_id == rt.user_id).update({"revoked": True})
            db.commit()
        raise HTTPException(status_code=401, detail="Invalid or revoked refresh token.")

    exp = rt.expires_at if rt.expires_at.tzinfo else rt.expires_at.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        rt.revoked = True
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token expired.")

    user = db.query(User).filter(User.id == rt.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account disabled or missing.")

    rt.revoked = True
    db.flush()
    issue_auth_session(db, response, user)
    return user


def revoke_refresh_token(db: Session, raw_refresh: str | None) -> None:
    if not raw_refresh:
        return
    hashed = hash_token(raw_refresh)
    rt = db.query(RefreshToken).filter(RefreshToken.token_hash == hashed).first()
    if rt:
        rt.revoked = True
        db.commit()


def authenticate_user(db: Session, identifier: str, password: str) -> User:
    cleaned = identifier.strip()
    user: User | None = None
    if "@" in cleaned:
        user = db.query(User).filter(User.email == cleaned.lower()).first()
    else:
        digits = re.sub(r"\D", "", cleaned)
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        user = db.query(User).filter(User.phone == digits).first()

    if not user:
        raise HTTPException(status_code=401, detail="Invalid phone/email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated. Contact administrator.")

    now = datetime.now(timezone.utc)
    if user.locked_until:
        locked = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if locked > now:
            mins = max(1, int((locked - now).total_seconds() // 60) + 1)
            raise HTTPException(status_code=423, detail=f"Account temporarily locked after failed attempts. Try again in {mins} min.")

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        if user.failed_login_attempts >= 5:
            user.locked_until = now + timedelta(minutes=15)
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid phone/email or password.")

    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    return user


def serialize_user(user: User) -> dict[str, Any]:
    import json

    return {
        "id": user.id,
        "name": user.name,
        "phone": user.phone,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "is_agronomist": user.is_agronomist,
        "onboarding_status": user.onboarding_status,
        "onboarding_data": json.loads(user.onboarding_data_json or "{}"),
        "consents": json.loads(user.consents_json or "{}"),
        "language": user.language,
        "state": user.state,
        "district": user.district,
        "taluka": user.taluka,
        "village": user.village,
        "village_lgd_code": user.village_lgd_code,
        "must_change_password": user.must_change_password,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "simulated": user.simulated,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def verify_csrf_double_submit(cookie_val: str | None, header_val: str | None) -> bool:
    if not cookie_val or not header_val:
        return False
    return hmac.compare_digest(cookie_val, header_val)
