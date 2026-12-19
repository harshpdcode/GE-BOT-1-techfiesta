"""Authentication routes: registration, login, refresh rotation, logout, CSRF, and profile."""

from __future__ import annotations

import json
import secrets
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.models import AppSetting, AuditLog, Field as FarmField, Robot, User
from apps.api.services.auth_service import (
    authenticate_user,
    clear_auth_cookies,
    hash_password,
    issue_auth_session,
    normalize_email,
    normalize_phone,
    revoke_refresh_token,
    rotate_refresh_token,
    serialize_user,
    verify_password,
)
from apps.api.utils.auth import Actor, REFRESH_COOKIE_NAME, enforce_rate_limit, get_current_actor

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()

PRIVACY_NOTICES = {
    "en": "GE-BOT-1 stores only your name, phone, village/farm map, leaf photos, and soil test values needed to give crop guidance. Leaf photo GPS EXIF is stripped unless you consent. You can export or ask an admin to delete your data at any time.",
    "hi": "GE-BOT-1 केवल आपका नाम, फोन, गांव/खेत का नक्शा, पत्ती की फोटो और मिट्टी जांच मान फसल सलाह देने के लिए सहेजता है। आपकी सहमति के बिना फोटो की GPS लोकेशन हटा दी जाती है।",
    "mr": "GE-BOT-1 पिकाच्या सल्ल्यासाठी आवश्यक तेवढीच माहिती (नाव, फोन, गाव/शेताचा नकाशा, पानांचे फोटो, माती परीक्षण) साठवते. तुमच्या परवानगीशिवाय फोटोमधील GPS लोकेशन काढले जाते.",
    "gu": "GE-BOT-1 પાકની સલાહ આપવા માટે જરૂરી તમારું નામ, ફોન, ગામ/ખેતરનો નકશો, પાંદડાના ફોટા અને માટી પરીક્ષણ માહિતી જ સાચવે છે. તમારી સંમતિ વિના ફોટોનું GPS સ્થાન દૂર કરવામાં આવે છે.",
}


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=10, max_length=18)
    email: str | None = None
    password: str = Field(..., min_length=8, max_length=128)
    language: str = "en"
    consent_data_use: bool = False
    consent_photo_use: bool = False
    consent_exif_location: bool = False


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=160)


@router.get("/privacy-notice")
def get_privacy_notice(language: str = "en") -> dict[str, str]:
    return {"language": language, "notice": PRIVACY_NOTICES.get(language, PRIVACY_NOTICES["en"])}


@router.get("/demo-access")
def get_demo_access(actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    setting = db.query(AppSetting).filter(AppSetting.key == f"shared_demo_access:{actor.user_id}").first()
    enabled = bool(json.loads(setting.value_json).get("enabled", False)) if setting else False
    if not enabled:
        return {"enabled": False, "robot_count": 0, "robots": [], "fields": []}
    robots = db.query(Robot).filter(Robot.owner_user_id == actor.user_id, Robot.simulated.is_(True), Robot.last_lat.isnot(None), Robot.last_lon.isnot(None)).all()
    fields = db.query(FarmField).filter(FarmField.user_id == actor.user_id, FarmField.simulated.is_(True)).order_by(FarmField.district, FarmField.name).all()
    return {"enabled": True, "robot_count": len(robots), "robots": [{"name": r.name, "status": r.status, "battery_v": r.battery_v, "lat": r.last_lat, "lon": r.last_lon, "last_seen_at": r.last_seen_at.isoformat() if r.last_seen_at else None} for r in robots], "fields": [{"name": f.name, "crop_id": f.crop_id, "stage": f.stage, "state": f.state, "district": f.district, "village": f.village_or_block, "lat": f.lat, "lon": f.lon} for f in fields]}


@router.get("/csrf")
def get_csrf_cookie(response: Response) -> dict[str, str]:
    tok = secrets.token_urlsafe(32)
    response.set_cookie(
        key="gebot_csrf",
        value=tok,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return {"csrf_token": tok}


@router.post("/register", status_code=201, dependencies=[Depends(enforce_rate_limit("login", settings.rate_limit_login_per_min))])
def register_farmer(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not (payload.consent_data_use and payload.consent_photo_use):
        raise HTTPException(status_code=400, detail="Data use and crop photo consent are required to register.")

    phone = normalize_phone(payload.phone)
    email = normalize_email(payload.email) if payload.email else None
    if db.query(User).filter(User.phone == phone).first():
        raise HTTPException(status_code=409, detail="A user with this phone number already exists.")
    if email and db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="A user with this email already exists.")

    uid = f"usr_{uuid.uuid4().hex[:10]}"
    consents = {
        "data_use": payload.consent_data_use,
        "photo_use": payload.consent_photo_use,
        "exif_location": payload.consent_exif_location,
        "privacy_notice_version": "2026-12",
    }
    user = User(
        id=uid,
        name=payload.name.strip(),
        phone=phone,
        email=email,
        password_hash=hash_password(payload.password),
        role="farmer",
        is_active=True,
        is_agronomist=False,
        onboarding_status="step_1",
        consents_json=json.dumps(consents),
        language=payload.language,
        simulated=False,
    )
    db.add(user)
    db.add(
        AuditLog(
            actor_role="farmer",
            actor_id=uid,
            action="register_farmer",
            target_type="user",
            target_id=uid,
            details_json=json.dumps({"language": payload.language}),
        )
    )
    db.commit()
    csrf = issue_auth_session(db, response, user)
    return {"user": serialize_user(user), "csrf_token": csrf}


@router.post("/login", dependencies=[Depends(enforce_rate_limit("login", settings.rate_limit_login_per_min))])
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = authenticate_user(db, payload.identifier, payload.password)
    csrf = issue_auth_session(db, response, user)
    db.add(
        AuditLog(
            actor_role=user.role,
            actor_id=user.id,
            action="login",
            target_type="user",
            target_id=user.id,
            details_json="{}",
        )
    )
    db.commit()
    return {"user": serialize_user(user), "csrf_token": csrf}


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    user = rotate_refresh_token(db, response, request.cookies.get(REFRESH_COOKIE_NAME))
    return {"user": serialize_user(user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, str]:
    revoke_refresh_token(db, request.cookies.get(REFRESH_COOKIE_NAME))
    clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.get("/me")
def me(actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    return {"user": serialize_user(user)}


@router.patch("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Name must be at least 2 characters.")
    email = normalize_email(payload.email)
    if email and db.query(User).filter(User.email == email, User.id != user.id).first():
        raise HTTPException(status_code=409, detail="That email is already used by another account.")
    user.name = name
    user.email = email
    db.add(AuditLog(actor_role=actor.role, actor_id=actor.user_id, action="update_profile", target_type="user", target_id=user.id))
    db.commit()
    return {"user": serialize_user(user)}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user or not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    db.add(AuditLog(actor_role=actor.role, actor_id=actor.user_id, action="change_password", target_type="user", target_id=user.id))
    db.commit()
    return {"status": "password_updated"}
