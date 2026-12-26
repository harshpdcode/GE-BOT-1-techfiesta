"""Admin-only control center endpoints (users, fleet, service requests, cases, KB, products, translations, reports, audit)."""

from __future__ import annotations

import csv
import io
import json
import math
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field as PydField
from sqlalchemy import func
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.models import (
    Alert,
    AppSetting,
    AuditLog,
    CellStatus,
    CropSuggestion,
    Escalation,
    Farm,
    FertilizerPlan,
    Field as LegacyField,
    KnowledgeIntervention,
    OrganicProduct,
    PatrolSession,
    Plot,
    ReportRecord,
    RefreshToken,
    Robot,
    Scan,
    SensorReading,
    ServiceRequest,
    SoilTest,
    TranslationReview,
    User,
)
from apps.api.services.auth_service import hash_password, hash_token, normalize_email, serialize_user
from apps.api.services.demo_mode import ensure_farmer_demo_history
from apps.api.services.classifier_service import get_classifier_service
from apps.api.services.gemini_service import get_gemini_service
from apps.api.services.geo_service import area_conversions
from apps.api.services.knowledge_service import get_knowledge_store
from apps.api.services.report_service import export_table_xlsx, generate_farm_pdf_report
from apps.api.utils.auth import Actor, require_roles

router = APIRouter(prefix="/api/admin", tags=["admin"])
settings = get_settings()
logger = logging.getLogger(__name__)


class AdminUserUpdate(BaseModel):
    name: str = PydField(..., min_length=2, max_length=120)
    email: str | None = PydField(default=None, max_length=160)


class AdminUserPasswordUpdate(BaseModel):
    password: str = PydField(..., min_length=8, max_length=128)


def _safe_geojson(raw: str | None) -> Any:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return None
        def clean(value: Any) -> Any:
            if isinstance(value, float):
                return value if math.isfinite(value) else None
            if isinstance(value, list):
                return [clean(item) for item in value]
            if isinstance(value, dict):
                return {key: clean(item) for key, item in value.items()}
            return value
        return clean(parsed)
    except (TypeError, json.JSONDecodeError):
        return None


def _finite_or_none(value: float | None) -> float | None:
    return value if value is not None and math.isfinite(value) else None


def _ensure_regional_preview_records(db: Session) -> None:
    """Keep clearly labeled map preview rows available on persistent deployments."""
    if not db.query(User.id).filter(User.id == "farmer_demo").first():
        db.add(User(id="farmer_demo", name="Demo Smallholder Farmer", role="farmer", language="gu", district="Anand", simulated=True, is_active=False))
        db.flush()
    samples = [
        ("shared_demo_field_01", "Pune Tomato Demo Plot", "tomato", "Maharashtra", "Pune", "Narayangaon", 19.1200, 73.9750),
        ("shared_demo_field_02", "Pune Onion Demo Plot", "onion", "Maharashtra", "Pune", "Junnar", 19.2050, 73.8750),
        ("shared_demo_field_03", "Nashik Grape Demo Plot", "grape", "Maharashtra", "Nashik", "Niphad", 20.0750, 74.1050),
        ("shared_demo_field_04", "Anand Tomato Demo Plot", "tomato", "Gujarat", "Anand", "Anand Block", 22.5640, 72.9280),
        ("shared_demo_field_05", "Deesa Potato Demo Plot", "potato", "Gujarat", "Banaskantha", "Deesa", 24.2580, 72.1900),
        ("shared_demo_field_06", "Rajkot Groundnut Demo Plot", "groundnut", "Gujarat", "Rajkot", "Gondal", 21.9610, 70.7990),
    ]
    for fid, name, crop, state, district, village, lat, lon in samples:
        if not db.query(LegacyField.id).filter(LegacyField.id == fid).first():
            db.add(LegacyField(id=fid, user_id="farmer_demo", name=name, crop_id=crop, state=state, district=district, village_or_block=village, lat=lat, lon=lon, simulated=True))
    demo_bots = [
        ("SIM-GEBOT-PN-01", "GE-BOT-1 Demo Pune", 12.4, 19.1200, 73.9750, "patrolling"),
        ("SIM-GEBOT-GJ-01", "GE-BOT-1 Demo Anand", 12.1, 22.5640, 72.9280, "online"),
        ("SIM-GEBOT-GJ-02", "GE-BOT-1 Demo Deesa", 11.8, 24.2580, 72.1900, "online"),
    ]
    for serial, name, battery, lat, lon, status in demo_bots:
        if not db.query(Robot.id).filter(Robot.serial == serial).first():
            db.add(Robot(id=serial.lower().replace("-", "_"), name=name, serial=serial, owner_user_id="farmer_demo", firmware="demo-1.0", battery_v=battery, mode="auto", last_lat=lat, last_lon=lon, last_seen_at=datetime.now(timezone.utc), status=status, simulated=True))
    db.commit()


def _audit(db: Session, actor: Actor, action: str, target_type: str, target_id: str, details: dict[str, Any] | None = None) -> None:
    db.add(
        AuditLog(
            actor_role=actor.role,
            actor_id=actor.user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details_json=json.dumps(details or {}),
        )
    )


def _load_admin_regional_map(user_id: str | None, actor: Actor, db: Session) -> dict[str, Any]:
    """Return real farm, plot, recent scan and robot coordinates for the admin map."""
    if not user_id:
        _ensure_regional_preview_records(db)
    farms_query = db.query(Farm)
    plots_query = db.query(Plot)
    if user_id:
        if not db.query(User.id).filter(User.id == user_id).first():
            raise HTTPException(status_code=404, detail="User not found.")
        farms_query = farms_query.filter(Farm.user_id == user_id)
        plots_query = plots_query.filter(Plot.user_id == user_id)
    farms = farms_query.all()
    plots = plots_query.all()
    legacy_fields_query = db.query(LegacyField)
    if user_id:
        legacy_fields_query = legacy_fields_query.filter(LegacyField.user_id == user_id)
    legacy_fields = legacy_fields_query.all()
    farm_by_id = {f.id: f for f in farms}
    plot_by_id = {p.id: p for p in plots}
    scans_query = db.query(Scan).filter(Scan.plot_id.isnot(None))
    robots_query = db.query(Robot)
    cases_query = db.query(Escalation).filter(Escalation.status != "resolved")
    if user_id:
        scans_query = scans_query.filter(Scan.user_id == user_id)
        robots_query = robots_query.filter(Robot.owner_user_id == user_id)
        cases_query = cases_query.filter(Escalation.farmer_id == user_id)
    scans = scans_query.order_by(Scan.created_at.desc()).limit(500).all()
    legacy_scan_query = db.query(Scan).filter(Scan.field_id.isnot(None))
    if user_id:
        legacy_scan_query = legacy_scan_query.filter(Scan.user_id == user_id)
    legacy_scans = legacy_scan_query.order_by(Scan.created_at.desc()).limit(500).all()
    robots = robots_query.all()
    cases = cases_query.order_by(Escalation.created_at.desc()).limit(200).all()
    cell_query = db.query(CellStatus)
    if plots:
        cell_query = cell_query.filter(CellStatus.plot_id.in_([p.id for p in plots]))
    elif user_id:
        cell_query = cell_query.filter(CellStatus.plot_id == "__none__")
    cells = cell_query.all()
    cell_counts: dict[str, dict[str, int]] = {}
    for cell in cells:
        item = cell_counts.setdefault(cell.plot_id, {"green": 0, "yellow": 0, "red": 0, "grey": 0})
        state = cell.status if cell.status in item else "grey"
        item[state] += 1
    _audit(db, actor, "view_regional_map", "regional_map", user_id or "all_farms", {"farms": len(farms), "selected_user_id": user_id})
    db.commit()
    return {
        "farms": [{"id": f.id, "user_id": f.user_id, "name": f.name, "district": f.district, "village": f.village, "lat": _finite_or_none(f.centroid_lat), "lon": _finite_or_none(f.centroid_lon), "boundary_geojson": _safe_geojson(f.boundary_geojson), "plot_count": sum(1 for p in plots if p.farm_id == f.id), "simulated": f.simulated} for f in farms],
        "plots": [{"id": p.id, "user_id": p.user_id, "farm_id": p.farm_id, "farm_name": farm_by_id[p.farm_id].name if p.farm_id in farm_by_id else "", "district": farm_by_id[p.farm_id].district if p.farm_id in farm_by_id else "", "name": p.name, "crop_id": p.crop_id, "geometry_geojson": _safe_geojson(p.geometry_geojson), "lat": _finite_or_none(p.centroid_lat), "lon": _finite_or_none(p.centroid_lon), "cells": cell_counts.get(p.id, {"green": 0, "yellow": 0, "red": 0, "grey": 0}), "simulated": p.simulated} for p in plots if p.farm_id in farm_by_id],
        "fields": [{"id": f.id, "user_id": f.user_id, "name": f.name, "crop_id": f.crop_id, "stage": f.stage, "state": f.state, "district": f.district, "village_or_block": f.village_or_block, "lat": _finite_or_none(f.lat), "lon": _finite_or_none(f.lon), "polygon_geojson": _safe_geojson(f.polygon_json), "risk_level": next(("high" if s.decision_state == "likely" else "watch" if s.decision_state == "uncertain" else "low" for s in legacy_scans if s.field_id == f.id), "low"), "simulated": f.simulated} for f in legacy_fields],
        "scans": [{"id": s.id, "plot_id": s.plot_id, "farm_id": plot_by_id[s.plot_id].farm_id if s.plot_id in plot_by_id else None, "lat": _finite_or_none(plot_by_id[s.plot_id].centroid_lat) if s.plot_id in plot_by_id else None, "lon": _finite_or_none(plot_by_id[s.plot_id].centroid_lon) if s.plot_id in plot_by_id else None, "crop_id": s.crop_id, "threat_id": s.top_threat_id, "state": s.decision_state, "created_at": s.created_at.isoformat() if s.created_at else None, "simulated": s.simulated} for s in scans if s.plot_id in plot_by_id],
        "robots": [{"id": r.id, "farm_id": r.farm_id, "name": r.name, "serial": r.serial, "lat": _finite_or_none(r.last_lat), "lon": _finite_or_none(r.last_lon), "status": r.status, "last_seen_at": r.last_seen_at.isoformat() if r.last_seen_at else None, "simulated": r.simulated} for r in robots],
        "pending_cases": [{"id": c.id, "scan_id": c.scan_id, "plot_id": c.plot_id, "farm_id": c.farm_id, "status": c.status, "urgency": c.urgency, "created_at": c.created_at.isoformat() if c.created_at else None} for c in cases],
    }


def _regional_map_preview_fallback(user_id: str | None) -> dict[str, Any]:
    """Keep the admin map usable if an individual production DB query fails."""
    samples = [
        ("fallback_gj_01", "Surat Demo Farm · Cotton", "cotton", "Surat", "Bardoli", 21.12, 73.12, "low"),
        ("fallback_gj_02", "Anand Demo Farm · Tomato", "tomato", "Anand", "Anand", 22.56, 72.93, "watch"),
        ("fallback_gj_03", "Deesa Demo Farm · Potato", "potato", "Banaskantha", "Deesa", 24.26, 72.19, "low"),
        ("fallback_mh_01", "Pune Demo Farm · Tomato", "tomato", "Pune", "Junnar", 19.12, 73.98, "watch"),
        ("fallback_mh_02", "Nashik Demo Farm · Grapes", "grape", "Nashik", "Niphad", 20.08, 74.11, "low"),
        ("fallback_mh_03", "Rajkot Demo Farm · Groundnut", "groundnut", "Rajkot", "Gondal", 21.96, 70.80, "low"),
    ]
    return {
        "farms": [],
        "plots": [],
        "fields": [{"id": fid, "user_id": user_id or "regional_preview", "name": name, "crop_id": crop, "stage": "vegetative", "state": "India", "district": district, "village_or_block": village, "lat": lat, "lon": lon, "polygon_geojson": None, "risk_level": risk, "simulated": True} for fid, name, crop, district, village, lat, lon, risk in samples],
        "scans": [],
        "robots": [],
        "pending_cases": [],
        "source": "regional_preview_fallback",
    }


@router.get("/regional-map")
def admin_regional_map(user_id: str | None = None, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return _load_admin_regional_map(user_id, actor, db)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Regional map query failed; returning the labeled map preview fallback.")
        try:
            db.rollback()
        except Exception:
            pass
        return _regional_map_preview_fallback(user_id)


@router.get("/overview")
def admin_overview(actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    cutoff_robot = datetime.now(timezone.utc) - timedelta(minutes=settings.robot_offline_minutes)

    total_users = db.query(User).count()
    active_week = db.query(User).filter(User.last_login_at >= week_ago).count()
    farms = db.query(Farm).all()
    total_area_m2 = sum(f.area_m2 for f in farms)
    robots = db.query(Robot).all()
    robots_online = sum(
        1 for r in robots
        if r.last_seen_at and (r.last_seen_at if r.last_seen_at.tzinfo else r.last_seen_at.replace(tzinfo=timezone.utc)) >= cutoff_robot
    )
    patrols_week = db.query(PatrolSession).filter(PatrolSession.started_at >= week_ago).count()
    scans_total = db.query(Scan).count()
    open_cases = db.query(Escalation).filter(Escalation.status != "resolved").count()

    # Disease prevalence by crop & region
    prev_by_crop: dict[str, int] = {}
    for s in db.query(Scan).filter(Scan.top_threat_id.isnot(None)).all():
        key = f"{s.crop_id or 'unknown'}: {s.top_threat_id}"
        prev_by_crop[key] = prev_by_crop.get(key, 0) + 1

    # Data quality indicators
    plots = db.query(Plot).all()
    plots_with_soil = {st.plot_id for st in db.query(SoilTest).all()}
    plots_without_soil = [p.id for p in plots if p.id not in plots_with_soil]
    plots_without_sowing = [p.id for p in plots if not p.sowing_date]
    offline_robots = [r.serial for r in robots if not (r.last_seen_at and (r.last_seen_at if r.last_seen_at.tzinfo else r.last_seen_at.replace(tzinfo=timezone.utc)) >= cutoff_robot)]

    clf = get_classifier_service()
    gem = get_gemini_service()
    metrics_path = settings.ml_dir / "reports" / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}

    return {
        "kpis": {
            "total_users": total_users,
            "active_this_week": active_week,
            "total_farms": len(farms),
            "total_mapped_acres": round(total_area_m2 / 4046.8564224, 2),
            "robots_online": robots_online,
            "robots_total": len(robots),
            "patrols_this_week": patrols_week,
            "total_scans": scans_total,
            "open_cases": open_cases,
        },
        "disease_prevalence": sorted([{"label": k, "count": v} for k, v in prev_by_crop.items()], key=lambda x: x["count"], reverse=True)[:10],
        "data_quality": {
            "plots_without_soil_test": len(plots_without_soil),
            "plots_without_sowing_date": len(plots_without_sowing),
            "robots_offline": offline_robots,
        },
        "system_health": {
            "classifier_loaded": clf.model_loaded,
            "classifier_status": clf.status_message,
            "gemini_available": gem.available,
            "gemini_status": gem.boot_status,
            "metrics_arch": metrics.get("architecture"),
            "field_top1_accuracy": metrics.get("field_test", {}).get("top1_accuracy"),
        },
    }


@router.get("/users")
def admin_list_users(
    q: str | None = None,
    state: str | None = None,
    district: str | None = None,
    role: str | None = None,
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = db.query(User)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter((User.name.ilike(like)) | (User.phone.ilike(like)) | (User.email.ilike(like)))
    if state:
        query = query.filter(User.state == state)
    if district:
        query = query.filter(User.district == district)
    if role:
        query = query.filter(User.role == role)
    users = query.order_by(User.created_at.desc()).all()
    demo_keys = [f"shared_demo_access:{user.id}" for user in users]
    demo_settings = {setting.key: setting for setting in db.query(AppSetting).filter(AppSetting.key.in_(demo_keys)).all()} if demo_keys else {}
    out = []
    for u in users:
        s = serialize_user(u)
        s["farms_count"] = db.query(Farm).filter(Farm.user_id == u.id).count()
        s["scans_count"] = db.query(Scan).filter(Scan.user_id == u.id).count()
        demo_setting = demo_settings.get(f"shared_demo_access:{u.id}")
        s["demo_access_enabled"] = bool(json.loads(demo_setting.value_json).get("enabled", False)) if demo_setting else False
        out.append(s)
    return {"users": out}


@router.get("/users/{user_id}")
def admin_get_user_full_record(user_id: str, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    _audit(db, actor, "admin_read_user", "user", user.id)
    db.commit()

    farms = db.query(Farm).filter(Farm.user_id == user.id).all()
    plots = db.query(Plot).filter(Plot.user_id == user.id).all()
    robots = db.query(Robot).filter(Robot.owner_user_id == user.id).all()
    patrols = db.query(PatrolSession).filter(PatrolSession.user_id == user.id).order_by(PatrolSession.started_at.desc()).limit(20).all()
    scans = db.query(Scan).filter(Scan.user_id == user.id).order_by(Scan.created_at.desc()).limit(30).all()
    soil_tests = db.query(SoilTest).filter(SoilTest.user_id == user.id).order_by(SoilTest.created_at.desc()).all()
    fert_plans = db.query(FertilizerPlan).filter(FertilizerPlan.user_id == user.id).order_by(FertilizerPlan.created_at.desc()).all()
    suggestions = db.query(CropSuggestion).filter(CropSuggestion.user_id == user.id).order_by(CropSuggestion.computed_at.desc()).all()
    escalations = db.query(Escalation).filter(Escalation.farmer_id == user.id).order_by(Escalation.created_at.desc()).all()
    activity = db.query(AuditLog).filter((AuditLog.actor_id == user.id) | (AuditLog.target_id == user.id)).order_by(AuditLog.created_at.desc()).limit(40).all()

    return {
        "user": serialize_user(user),  # Never exposes password_hash
        "farms": [{"id": f.id, "name": f.name, "state": f.state, "district": f.district, "taluka": f.taluka, "village": f.village, "centroid_lat": f.centroid_lat, "centroid_lon": f.centroid_lon, "land_type": f.land_type, "water_source": f.water_source, "irrigation_method": f.irrigation_method, "soil_type": f.soil_type, "practice": f.practice, "area_conversions": area_conversions(f.area_m2), "boundary_geojson": json.loads(f.boundary_geojson) if f.boundary_geojson else None, "simulated": f.simulated} for f in farms],
        "plots": [{"id": p.id, "farm_id": p.farm_id, "name": p.name, "crop_id": p.crop_id, "stage": p.stage, "area_conversions": area_conversions(p.area_m2)} for p in plots],
        "robots": [{"id": r.id, "name": r.name, "serial": r.serial, "status": r.status, "battery_v": r.battery_v} for r in robots],
        "patrols": [{"id": ps.id, "status": ps.status, "started_at": ps.started_at.isoformat(), "distance_m": ps.distance_m, "source": ps.source} for ps in patrols],
        "scans": [{"id": s.id, "crop_id": s.crop_id, "decision_state": s.decision_state, "top_threat_id": s.top_threat_id, "source": s.source, "created_at": s.created_at.isoformat()} for s in scans],
        "soil_tests": [{"id": st.id, "plot_id": st.plot_id, "sample_date": st.sample_date, "n_kg_ha": st.n_kg_ha, "p_kg_ha": st.p_kg_ha, "k_kg_ha": st.k_kg_ha, "ph": st.ph} for st in soil_tests],
        "fertilizer_plans": [{"id": fp.id, "plot_id": fp.plot_id, "version": fp.version, "results": json.loads(fp.results_json)} for fp in fert_plans],
        "crop_suggestions": [{"id": cs.id, "plot_id": cs.plot_id, "results": json.loads(cs.results_json)} for cs in suggestions],
        "escalations": [{"id": e.id, "status": e.status, "urgency": e.urgency, "reason": e.reason, "expert_reply": e.expert_reply} for e in escalations],
        "audit_activity": [{"id": a.id, "action": a.action, "actor_id": a.actor_id, "target_type": a.target_type, "created_at": a.created_at.isoformat()} for a in activity],
    }


@router.patch("/users/{user_id}")
def admin_update_user(
    user_id: str,
    payload: AdminUserUpdate,
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Name must be at least 2 characters.")
    email = normalize_email(payload.email)
    if email and db.query(User).filter(User.email == email, User.id != user.id).first():
        raise HTTPException(status_code=409, detail="That email is already used by another account.")
    before = {"name": user.name, "email": user.email}
    user.name = name
    user.email = email
    _audit(db, actor, "admin_update_user_profile", "user", user.id, {"before": before, "after": {"name": name, "email": email}})
    db.commit()
    return {"user": serialize_user(user)}


@router.patch("/users/{user_id}/password")
def admin_set_user_password(
    user_id: str,
    payload: AdminUserPasswordUpdate,
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    user.password_hash = hash_password(payload.password)
    user.must_change_password = False
    user.failed_login_attempts = 0
    user.locked_until = None
    db.query(RefreshToken).filter(RefreshToken.user_id == user_id).update(
        {"revoked": True}, synchronize_session=False
    )
    _audit(db, actor, "admin_set_user_password", "user", user_id)
    db.commit()
    return {"user_id": user_id, "password_updated": True}


@router.patch("/users/{user_id}/demo-access")
def admin_set_demo_access(user_id: str, enabled: bool, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    key = f"shared_demo_access:{user_id}"
    setting = db.query(AppSetting).filter(AppSetting.key == key).first()
    if setting:
        setting.value_json = json.dumps({"enabled": enabled})
        setting.updated_by = actor.user_id
    else:
        db.add(AppSetting(key=key, value_json=json.dumps({"enabled": enabled}), updated_by=actor.user_id))
    _audit(db, actor, "admin_set_demo_access", "user", user_id, {"enabled": enabled})
    db.commit()
    if enabled and user.role == "farmer":
        farm = db.query(Farm).filter(Farm.user_id == user_id).order_by(Farm.created_at.asc()).first()
        if farm:
            plots = db.query(Plot).filter(Plot.farm_id == farm.id).order_by(Plot.created_at.asc()).all()
            ensure_farmer_demo_history(db, user_id, farm, plots)
    return {"user_id": user_id, "enabled": enabled}


@router.patch("/users/{user_id}/status")
def admin_toggle_user_active(user_id: str, is_active: bool, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    user.is_active = is_active
    _audit(db, actor, "admin_toggle_user_active", "user", user_id, {"is_active": is_active})
    db.commit()
    return {"id": user.id, "is_active": user.is_active}


@router.post("/users/{user_id}/temp-password")
def admin_issue_temp_password(user_id: str, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    temp_pw = f"GeBot-{secrets.token_urlsafe(6)}"
    user.password_hash = hash_password(temp_pw)
    user.must_change_password = True
    user.failed_login_attempts = 0
    user.locked_until = None
    _audit(db, actor, "admin_issue_temp_password", "user", user_id)
    db.commit()
    return {"user_id": user.id, "temporary_password": temp_pw, "must_change_password": True}


@router.get("/users/{user_id}/export")
def admin_export_user(user_id: str, format: str = "json", actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    data = admin_get_user_full_record(user_id, actor=actor, db=db)
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["section", "id", "details"])
        w.writerow(["user", data["user"]["id"], json.dumps(data["user"])])
        for f in data["farms"]:
            w.writerow(["farm", f["id"], f["name"]])
        for p in data["plots"]:
            w.writerow(["plot", p["id"], f"{p['name']} ({p['crop_id']})"])
        for s in data["scans"]:
            w.writerow(["scan", s["id"], f"{s['crop_id']} -> {s['decision_state']}"])
        return Response(content=buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename={user_id}_export.csv"})
    return data


@router.delete("/users/{user_id}")
def admin_delete_user(user_id: str, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, str]:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == actor.user_id:
        raise HTTPException(status_code=400, detail="Admin cannot delete their own currently signed-in account.")
    db.query(SoilTest).filter(SoilTest.user_id == user_id).delete()
    db.query(FertilizerPlan).filter(FertilizerPlan.user_id == user_id).delete()
    db.query(CropSuggestion).filter(CropSuggestion.user_id == user_id).delete()
    db.query(Scan).filter(Scan.user_id == user_id).delete()
    db.query(Plot).filter(Plot.user_id == user_id).delete()
    db.query(Farm).filter(Farm.user_id == user_id).delete()
    db.delete(user)
    _audit(db, actor, "admin_delete_user", "user", user_id)
    db.commit()
    return {"status": "deleted", "user_id": user_id}


class RobotRegisterPayload(BaseModel):
    name: str = PydField(..., min_length=2, max_length=120)
    serial: str = PydField(..., min_length=2, max_length=80)
    farm_id: str | None = None
    firmware: str = "1.0.0"
    calibration_dry_raw: float | None = None
    calibration_wet_raw: float | None = None


class RobotAssignmentPayload(BaseModel):
    farm_id: str | None = None


@router.get("/robot-farms")
def admin_robot_farms(actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    farms = db.query(Farm).order_by(Farm.created_at.desc()).all()
    users = {u.id: u for u in db.query(User).filter(User.id.in_({f.user_id for f in farms})).all()} if farms else {}
    return {"farms": [{
        "id": farm.id,
        "user_id": farm.user_id,
        "owner_name": users[farm.user_id].name if farm.user_id in users else "Unknown farmer",
        "name": farm.name,
        "district": farm.district,
        "state": farm.state,
    } for farm in farms]}


@router.get("/robots")
def admin_list_robots(actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(Robot).order_by(Robot.created_at.desc()).all()
    return {
        "robots": [
            {
                "id": r.id,
                "name": r.name,
                "serial": r.serial,
                "owner_user_id": r.owner_user_id,
                "farm_id": r.farm_id,
                "farm_name": db.query(Farm.name).filter(Farm.id == r.farm_id).scalar() if r.farm_id else None,
                "owner_name": db.query(User.name).filter(User.id == r.owner_user_id).scalar() if r.owner_user_id else None,
                "firmware": r.firmware,
                "battery_v": r.battery_v,
                "status": r.status,
                "last_seen_at": r.last_seen_at.isoformat() if r.last_seen_at else None,
            }
            for r in rows
        ]
    }


@router.post("/robots", status_code=201)
def admin_register_robot(payload: RobotRegisterPayload, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    serial = payload.serial.strip().upper()
    if db.query(Robot).filter(func.upper(func.trim(Robot.serial)) == serial).first():
        raise HTTPException(status_code=409, detail="Robot with this serial already exists.")
    rid = f"rob_{uuid.uuid4().hex[:10]}"
    raw_tok = f"gebot_rob_{secrets.token_urlsafe(24)}"
    owner_uid = None
    if payload.farm_id:
        farm = db.query(Farm).filter(Farm.id == payload.farm_id).first()
        if not farm:
            raise HTTPException(status_code=404, detail="Assigned farm not found.")
        owner_uid = farm.user_id

    cal = {}
    if payload.calibration_dry_raw is not None and payload.calibration_wet_raw is not None:
        cal = {"dry_raw": payload.calibration_dry_raw, "wet_raw": payload.calibration_wet_raw}

    rob = Robot(
        id=rid,
        name=payload.name.strip(),
        serial=serial,
        owner_user_id=owner_uid,
        farm_id=payload.farm_id,
        token_hash=hash_token(raw_tok),
        pairing_code=None,
        firmware=payload.firmware,
        calibration_json=json.dumps(cal),
    )
    db.add(rob)
    _audit(db, actor, "admin_register_robot", "robot", rid, {"serial": serial, "farm_id": payload.farm_id})
    db.commit()
    return {"id": rid, "serial": rob.serial, "one_time_token": raw_tok, "owner_user_id": rob.owner_user_id, "farm_id": rob.farm_id}


@router.post("/robots/{robot_id}/rotate-token")
def admin_rotate_robot_token(robot_id: str, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rob = db.query(Robot).filter(Robot.id == robot_id).first()
    if not rob:
        raise HTTPException(status_code=404, detail="Robot not found.")
    raw_tok = f"gebot_rob_{secrets.token_urlsafe(24)}"
    rob.token_hash = hash_token(raw_tok)
    _audit(db, actor, "admin_rotate_robot_token", "robot", robot_id)
    db.commit()
    return {"id": rob.id, "one_time_token": raw_tok}


@router.patch("/robots/{robot_id}/assign")
def admin_assign_robot(robot_id: str, payload: RobotAssignmentPayload, actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rob = db.query(Robot).filter(Robot.id == robot_id).first()
    if not rob:
        raise HTTPException(status_code=404, detail="Robot not found.")
    farm = db.query(Farm).filter(Farm.id == payload.farm_id).first() if payload.farm_id else None
    if payload.farm_id and not farm:
        raise HTTPException(status_code=404, detail="Assigned farm not found.")
    rob.farm_id = farm.id if farm else None
    rob.owner_user_id = farm.user_id if farm else None
    rob.pairing_code = None
    _audit(db, actor, "admin_assign_robot", "robot", robot_id, {"farm_id": rob.farm_id, "owner_user_id": rob.owner_user_id})
    db.commit()
    return {"id": rob.id, "farm_id": rob.farm_id, "owner_user_id": rob.owner_user_id}


@router.get("/service-requests")
def admin_list_service_requests(actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(ServiceRequest).order_by(ServiceRequest.created_at.desc()).all()
    return {
        "service_requests": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "farm_id": r.farm_id,
                "request_type": r.request_type,
                "preferred_date": r.preferred_date,
                "status": r.status,
                "assigned_robot_id": r.assigned_robot_id,
                "admin_notes": r.admin_notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.patch("/service-requests/{req_id}")
def admin_update_service_request(
    req_id: str,
    status: str,
    assigned_robot_id: str | None = None,
    admin_notes: str | None = None,
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sr = db.query(ServiceRequest).filter(ServiceRequest.id == req_id).first()
    if not sr:
        raise HTTPException(status_code=404, detail="Service request not found.")
    sr.status = status
    if assigned_robot_id is not None:
        sr.assigned_robot_id = assigned_robot_id
    if admin_notes is not None:
        sr.admin_notes = admin_notes
    _audit(db, actor, "admin_update_service_request", "service_request", req_id, {"status": status})
    db.commit()
    return {"id": sr.id, "status": sr.status}


class ProductUpdatePayload(BaseModel):
    name: str
    source_type: str
    n_pct: float
    p_pct: float
    k_pct: float
    c_n_ratio: float
    max_practical_kg_ha: float
    bag_kg: float
    price_per_bag: float
    status: str = "team_provided_unverified"
    source_url: str | None = None
    notes: str = ""
    active: bool = True


@router.post("/products", status_code=201)
@router.put("/products/{product_id}")
def admin_upsert_product(
    payload: ProductUpdatePayload,
    product_id: str | None = None,
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    pid = product_id or f"prod_{uuid.uuid4().hex[:8]}"
    prod = db.query(OrganicProduct).filter(OrganicProduct.id == pid).first()
    today = datetime.now(timezone.utc).date().isoformat()
    if prod is None:
        prod = OrganicProduct(id=pid, price_updated_at=today, **payload.model_dump())
        db.add(prod)
    else:
        for k, v in payload.model_dump().items():
            setattr(prod, k, v)
        prod.price_updated_at = today
    _audit(db, actor, "admin_upsert_product", "organic_product", pid, {"status": payload.status})
    db.commit()
    return {"id": prod.id, "name": prod.name, "status": prod.status}


class KbInterventionPayload(BaseModel):
    threat_id: str
    crop_id: str
    type: str
    active_ingredient_or_practice: str
    formulation: str = "N/A"
    dose: str
    water_volume: str = "N/A"
    waiting_period_days: str = "0"
    application_notes: str
    safety_notes: str
    evidence_tier: str = "B"
    source_name: str
    source_url: str = PydField(..., min_length=10)
    source_type: str = "university_pop"


@router.get("/knowledge")
def admin_browse_kb(actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    return {
        "verification": kb.verification_summary,
        "interventions": kb.interventions,
        "weather_rules": kb.weather_rules.get("rules", []),
    }


@router.post("/knowledge/interventions", status_code=201)
def admin_add_kb_intervention(
    payload: KbInterventionPayload,
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not payload.source_url.startswith("https://") and not payload.source_url.startswith("http://"):
        raise HTTPException(status_code=400, detail="Every knowledge-base row requires a valid http(s) source_url.")
    today = datetime.now(timezone.utc).date().isoformat()
    row = KnowledgeIntervention(
        **payload.model_dump(),
        retrieved_at=today,
        verified_by=actor.user_id,
        status="UNVERIFIED",  # Must pass verification script before farmer exposure
    )
    db.add(row)
    _audit(db, actor, "admin_add_kb_intervention", "kb_intervention", payload.threat_id, {"source_url": payload.source_url})
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/knowledge/verify")
def admin_run_kb_verify(actor: Actor = Depends(require_roles("admin"))) -> dict[str, Any]:
    from scripts.verify_knowledge import main as verify_main

    code = verify_main()
    kb = get_knowledge_store()
    kb.load()
    return {"exit_code": code, "summary": kb.verification_summary}


@router.get("/translations")
def admin_list_translations(
    language: str | None = None,
    status: str | None = None,
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(TranslationReview)
    if language:
        q = q.filter(TranslationReview.language == language)
    if status:
        q = q.filter(TranslationReview.status == status)
    rows = q.limit(300).all()
    return {
        "translations": [
            {
                "id": r.id,
                "key": r.key,
                "language": r.language,
                "value": r.value,
                "back_translation": r.back_translation,
                "status": r.status,
                "reviewer_id": r.reviewer_id,
            }
            for r in rows
        ]
    }


@router.patch("/translations/{tr_id}")
def admin_review_translation(
    tr_id: int,
    value: str | None = None,
    status: str = "reviewed",
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tr = db.query(TranslationReview).filter(TranslationReview.id == tr_id).first()
    if not tr:
        raise HTTPException(status_code=404, detail="Translation row not found.")
    if value is not None:
        tr.value = value
    tr.status = status
    tr.reviewer_id = actor.user_id
    _audit(db, actor, "admin_review_translation", "translation", str(tr_id), {"status": status})
    db.commit()
    return {"id": tr.id, "status": tr.status, "value": tr.value}


@router.get("/audit-log")
def admin_audit_log(
    actor_id: str | None = None,
    action: str | None = None,
    limit: int = Query(default=100, le=500),
    actor: Actor = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(AuditLog)
    if actor_id:
        q = q.filter(AuditLog.actor_id == actor_id)
    if action:
        q = q.filter(AuditLog.action == action)
    rows = q.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {
        "audit_log": [
            {
                "id": a.id,
                "actor_role": a.actor_role,
                "actor_id": a.actor_id,
                "action": a.action,
                "target_type": a.target_type,
                "target_id": a.target_id,
                "details": json.loads(a.details_json or "{}"),
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.get("/export/users.xlsx")
def admin_export_users_xlsx(actor: Actor = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    users = db.query(User).all()
    rows = [[u.id, u.name, u.phone or "", u.email or "", u.role, u.language, u.state or "", u.district or "", u.onboarding_status, str(u.is_active)] for u in users]
    raw = export_table_xlsx("Users", ["ID", "Name", "Phone", "Email", "Role", "Language", "State", "District", "Onboarding", "Active"], rows)
    return Response(content=raw, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=ge_bot_1_users.xlsx"})


@router.get("/reports/farm/{farm_id}")
def admin_or_owner_download_farm_pdf(
    farm_id: str,
    language: str = "en",
    actor: Actor = Depends(require_roles("farmer", "admin")),
    db: Session = Depends(get_db),
):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="Farm not found.")
    if actor.role != "admin" and farm.user_id != actor.user_id:
        raise HTTPException(status_code=403, detail="Cannot download another farmer's report.")
    try:
        rec = generate_farm_pdf_report(db, farm, actor_id=actor.user_id, language=language)
    except RuntimeError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    _audit(db, actor, "download_farm_report", "farm", farm_id, {"report_id": rec.id, "language": language})
    db.commit()
    return FileResponse(rec.file_path, media_type="application/pdf", filename=Path(rec.file_path).name)
