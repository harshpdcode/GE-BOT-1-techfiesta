"""GE-BOT-1 FastAPI application: endpoints, lifecycle initialization, and audit logging."""

from __future__ import annotations

import csv
import json
import logging
import statistics
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from apps.api.config import get_settings
from apps.api.database import Base, SessionLocal, get_db, get_engine
from apps.api.models import Alert, AuditLog, Escalation, Farm, Field as FieldModel, Plot, PlotCell, Robot, Scan, User
from apps.api.routers import admin, agronomy, auth as auth_router, farms, onboarding, robot, soil
from apps.api.schemas import ChatRequest, EscalationCreate, EscalationPatch, FieldCreate, TtsRequest
from apps.api.services.community_service import compute_neighbour_signal, maybe_raise_outbreak_alerts
from apps.api.services.decision_engine import evaluate_stage_and_season, make_decision
from apps.api.services.geo_service import find_cell_for_point
from apps.api.services.gemini_service import get_gemini_service
from apps.api.services.knowledge_service import get_knowledge_store
from apps.api.services.weather_service import evaluate_weather_risk, fetch_weather
from apps.api.services.zone_engine import compute_canopy_exg, compute_cell_status
from apps.api.utils.auth import Actor, enforce_rate_limit, get_current_actor, get_optional_actor, require_owned, require_roles, scoped_query
from apps.api.utils.image_utils import save_validated_upload

logger = logging.getLogger("ge_bot_1.startup")


def seed_default_users(db: Session) -> None:
    """Ensure legacy demo user rows for scripts/seed_demo.py exist (no login password; simulated=True)."""
    defaults = [
        {"id": "farmer_demo", "name": "Demo Smallholder Farmer", "role": "farmer", "language": "gu", "district": "Anand", "simulated": True, "is_active": False},
        {"id": "expert_kvk_pune", "name": "Demo KVK Agronomist (Pune)", "role": "admin", "is_agronomist": True, "language": "mr", "district": "Pune", "simulated": True, "is_active": False},
        {"id": "expert_sau_anand", "name": "Demo SAU Plant Pathologist (Anand)", "role": "admin", "is_agronomist": True, "language": "gu", "district": "Anand", "simulated": True, "is_active": False},
    ]
    for u in defaults:
        if not db.query(User).filter(User.id == u["id"]).first():
            db.add(User(**u))
    db.commit()


def seed_shared_demo_data(db: Session) -> None:
    """Create a small, clearly simulated fleet and map dataset for admin-enabled previews."""
    demo_points = [
        ("Pune Tomato Demo Plot", "tomato", "Maharashtra", "Pune", "Narayangaon", 19.1200, 73.9750),
        ("Pune Onion Demo Plot", "onion", "Maharashtra", "Pune", "Junnar", 19.2050, 73.8750),
        ("Nashik Grape Demo Plot", "grape", "Maharashtra", "Nashik", "Niphad", 20.0750, 74.1050),
        ("Anand Tomato Demo Plot", "tomato", "Gujarat", "Anand", "Anand Block", 22.5640, 72.9280),
        ("Deesa Potato Demo Plot", "potato", "Gujarat", "Banaskantha", "Deesa", 24.2580, 72.1900),
        ("Rajkot Groundnut Demo Plot", "groundnut", "Gujarat", "Rajkot", "Gondal", 21.9610, 70.7990),
    ]
    for idx, (name, crop, state, district, block, lat, lon) in enumerate(demo_points, 1):
        field_id = f"shared_demo_field_{idx:02d}"
        if not db.query(FieldModel).filter(FieldModel.id == field_id).first():
            db.add(FieldModel(id=field_id, user_id="farmer_demo", name=name, crop_id=crop, stage="vegetative", state=state, district=district, village_or_block=block, lat=lat, lon=lon, simulated=True))
    demo_robots = [
        ("GE-BOT-1 Demo Pune", "SIM-GEBOT-PN-01", 12.4, 19.1200, 73.9750, "patrolling"),
        ("GE-BOT-1 Demo Anand", "SIM-GEBOT-GJ-01", 12.1, 22.5640, 72.9280, "online"),
        ("GE-BOT-1 Demo Deesa", "SIM-GEBOT-GJ-02", 11.8, 24.2580, 72.1900, "online"),
    ]
    for name, serial, battery, lat, lon, status in demo_robots:
        if not db.query(Robot).filter(Robot.serial == serial).first():
            db.add(Robot(id=serial.lower().replace("-", "_"), name=name, serial=serial, owner_user_id="farmer_demo", token_hash=None, firmware="demo-1.0", battery_v=battery, mode="auto", last_lat=lat, last_lon=lon, last_seen_at=datetime.now(timezone.utc), status=status, simulated=True))
    db.commit()


def init_app_state() -> None:
    try:
        Base.metadata.create_all(bind=get_engine())
        db = SessionLocal()
        try:
            get_knowledge_store().sync_to_db(db)
            seed_default_users(db)
            seed_shared_demo_data(db)
            agronomy.seed_default_organic_products(db)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception:
        # A transient database outage must not prevent the web process from
        # starting. API requests will report their own database errors, while
        # liveness stays available and the service can recover on retry.
        logger.exception("Database initialization failed; starting in degraded mode.")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Schema/seed work uses synchronous SQLAlchemy. Keep it off the event loop
    # and avoid loading optional ML weights or making outbound Gemini calls at
    # every cold start; those services initialize only when a feature needs them.
    await run_in_threadpool(init_app_state)
    yield


app = FastAPI(
    title="GE-BOT-1 API",
    description="AI-Based Multi-User Crop Disease, Satellite Zoning & Robot Telemetry Platform",
    version="2.0.0",
    lifespan=lifespan,
)

settings = get_settings()
allow_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp


app.include_router(auth_router.router)
app.include_router(onboarding.router)
app.include_router(farms.router)
app.include_router(soil.router)
app.include_router(robot.router)
app.include_router(agronomy.router)
app.include_router(admin.router)

app.mount("/uploads", StaticFiles(directory=str(settings.uploads_dir)), name="uploads")


def _log_audit(db: Session, actor: Actor, action: str, target_type: str, target_id: str, details: dict[str, Any] | None = None) -> None:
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


def _serialize_scan(sc: Scan, include_interventions: bool = True) -> dict[str, Any]:
    kb = get_knowledge_store()
    risk = json.loads(sc.risk_json or "{}")
    preds = json.loads(sc.predictions_json or "[]")
    sev = json.loads(sc.severity_json or "{}")
    qual = json.loads(sc.quality_json or "{}")
    symp = json.loads(sc.symptom_answers_json or "{}")
    sec_op = json.loads(sc.gemini_second_opinion_json) if sc.gemini_second_opinion_json else None
    threat = kb.threats.get(sc.top_threat_id) if sc.top_threat_id else None

    interventions: list[dict[str, Any]] = []
    if include_interventions and sc.top_threat_id and sc.decision_state in ("likely", "possible", "advisory_only", "confirmed"):
        allow_chem = sc.decision_state in ("likely", "confirmed")
        gemini = get_gemini_service()
        for iv in kb.get_verified_interventions(sc.top_threat_id, crop_id=sc.crop_id, allow_chemical=allow_chem)[:4]:
            iv_copy = dict(iv)
            iv_copy["localized_summary"] = gemini.simplify_recommendation(iv_copy, sc.language)
            interventions.append(iv_copy)
    elif include_interventions and sc.decision_state == "healthy_at_risk" and sc.crop_id:
        crop_threats = kb.get_crop_threats(sc.crop_id)
        if crop_threats:
            gemini = get_gemini_service()
            for iv in kb.get_verified_interventions(crop_threats[0]["threat_id"], crop_id=sc.crop_id, allow_chemical=False)[:2]:
                iv_copy = dict(iv)
                iv_copy["localized_summary"] = gemini.simplify_recommendation(iv_copy, sc.language)
                interventions.append(iv_copy)

    img_url = f"/uploads/{Path(sc.image_path).name}" if sc.image_path else None
    return {
        "id": sc.id,
        "field_id": sc.field_id,
        "user_id": sc.user_id,
        "image_url": img_url,
        "exif_stripped": sc.exif_stripped,
        "exif_consent": sc.exif_consent,
        "crop_id": sc.crop_id,
        "crop_local_name": kb.get_crop_local_name(sc.crop_id, sc.language) if sc.crop_id else None,
        "stage": sc.stage,
        "language": sc.language,
        "tier": sc.tier,
        "symptom_answers": symp,
        "quality": qual,
        "predictions": preds,
        "severity": sev,
        "risk": risk,
        "decision_state": sc.decision_state,
        "top_threat": threat,
        "top_threat_local_name": kb.get_threat_local_name(sc.top_threat_id, sc.language) if sc.top_threat_id else None,
        "interventions": interventions,
        "gemini_second_opinion": sec_op,
        "kcc_helpline": kb.helplines.get("kisan_call_centre", {}),
        "simulated": sc.simulated,
        "created_at": sc.created_at.isoformat() if sc.created_at else None,
    }


@app.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    database_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        database_status = "unavailable"
        logger.warning("Health check could not reach the database.", exc_info=True)
    return {
        # This is a liveness endpoint for Render. A temporary database issue
        # should be visible in diagnostics without making Render remove the
        # entire app from service and return a platform-level 502.
        "status": "ok" if database_status == "connected" else "degraded",
        "app": settings.app_name,
        "database": database_status,
        "model": {"status": "loads on first scan"},
        "gemini": {"status": "checks on first AI request"},
        "knowledge": {
            "crops": len(kb.crops),
            "threats": len(kb.threats),
            "verified_interventions": sum(1 for r in kb.interventions if r.get("status") == "verified"),
            "unverified_interventions": sum(1 for r in kb.interventions if r.get("status") != "verified"),
        },
        "weather_attribution": "Weather data by Open-Meteo.com",
    }


@app.get("/api/metrics")
def get_metrics(db: Session = Depends(get_db), actor: Actor = Depends(require_roles("admin"))) -> dict[str, Any]:
    metrics_path = settings.ml_dir / "reports" / "metrics.json"
    if not metrics_path.exists():
        return {"status": "model not trained yet", "cases_confirmed_by_experts": 0}
    data = json.loads(metrics_path.read_text(encoding="utf-8"))
    confirmed_count = db.query(Escalation).filter(Escalation.status == "resolved", Escalation.confirmed_threat_id.isnot(None)).count()
    data["cases_confirmed_by_experts"] = confirmed_count
    return data


@app.get("/api/knowledge/crops")
def list_crops(language: str = "en") -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    items = []
    for c in kb.crops.values():
        items.append({**c, "display_name": c.get(f"local_name_{language}") or c["common_name_en"]})
    return {"crops": items}


@app.get("/api/knowledge/regions")
def list_regions() -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    return {"regions": list(kb.regions.values()), "crop_seasons": kb.crop_seasons}


@app.get("/api/knowledge/threat/{threat_id}")
def get_threat_detail(threat_id: str, crop_id: str | None = None, language: str = "en") -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    threat = kb.threats.get(threat_id)
    if not threat:
        raise HTTPException(status_code=404, detail=f"Threat '{threat_id}' not found.")
    verified_interventions = kb.get_verified_interventions(threat_id, crop_id=crop_id, allow_chemical=True)
    return {
        "threat": {**threat, "display_name": kb.get_threat_local_name(threat_id, language)},
        "interventions": verified_interventions,
        "kcc_helpline": kb.helplines.get("kisan_call_centre", {}),
        "safe_pesticide_use": kb.helplines.get("safe_pesticide_use", {}),
    }


@app.get("/api/evidence")
def get_evidence_summary(db: Session = Depends(get_db), actor: Actor = Depends(require_roles("admin"))) -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    metrics = get_metrics(db)
    datasets_md = (settings.ml_dir / "DATASETS.md").read_text(encoding="utf-8") if (settings.ml_dir / "DATASETS.md").exists() else ""
    return {
        "metrics": metrics,
        "knowledge_verification": kb.verification_summary,
        "weather_rules": kb.weather_rules.get("rules", []),
        "weather_attribution": kb.weather_rules.get("weather_provider", {}),
        "datasets_markdown": datasets_md,
        "assumptions": [
            "Photos are of a single crop leaf in natural daylight with the diseased tissue mostly in focus.",
            "Farmer-selected crop and growth stage, or field GPS coordinates, accurately represent the plot.",
            "Open-Meteo weather grid resolution is ~10 km and represents macro-weather rather than inside-canopy microclimate.",
            "Symptom severity is estimated automatically from visible lesion colour area on the current photo.",
        ],
        "limitations": [
            "Only 8 trained-tier crops are covered by the visual ONNX model in the local CPU build; 7 other regional crops use advisory-tier symptom + weather rules with mandatory expert escalation.",
            "Field accuracy (plant photos in natural backgrounds) is measurably lower than lab accuracy — always review the reported gap in metrics.",
            "Indo-Blightcast was validated primarily in the Indo-Gangetic plains and is labelled indicative in Maharashtra and Gujarat.",
            "Other crop weather rules are qualitative published criteria or generic leaf-wetness proxies (not locally ROC-calibrated).",
            "GE-BOT-1 is a decision-support prototype and does NOT replace a qualified KVK/SAU agricultural officer.",
        ],
        "intended_users": [
            "Smallholder farmers in Maharashtra and Gujarat using mobile devices in Gujarati, Marathi, Hindi, or English.",
            "Agricultural experts / KVK and SAU staff reviewing escalated uncertain or severe cases.",
            "FPO managers and agriculture officers monitoring block-level risk alerts.",
        ],
    }


@app.get("/api/fields")
def list_fields(
    include_simulated: bool = True,
    actor: Actor | None = Depends(get_optional_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not settings.allow_simulator:
        include_simulated = False
    q = db.query(FieldModel)
    if actor and actor.role == "farmer":
        q = q.filter((FieldModel.user_id == actor.user_id) | (FieldModel.simulated.is_(True) if include_simulated else False))
    elif actor is None:
        q = q.filter(FieldModel.simulated.is_(True)) if include_simulated else q.filter(FieldModel.id == "__none__")
    if not include_simulated:
        q = q.filter(FieldModel.simulated.is_(False))
    fields = q.order_by(FieldModel.created_at.desc()).all()
    out = []
    for fld in fields:
        latest_scan = db.query(Scan).filter(Scan.field_id == fld.id).order_by(Scan.created_at.desc()).first()
        active_alerts = db.query(Alert).filter(Alert.field_id == fld.id, Alert.status == "active").all()
        risk_level = "low"
        if any(a.level == "severe" for a in active_alerts):
            risk_level = "severe"
        elif any(a.level == "high" for a in active_alerts):
            risk_level = "high"
        elif any(a.level == "watch" for a in active_alerts):
            risk_level = "watch"
        out.append({
            "id": fld.id,
            "name": fld.name,
            "crop_id": fld.crop_id,
            "stage": fld.stage,
            "sowing_date": fld.sowing_date,
            "state": fld.state,
            "district": fld.district,
            "village_or_block": fld.village_or_block,
            "lat": fld.lat,
            "lon": fld.lon,
            "simulated": fld.simulated,
            "risk_level": risk_level,
            "active_alert_count": len(active_alerts),
            "latest_scan_id": latest_scan.id if latest_scan else None,
            "latest_decision_state": latest_scan.decision_state if latest_scan else None,
            "created_at": fld.created_at.isoformat() if fld.created_at else None,
        })
    return {"fields": out}


@app.post("/api/fields", status_code=201)
def create_field(
    payload: FieldCreate,
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    if payload.crop_id not in kb.crops:
        raise HTTPException(status_code=400, detail=f"Unknown crop_id '{payload.crop_id}'.")
    fid = f"fld_{uuid.uuid4().hex[:10]}"
    fld = FieldModel(
        id=fid,
        user_id=actor.user_id,
        name=payload.name,
        crop_id=payload.crop_id,
        stage=payload.stage,
        sowing_date=payload.sowing_date,
        state=payload.state,
        district=payload.district,
        village_or_block=payload.village_or_block,
        lat=payload.lat,
        lon=payload.lon,
        polygon_json=json.dumps(payload.polygon) if payload.polygon else None,
        simulated=payload.simulated,
    )
    db.add(fld)
    _log_audit(db, actor, "create_field", "field", fid, {"crop_id": payload.crop_id})
    db.commit()
    return {"id": fld.id, "name": fld.name, "crop_id": fld.crop_id, "lat": fld.lat, "lon": fld.lon, "simulated": fld.simulated}


@app.get("/api/fields/{field_id}")
def get_field_detail(
    field_id: str,
    actor: Actor | None = Depends(get_optional_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fld = db.query(FieldModel).filter(FieldModel.id == field_id).first()
    if not fld:
        raise HTTPException(status_code=404, detail="Field not found.")
    if not fld.simulated:
        if not actor:
            raise HTTPException(status_code=401, detail="Authentication required.")
        require_owned(fld, actor, label="Field")
    scans = db.query(Scan).filter(Scan.field_id == field_id).order_by(Scan.created_at.desc()).limit(10).all()
    alerts = db.query(Alert).filter(Alert.field_id == field_id).order_by(Alert.created_at.desc()).all()
    escalations = db.query(Escalation).filter(Escalation.field_id == field_id).order_by(Escalation.created_at.desc()).all()
    return {
        "field": {
            "id": fld.id,
            "name": fld.name,
            "crop_id": fld.crop_id,
            "stage": fld.stage,
            "sowing_date": fld.sowing_date,
            "state": fld.state,
            "district": fld.district,
            "village_or_block": fld.village_or_block,
            "lat": fld.lat,
            "lon": fld.lon,
            "simulated": fld.simulated,
        },
        "scans": [_serialize_scan(s, include_interventions=True) for s in scans],
        "alerts": [
            {
                "id": a.id,
                "threat_id": a.threat_id,
                "level": a.level,
                "title": a.title,
                "reasons": json.loads(a.reasons_json or "[]"),
                "status": a.status,
                "is_outbreak_alert": a.is_outbreak_alert,
                "simulated": a.simulated,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in alerts
        ],
        "escalations": [
            {
                "id": e.id,
                "scan_id": e.scan_id,
                "status": e.status,
                "urgency": e.urgency,
                "reason": e.reason,
                "expert_reply": e.expert_reply,
                "confirmed_threat_id": e.confirmed_threat_id,
                "simulated": e.simulated,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in escalations
        ],
    }


@app.get("/api/risk")
async def get_field_risk(field_id: str, threat_id: str | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    fld = db.query(FieldModel).filter(FieldModel.id == field_id).first()
    if not fld:
        raise HTTPException(status_code=404, detail="Field not found.")
    weather_payload = await fetch_weather(db, fld.lat, fld.lon)
    weather_eval = evaluate_weather_risk(weather_payload, crop_id=fld.crop_id, threat_id=threat_id)
    ss = evaluate_stage_and_season(fld.crop_id, fld.stage, threat_id, state=fld.state)
    neigh = compute_neighbour_signal(db, fld.lat, fld.lon, fld.crop_id, threat_id)
    reasons = [r for r in (weather_eval.get("reason"), ss.get("stage_reason"), ss.get("season_reason"), neigh.get("reason")) if r]
    score = round(0.55 * weather_eval["weather_favourability"] + 0.25 * ss["stage_susceptibility"] + 0.20 * neigh["score"], 3)
    return {
        "field_id": fld.id,
        "crop_id": fld.crop_id,
        "stage": fld.stage,
        "weather": weather_eval,
        "stage_and_season": ss,
        "neighbour": neigh,
        "risk_score": score,
        "reasons": reasons,
        "attribution": "Weather data by Open-Meteo.com",
    }


@app.post("/api/scan", dependencies=[Depends(enforce_rate_limit("scan", settings.rate_limit_scan_per_min))])
async def create_scan(
    image: UploadFile = File(...),
    crop_id: str | None = Form(default=None),
    stage: str = Form(default="vegetative"),
    field_id: str | None = Form(default=None),
    plot_id: str | None = Form(default=None),
    cell_id: str | None = Form(default=None),
    lat: float | None = Form(default=18.5204),
    lon: float | None = Form(default=73.8567),
    state: str | None = Form(default="Maharashtra"),
    language: str = Form(default="en"),
    symptom_answers: str = Form(default="{}"),
    ask_expert: bool = Form(default=False),
    exif_consent: bool = Form(default=False),
    bypass_quality_gate: bool = Form(default=False),
    simulated: bool = Form(default=False),
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    saved_path, exif_stripped = await save_validated_upload(image, keep_exif_consent=exif_consent)
    exg = compute_canopy_exg(saved_path)

    matched_plot: Plot | None = None
    if plot_id:
        matched_plot = db.query(Plot).filter(Plot.id == plot_id).first()
        if not matched_plot:
            raise HTTPException(status_code=404, detail="Plot not found.")
        # Farms are the canonical owners. Older imported or migrated plots can
        # retain a stale denormalized plots.user_id, even though the farm API
        # correctly lists them under their current owner.
        farm = db.query(Farm).filter(Farm.id == matched_plot.farm_id).first()
        if actor.role != "admin" and (not farm or farm.user_id != actor.user_id):
            raise HTTPException(status_code=403, detail="You do not have access to this plot.")
        crop_id = crop_id or matched_plot.crop_id
        stage = stage or matched_plot.stage
        lat = lat or matched_plot.centroid_lat
        lon = lon or matched_plot.centroid_lon

    if field_id:
        fld = db.query(FieldModel).filter(FieldModel.id == field_id).first()
        if fld:
            if not fld.simulated:
                require_owned(fld, actor, label="Field")
            lat, lon, state = fld.lat, fld.lon, fld.state
            crop_id = crop_id or fld.crop_id
            stage = stage or fld.stage

    try:
        symp = json.loads(symptom_answers or "{}")
    except json.JSONDecodeError:
        symp = {}

    weather_payload = await fetch_weather(db, lat or 18.5204, lon or 73.8567)
    # The classifier and Gemini SDK are synchronous and can take several seconds.
    # Keep them off Uvicorn's event loop so health checks and other requests remain responsive.
    res = await run_in_threadpool(
        make_decision,
        db,
        image_path=saved_path,
        crop_id=crop_id if crop_id not in ("", "unknown", None) else None,
        stage=stage,
        lat=lat,
        lon=lon,
        state=state,
        language=language,
        symptom_answers=symp,
        weather_payload=weather_payload,
        ask_expert=ask_expert,
        bypass_quality_gate=bypass_quality_gate,
    )

    top_threat = res.get("top_threat")
    top_threat_id = top_threat["threat_id"] if top_threat else None
    scope_rejected = res.get("quality", {}).get("reason") in ("not_a_leaf", "unsupported_crop", "crop_mismatch", "scope_unverified")
    resolved_crop = None if scope_rejected else (
        crop_id if crop_id not in ("", "unknown", None) else (res["predictions"][0]["crop_id"] if res["predictions"] else None)
    )

    resolved_cell_id = cell_id
    if matched_plot and not resolved_cell_id and lat is not None and lon is not None:
        p_cells = db.query(PlotCell).filter(PlotCell.plot_id == matched_plot.id).all()
        found_c = find_cell_for_point(p_cells, lat, lon)
        if found_c:
            resolved_cell_id = found_c.id
        elif p_cells:
            resolved_cell_id = p_cells[0].id

    sid = f"scn_{uuid.uuid4().hex[:12]}"
    scan_row = Scan(
        id=sid,
        field_id=field_id,
        plot_id=matched_plot.id if matched_plot else None,
        cell_id=resolved_cell_id,
        user_id=actor.user_id,
        image_path=str(saved_path),
        exif_stripped=exif_stripped,
        exif_consent=exif_consent,
        crop_id=resolved_crop,
        stage=stage,
        language=language,
        tier=res["tier"],
        source="phone",
        canopy_exg=exg,
        symptom_answers_json=json.dumps(symp),
        quality_json=json.dumps(res["quality"]),
        predictions_json=json.dumps(res["predictions"]),
        severity_json=json.dumps(res["severity"]),
        risk_json=json.dumps(res["risk"]),
        decision_state=res["decision_state"],
        top_threat_id=top_threat_id,
        gemini_second_opinion_json=json.dumps(res["gemini_second_opinion"]) if res.get("gemini_second_opinion") else None,
        lat=lat,
        lon=lon,
        simulated=simulated,
    )
    db.add(scan_row)
    db.flush()

    escalation_id = None
    if res["should_escalate"]:
        eid = f"esc_{uuid.uuid4().hex[:10]}"
        sev_b = res["severity"].get("bucket", "unknown")
        urgency = "critical" if (top_threat and top_threat.get("is_quarantine_or_notifiable")) else ("high" if sev_b in ("high", "severe") else "medium")
        db.add(
            Escalation(
                id=eid,
                scan_id=sid,
                field_id=field_id,
                farmer_id=actor.user_id,
                status="pending",
                urgency=urgency,
                reason=res.get("escalation_reason") or "Escalated for expert review",
                simulated=simulated,
            )
        )
        escalation_id = eid

    # Raise field alert if disease likely / healthy_at_risk / severe & field_id given
    if field_id and res["decision_state"] in ("likely", "healthy_at_risk") and top_threat_id:
        lvl = "severe" if res["severity"].get("bucket") == "severe" else ("high" if res["decision_state"] == "likely" else "watch")
        db.add(
            Alert(
                id=f"al_{uuid.uuid4().hex[:10]}",
                field_id=field_id,
                scan_id=sid,
                threat_id=top_threat_id,
                crop_id=resolved_crop or "unknown",
                level=lvl,
                title=f"{top_threat['name_en']} ({res['decision_state'].replace('_', ' ')})",
                reasons_json=json.dumps(res["risk"].get("reasons", [])),
                status="active",
                is_outbreak_alert=False,
                simulated=simulated,
            )
        )

    if matched_plot and resolved_cell_id:
        cell_obj = db.query(PlotCell).filter(PlotCell.id == resolved_cell_id).first()
        if cell_obj:
            compute_cell_status(db, cell_obj, plot=matched_plot)

    db.commit()
    if top_threat:
        maybe_raise_outbreak_alerts(db, scan_row, res["risk"].get("neighbour", {}), top_threat["name_en"])

    _log_audit(db, actor, "create_scan", "scan", sid, {"decision_state": res["decision_state"]})
    db.commit()

    out = _serialize_scan(scan_row, include_interventions=False)
    out["interventions"] = res["interventions"]
    out["tier_notice"] = res.get("tier_notice")
    out["should_escalate"] = res["should_escalate"]
    out["escalation_reason"] = res.get("escalation_reason")
    out["escalation_id"] = escalation_id
    return out


@app.get("/api/scan/{scan_id}")
def get_scan(
    scan_id: str,
    actor: Actor | None = Depends(get_optional_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sc = db.query(Scan).filter(Scan.id == scan_id).first()
    if not sc:
        raise HTTPException(status_code=404, detail="Scan not found.")
    if not sc.simulated:
        if not actor:
            raise HTTPException(status_code=401, detail="Authentication required.")
        require_owned(sc, actor, label="Scan")
    data = _serialize_scan(sc, include_interventions=True)
    esc = db.query(Escalation).filter(Escalation.scan_id == scan_id).order_by(Escalation.created_at.desc()).first()
    data["escalation"] = (
        {
            "id": esc.id,
            "status": esc.status,
            "urgency": esc.urgency,
            "reason": esc.reason,
            "confirmed_threat_id": esc.confirmed_threat_id,
            "confirmed_label": esc.confirmed_label,
            "expert_reply": esc.expert_reply,
            "reply_language": esc.reply_language,
            "resolved_at": esc.resolved_at.isoformat() if esc.resolved_at else None,
        }
        if esc
        else None
    )
    return data


@app.get("/api/alerts")
def list_alerts(
    crop: str | None = None,
    threat: str | None = None,
    village_or_block: str | None = None,
    level: str | None = None,
    include_simulated: bool = True,
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(Alert, FieldModel).join(FieldModel, Alert.field_id == FieldModel.id)
    if not include_simulated:
        q = q.filter(Alert.simulated.is_(False))
    if crop:
        q = q.filter(Alert.crop_id == crop)
    if threat:
        q = q.filter(Alert.threat_id == threat)
    if village_or_block:
        q = q.filter(FieldModel.village_or_block == village_or_block)
    if level:
        q = q.filter(Alert.level == level)

    rows = q.order_by(Alert.created_at.desc()).limit(limit).all()
    alerts = [
        {
            "id": al.id,
            "field_id": al.field_id,
            "field_name": fld.name,
            "district": fld.district,
            "village_or_block": fld.village_or_block,
            "lat": fld.lat,
            "lon": fld.lon,
            "crop_id": al.crop_id,
            "threat_id": al.threat_id,
            "level": al.level,
            "title": al.title,
            "reasons": json.loads(al.reasons_json or "[]"),
            "status": al.status,
            "is_outbreak_alert": al.is_outbreak_alert,
            "simulated": al.simulated,
            "created_at": al.created_at.isoformat() if al.created_at else None,
        }
        for al, fld in rows
    ]

    # KPI strip stats
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    scan_q = db.query(Scan).filter(Scan.created_at >= week_ago)
    esc_q = db.query(Escalation)
    if not include_simulated:
        scan_q = scan_q.filter(Scan.simulated.is_(False))
        esc_q = esc_q.filter(Escalation.simulated.is_(False))

    resolved_escs = [e for e in esc_q.all() if e.status == "resolved" and e.resolved_at and e.created_at]
    response_hours = [max(0.0, (e.resolved_at - e.created_at).total_seconds() / 3600.0) for e in resolved_escs]
    median_hrs = round(statistics.median(response_hours), 1) if response_hours else None

    high_risk_fields = len({a["field_id"] for a in alerts if a["level"] in ("high", "severe") and a["status"] == "active"})
    pending_cases = esc_q.filter(Escalation.status != "resolved").count()

    return {
        "alerts": alerts,
        "kpis": {
            "scans_this_week": scan_q.count(),
            "high_risk_fields": high_risk_fields,
            "pending_expert_cases": pending_cases,
            "median_expert_response_hours": median_hrs,
        },
        "simulated_present": any(a["simulated"] for a in alerts),
    }


@app.post("/api/escalations", status_code=201)
def create_escalation(
    payload: EscalationCreate,
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    sc = require_owned(db.query(Scan).filter(Scan.id == payload.scan_id).first(), actor, label="Scan")
    eid = f"esc_{uuid.uuid4().hex[:10]}"
    esc = Escalation(
        id=eid,
        scan_id=sc.id,
        field_id=sc.field_id,
        plot_id=sc.plot_id,
        farmer_id=actor.user_id,
        status="pending",
        urgency=payload.urgency,
        reason=payload.reason,
        farmer_consent_retrain=payload.farmer_consent_retrain,
        simulated=sc.simulated,
    )
    db.add(esc)
    _log_audit(db, actor, "create_escalation", "escalation", eid, {"scan_id": sc.id})
    db.commit()
    return {"id": esc.id, "scan_id": esc.scan_id, "status": esc.status, "urgency": esc.urgency}


@app.get("/api/escalations")
def list_escalations(
    status: str | None = None,
    include_simulated: bool = True,
    actor: Actor | None = Depends(get_optional_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(Escalation)
    if not settings.allow_simulator:
        include_simulated = False
    if actor and actor.role == "farmer":
        q = q.filter(Escalation.farmer_id == actor.user_id)
    elif actor is None:
        q = q.filter(Escalation.simulated.is_(True)) if include_simulated else q.filter(Escalation.id == "__none__")
    if not include_simulated:
        q = q.filter(Escalation.simulated.is_(False))
    if status:
        q = q.filter(Escalation.status == status)
    urgency_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    items = q.order_by(Escalation.created_at.desc()).all()
    items.sort(key=lambda e: (0 if e.status != "resolved" else 1, urgency_rank.get(e.urgency, 9)))
    out = []
    for e in items:
        sc = db.query(Scan).filter(Scan.id == e.scan_id).first()
        out.append({
            "id": e.id,
            "scan_id": e.scan_id,
            "field_id": e.field_id,
            "farmer_id": e.farmer_id,
            "status": e.status,
            "urgency": e.urgency,
            "reason": e.reason,
            "confirmed_threat_id": e.confirmed_threat_id,
            "confirmed_label": e.confirmed_label,
            "expert_id": e.expert_id,
            "expert_reply": e.expert_reply,
            "reply_language": e.reply_language,
            "farmer_consent_retrain": e.farmer_consent_retrain,
            "simulated": e.simulated,
            "created_at": e.created_at.isoformat() if e.created_at else None,
            "resolved_at": e.resolved_at.isoformat() if e.resolved_at else None,
            "scan_preview": _serialize_scan(sc, include_interventions=False) if sc else None,
        })
    return {"escalations": out}


@app.get("/api/escalations/{escalation_id}")
def get_escalation(
    escalation_id: str,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    esc = require_owned(db.query(Escalation).filter(Escalation.id == escalation_id).first(), actor, owner_field="farmer_id", label="Escalation")
    sc = db.query(Scan).filter(Scan.id == esc.scan_id).first()
    return {
        "id": esc.id,
        "scan_id": esc.scan_id,
        "field_id": esc.field_id,
        "status": esc.status,
        "urgency": esc.urgency,
        "reason": esc.reason,
        "confirmed_threat_id": esc.confirmed_threat_id,
        "confirmed_label": esc.confirmed_label,
        "expert_id": esc.expert_id,
        "expert_reply": esc.expert_reply,
        "reply_language": esc.reply_language,
        "farmer_consent_retrain": esc.farmer_consent_retrain,
        "simulated": esc.simulated,
        "created_at": esc.created_at.isoformat() if esc.created_at else None,
        "resolved_at": esc.resolved_at.isoformat() if esc.resolved_at else None,
        "scan": _serialize_scan(sc, include_interventions=True) if sc else None,
    }


@app.patch("/api/escalations/{escalation_id}")
def resolve_escalation(
    escalation_id: str,
    payload: EscalationPatch,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_roles("admin")),
) -> dict[str, Any]:
    esc = db.query(Escalation).filter(Escalation.id == escalation_id).first()
    if not esc:
        raise HTTPException(status_code=404, detail="Escalation not found.")

    if payload.status:
        esc.status = payload.status
    if payload.confirmed_threat_id is not None:
        esc.confirmed_threat_id = payload.confirmed_threat_id
    if payload.confirmed_label is not None:
        esc.confirmed_label = payload.confirmed_label
    if payload.expert_reply is not None:
        esc.expert_reply = payload.expert_reply
    if payload.reply_language is not None:
        esc.reply_language = payload.reply_language
    esc.expert_id = actor.user_id

    if esc.status == "resolved":
        esc.resolved_at = datetime.now(timezone.utc)
        # Update parent scan with expert-confirmed threat if provided
        sc = db.query(Scan).filter(Scan.id == esc.scan_id).first()
        if sc and payload.confirmed_threat_id:
            sc.top_threat_id = payload.confirmed_threat_id
        # Learning loop: save expert-confirmed labels to ml/feedback/ with farmer consent
        if sc and esc.farmer_consent_retrain and not esc.simulated and sc.image_path:
            fb_csv = settings.feedback_dir / "confirmed_labels.csv"
            write_hdr = not fb_csv.exists()
            with open(fb_csv, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if write_hdr:
                    w.writerow(["timestamp", "scan_id", "image_path", "crop_id", "confirmed_threat_id", "confirmed_label", "expert_id"])
                w.writerow([
                    datetime.now(timezone.utc).isoformat(),
                    sc.id,
                    sc.image_path,
                    sc.crop_id or "",
                    esc.confirmed_threat_id or "",
                    esc.confirmed_label or "",
                    actor.user_id,
                ])

    _log_audit(db, actor, "update_escalation", "escalation", esc.id, {"status": esc.status, "confirmed_threat_id": esc.confirmed_threat_id})
    db.commit()
    return {
        "id": esc.id,
        "status": esc.status,
        "confirmed_threat_id": esc.confirmed_threat_id,
        "expert_reply": esc.expert_reply,
        "expert_id": esc.expert_id,
        "resolved_at": esc.resolved_at.isoformat() if esc.resolved_at else None,
    }


@app.post("/api/chat", dependencies=[Depends(enforce_rate_limit("chat", settings.rate_limit_chat_per_min))])
def chat_endpoint(payload: ChatRequest, actor: Actor = Depends(get_current_actor)) -> dict[str, Any]:
    return get_gemini_service().grounded_chat(
        question=payload.question,
        crop_id=payload.crop_id,
        language=payload.language,
    )


@app.post("/api/tts")
def tts_endpoint(payload: TtsRequest):
    wav_path = get_gemini_service().synthesize_tts_fallback(payload.text, payload.language)
    if wav_path and wav_path.exists():
        return FileResponse(str(wav_path), media_type="audio/wav")
    return Response(status_code=204)


_web_dist = Path(__file__).resolve().parents[2] / "apps" / "web" / "dist"
if (_web_dist / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(_web_dist / "assets")), name="web_assets")


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    if full_path.startswith("api/") or full_path.startswith("uploads/"):
        raise HTTPException(status_code=404, detail="Not found")
    candidate = _web_dist / full_path
    if full_path and candidate.exists() and candidate.is_file():
        if full_path.startswith("assets/"):
            return FileResponse(
                str(candidate),
                headers={"Cache-Control": "public, max-age=31536000, immutable"},
            )
        return FileResponse(str(candidate), headers={"Cache-Control": "no-store"})
    index_file = _web_dist / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file), headers={"Cache-Control": "no-store"})
    raise HTTPException(status_code=404, detail="Frontend build not found; run npm run build in apps/web.")
