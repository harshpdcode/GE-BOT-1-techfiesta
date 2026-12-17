"""Soil Health Card / Lab Test ratings and plot soil entry routes."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.models import AuditLog, Plot, PlotCell, SoilTest
from apps.api.services.zone_engine import compute_cell_status
from apps.api.utils.auth import Actor, get_current_actor, require_owned

router = APIRouter(tags=["soil"])
settings = get_settings()


def load_soil_ratings() -> dict[str, Any]:
    return json.loads((settings.knowledge_dir / "soil_ratings.json").read_text(encoding="utf-8"))


def classify_soil_test(payload: dict[str, Any]) -> dict[str, Any]:
    ratings = load_soil_ratings()["parameters"]
    classes: dict[str, str] = {}

    if payload.get("ph") is not None:
        v = float(payload["ph"])
        classes["ph"] = "acidic" if v < 6.5 else ("neutral" if v <= 7.0 else "alkaline")
    if payload.get("ec_dsm") is not None:
        v = float(payload["ec_dsm"])
        classes["ec_dsm"] = "normal" if v < 1.0 else ("critical_germination" if v < 4.0 else "saline_high")
    if payload.get("oc_pct") is not None:
        v = float(payload["oc_pct"])
        classes["oc_pct"] = "low" if v < 0.50 else ("medium" if v <= 0.75 else "high")
    if payload.get("n_kg_ha") is not None:
        v = float(payload["n_kg_ha"])
        classes["n_kg_ha"] = "low" if v < 280.0 else ("medium" if v <= 560.0 else "high")
    if payload.get("p_kg_ha") is not None:
        v = float(payload["p_kg_ha"])
        classes["p_kg_ha"] = "low" if v < 10.0 else ("medium" if v <= 25.0 else "high")
    if payload.get("k_kg_ha") is not None:
        v = float(payload["k_kg_ha"])
        classes["k_kg_ha"] = "low" if v < 110.0 else ("medium" if v <= 280.0 else "high")

    micro_cuts = {"s": 10.0, "zn": 0.6, "fe": 4.5, "cu": 0.2, "mn": 2.0, "b": 0.5}
    for k, cut in micro_cuts.items():
        if payload.get(k) is not None:
            classes[k] = "deficient" if float(payload[k]) < cut else "sufficient"

    # Check bounds sanity
    for k, cfg in ratings.items():
        if payload.get(k) is not None:
            val = float(payload[k])
            if val < cfg["min_valid"] or val > cfg["max_valid"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{cfg['label']} ({val} {cfg['unit']}) is outside realistic range [{cfg['min_valid']}, {cfg['max_valid']}].",
                )
    return classes


class SoilTestCreate(BaseModel):
    source: str = "soil_health_card"  # soil_health_card|lab|manual
    sample_date: str
    same_plot_confirmed: bool = True
    n_kg_ha: float | None = None
    p_kg_ha: float | None = None
    k_kg_ha: float | None = None
    oc_pct: float | None = None
    ph: float | None = None
    ec_dsm: float | None = None
    s: float | None = None
    zn: float | None = None
    fe: float | None = None
    cu: float | None = None
    mn: float | None = None
    b: float | None = None


@router.get("/api/knowledge/soil-ratings")
def get_soil_rating_schema() -> dict[str, Any]:
    return load_soil_ratings()


@router.post("/api/plots/{plot_id}/soil-tests", status_code=201)
def add_soil_test(plot_id: str, payload: SoilTestCreate, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == plot_id).first(), actor, label="Plot")
    data = payload.model_dump()
    classes = classify_soil_test(data)
    sid = f"shc_{uuid.uuid4().hex[:10]}"
    st = SoilTest(
        id=sid,
        plot_id=plt_obj.id,
        user_id=plt_obj.user_id,
        source=payload.source,
        sample_date=payload.sample_date,
        same_plot_confirmed=payload.same_plot_confirmed,
        n_kg_ha=payload.n_kg_ha,
        p_kg_ha=payload.p_kg_ha,
        k_kg_ha=payload.k_kg_ha,
        oc_pct=payload.oc_pct,
        ph=payload.ph,
        ec_dsm=payload.ec_dsm,
        s=payload.s,
        zn=payload.zn,
        fe=payload.fe,
        cu=payload.cu,
        mn=payload.mn,
        b=payload.b,
        classes_json=json.dumps(classes),
        entered_by=actor.user_id,
        verified_by_admin=(actor.role == "admin"),
    )
    db.add(st)
    db.flush()
    for c in db.query(PlotCell).filter(PlotCell.plot_id == plt_obj.id).all():
        compute_cell_status(db, c, plot=plt_obj)
    db.add(AuditLog(actor_role=actor.role, actor_id=actor.user_id, action="create_soil_test", target_type="soil_test", target_id=sid))
    db.commit()
    return _serialize_soil_test(st)


def _serialize_soil_test(st: SoilTest) -> dict[str, Any]:
    warnings = []
    try:
        dt = datetime.fromisoformat(st.sample_date[:10]).replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - dt).days
        if age_days > 730:
            warnings.append(f"Soil test is {age_days // 365} years old (> 2 years). Recommend re-testing via Soil Health Card portal.")
    except Exception:
        pass
    if not st.same_plot_confirmed:
        warnings.append("Sample was not confirmed as taken from this exact plot — treat values cautiously.")

    return {
        "id": st.id,
        "plot_id": st.plot_id,
        "source": "entered_by_user",
        "document_source": st.source,
        "sample_date": st.sample_date,
        "same_plot_confirmed": st.same_plot_confirmed,
        "n_kg_ha": st.n_kg_ha,
        "p_kg_ha": st.p_kg_ha,
        "k_kg_ha": st.k_kg_ha,
        "oc_pct": st.oc_pct,
        "ph": st.ph,
        "ec_dsm": st.ec_dsm,
        "s": st.s,
        "zn": st.zn,
        "fe": st.fe,
        "cu": st.cu,
        "mn": st.mn,
        "b": st.b,
        "classes": json.loads(st.classes_json or "{}"),
        "warnings": warnings,
        "verified_by_admin": st.verified_by_admin,
        "created_at": st.created_at.isoformat() if st.created_at else None,
    }


@router.get("/api/plots/{plot_id}/soil-tests")
def list_soil_tests(plot_id: str, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == plot_id).first(), actor, label="Plot")
    rows = db.query(SoilTest).filter(SoilTest.plot_id == plt_obj.id).order_by(SoilTest.created_at.desc()).all()
    return {"soil_tests": [_serialize_soil_test(r) for r in rows], "ratings_meta": load_soil_ratings()}
