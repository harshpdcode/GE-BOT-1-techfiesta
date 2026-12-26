"""Agronomy routes: Next-Crop Rotation, Fertilizer Calculator, Product Catalogue, and Farmer Dashboard."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field as PydField
from sqlalchemy.orm import Session

from apps.api.database import get_db
from apps.api.models import (
    Alert,
    CropSuggestion,
    Escalation,
    Farm,
    FertilizerPlan,
    OrganicProduct,
    PatrolSession,
    Plot,
    PlotCell,
    CellStatus,
    Robot,
    Scan,
    SensorReading,
    SoilTest,
)
from apps.api.routers.farms import CROP_DURATION_DAYS, compute_stage_from_sowing, suggest_harvest_date
from apps.api.services.fertilizer_engine import compute_fertilizer_plan
from apps.api.services.demo_mode import demo_access_enabled, ensure_farmer_demo_history
from apps.api.services.geo_service import area_conversions
from apps.api.services.knowledge_service import get_knowledge_store
from apps.api.services.rotation_engine import recommend_next_crop
from apps.api.services.weather_service import (
    evaluate_weather_risk,
    extract_forecast_summary,
    fetch_annual_rainfall_normal_mm,
    fetch_weather,
    haversine_km,
)
from apps.api.services.zone_engine import evaluate_soil_moisture_state, load_zone_rules
from apps.api.utils.auth import Actor, get_current_actor, require_owned, scoped_query

router = APIRouter(tags=["agronomy"])


def seed_default_organic_products(db: Session) -> None:
    if db.query(OrganicProduct).count() > 0:
        return
    defaults = [
        {
            "id": "prod_vermicompost",
            "name": "Go Earth Vermicompost Plus",
            "source_type": "animal_waste",
            "n_pct": 1.8,
            "p_pct": 1.5,
            "k_pct": 1.5,
            "c_n_ratio": 18.0,
            "max_practical_kg_ha": 5000.0,
            "bag_kg": 50.0,
            "price_per_bag": 400.0,  # ~Rs 8/kg
            "price_updated_at": "2026-12-17",
            "status": "team_provided_unverified",
            "source_url": "https://agritech.tnau.ac.in/agriculture/agri_nutrientmgt_integrntrientmgt.html",
            "notes": "Capped at 5 t/ha per ICAR vermicompost field trial evidence; pending Certificate of Analysis upload.",
            "active": True,
        },
        {
            "id": "prod_neem_cake",
            "name": "De-oiled Neem Cake",
            "source_type": "crop_waste",
            "n_pct": 5.2,
            "p_pct": 1.0,
            "k_pct": 1.4,
            "c_n_ratio": 15.0,
            "max_practical_kg_ha": 1250.0,
            "bag_kg": 50.0,
            "price_per_bag": 1100.0,  # ~Rs 22/kg
            "price_updated_at": "2026-12-17",
            "status": "team_provided_unverified",
            "source_url": "https://icar.org.in/",
            "notes": "Natural nitrification inhibitor; capped at 1.25 t/ha per ICAR oilcake field trials.",
            "active": True,
        },
        {
            "id": "prod_sesbania",
            "name": "Sesbania Green Biomass Extract",
            "source_type": "crop_waste",
            "n_pct": 2.8,
            "p_pct": 0.6,
            "k_pct": 1.6,
            "c_n_ratio": 18.0,
            "max_practical_kg_ha": 5000.0,
            "bag_kg": 50.0,
            "price_per_bag": 200.0,  # ~Rs 4/kg
            "price_updated_at": "2026-12-17",
            "status": "team_provided_unverified",
            "source_url": "https://agritech.tnau.ac.in/agriculture/agri_majorareas_greenmanuring_nutrientcontent.html",
            "notes": "Dhaincha / Sesbania N-rich biomass input; pending product COA verification.",
            "active": True,
        },
        {
            "id": "prod_biopotash_ash",
            "name": "Hardwood Bio-Potash Ash",
            "source_type": "crop_waste",
            "n_pct": 0.1,
            "p_pct": 1.6,
            "k_pct": 6.8,
            "c_n_ratio": 50.0,
            "max_practical_kg_ha": 1000.0,
            "bag_kg": 50.0,
            "price_per_bag": 250.0,  # ~Rs 5/kg
            "price_updated_at": "2026-12-17",
            "status": "team_provided_unverified",
            "source_url": "https://soilhealth.dac.gov.in/",
            "notes": "High C:N (50:1) alkaline potash amendment; excluded automatically when soil pH > 8 or EC high.",
            "active": True,
        },
    ]
    for item in defaults:
        db.add(OrganicProduct(**item))
    db.commit()


class NextCropRequest(BaseModel):
    target_season: str = "Kharif"
    previous_crop_id: str | None = None
    ph: float | None = None
    ec_dsm: float | None = None
    n_class: str | None = None
    language: str = "en"


class FertilizerPlanRequest(BaseModel):
    area_override: float | None = None
    area_unit: str = "acre"  # acre|hectare|guntha
    crop_id: str | None = None
    source_type: str = "animal_waste"  # animal_waste|crop_waste
    stage: str = "basal"
    organic_share_pct: int = PydField(default=100, ge=25, le=100)
    ph: float | None = None
    ec_dsm: float | None = None
    n_class: str | None = None
    p_class: str | None = None
    k_class: str | None = None
    moisture_state: str | None = None
    language: str = "en"


@router.get("/api/products")
def list_products(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(OrganicProduct).filter(OrganicProduct.active.is_(True)).all()
    return {
        "products": [
            {
                "id": p.id,
                "name": p.name,
                "source_type": p.source_type,
                "n_pct": p.n_pct,
                "p_pct": p.p_pct,
                "k_pct": p.k_pct,
                "c_n_ratio": p.c_n_ratio,
                "max_practical_kg_ha": p.max_practical_kg_ha,
                "bag_kg": p.bag_kg,
                "price_per_bag": p.price_per_bag,
                "price_updated_at": p.price_updated_at,
                "status": p.status,
                "source_url": p.source_url,
                "notes": p.notes,
                "active": p.active,
            }
            for p in rows
        ]
    }


@router.post("/api/plots/{plot_id}/next-crop")
async def compute_next_crop(
    plot_id: str,
    payload: NextCropRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plt_obj = db.query(Plot).filter(Plot.id == plot_id).first()
    if not plt_obj:
        raise HTTPException(status_code=404, detail="Plot not found.")
    farm = db.query(Farm).filter(Farm.id == plt_obj.farm_id).first()
    # The farm is the canonical owner. Older rows can have a stale denormalized
    # plots.user_id after imports or account migrations; use the farm owner to
    # avoid denying a farmer access to a plot already listed in their own farm.
    if actor.role != "admin" and (not farm or farm.user_id != actor.user_id):
        raise HTTPException(status_code=403, detail="You do not have access to this plot.")
    shc = db.query(SoilTest).filter(SoilTest.plot_id == plt_obj.id).order_by(SoilTest.created_at.desc()).first()
    shc_classes = json.loads(shc.classes_json or "{}") if shc else {}

    rain_norm = await fetch_annual_rainfall_normal_mm(db, plt_obj.centroid_lat, plt_obj.centroid_lon)
    recent_scans = db.query(Scan).filter(Scan.plot_id == plt_obj.id, Scan.top_threat_id.isnot(None)).order_by(Scan.created_at.desc()).limit(5).all()
    disease_hist = list({s.top_threat_id for s in recent_scans if s.top_threat_id})

    res = recommend_next_crop(
        state=farm.state if farm else "Maharashtra",
        target_season=payload.target_season,
        current_or_last_crop_id=payload.previous_crop_id or plt_obj.crop_id or plt_obj.previous_crop_id,
        irrigation_method=plt_obj.irrigation_method or (farm.irrigation_method if farm else "drip"),
        land_type=farm.land_type if farm else "irrigated",
        ph=payload.ph if payload.ph is not None else (shc.ph if shc else None),
        ec_dsm=payload.ec_dsm if payload.ec_dsm is not None else (shc.ec_dsm if shc else None),
        n_class=payload.n_class or shc_classes.get("n_kg_ha"),
        annual_rainfall_mm=rain_norm.get("annual_rainfall_mm"),
        plot_disease_history=disease_hist,
        language=payload.language,
    )
    res["rainfall_context"] = rain_norm

    sug = CropSuggestion(
        id=f"sug_{uuid.uuid4().hex[:10]}",
        plot_id=plt_obj.id,
        user_id=plt_obj.user_id,
        inputs_json=json.dumps(payload.model_dump()),
        results_json=json.dumps(res),
    )
    db.add(sug)
    db.commit()
    return {"id": sug.id, **res}


@router.post("/api/plots/{plot_id}/fertilizer-plan")
async def create_fertilizer_plan(
    plot_id: str,
    payload: FertilizerPlanRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == plot_id).first(), actor, label="Plot")
    crop_id = payload.crop_id or plt_obj.crop_id
    if not crop_id:
        raise HTTPException(status_code=400, detail="Assign a crop to this plot or choose one in the calculator.")

    # Determine area
    area_m2 = plt_obj.area_m2
    if payload.area_override is not None and payload.area_override > 0:
        mult = {"acre": 4046.8564224, "hectare": 10000.0, "guntha": 101.17141}.get(payload.area_unit, 4046.8564224)
        area_m2 = payload.area_override * mult

    # Soil test & moisture lookup
    shc = db.query(SoilTest).filter(SoilTest.plot_id == plt_obj.id).order_by(SoilTest.created_at.desc()).first()
    shc_classes = json.loads(shc.classes_json or "{}") if shc else {}
    if payload.n_class:
        shc_classes["n_kg_ha"] = payload.n_class
    if payload.p_class:
        shc_classes["p_kg_ha"] = payload.p_class
    if payload.k_class:
        shc_classes["k_kg_ha"] = payload.k_class

    soil_age_days = None
    if shc and shc.sample_date:
        try:
            dt = datetime.fromisoformat(shc.sample_date[:10]).replace(tzinfo=timezone.utc)
            soil_age_days = (datetime.now(timezone.utc) - dt).days
        except Exception:
            pass

    moisture_state = payload.moisture_state
    if not moisture_state:
        latest_rd = db.query(SensorReading).filter(SensorReading.plot_id == plt_obj.id).order_by(SensorReading.ts.desc()).first()
        if latest_rd:
            moisture_state, _ = evaluate_soil_moisture_state(latest_rd.soil_moisture_raw, latest_rd.soil_moisture_pct, load_zone_rules())
        else:
            moisture_state = "ok"

    weather = await fetch_weather(db, plt_obj.centroid_lat, plt_obj.centroid_lon)
    fc = extract_forecast_summary(weather)

    prods = [
        {
            "id": p.id,
            "name": p.name,
            "source_type": p.source_type,
            "n_pct": p.n_pct,
            "p_pct": p.p_pct,
            "k_pct": p.k_pct,
            "c_n_ratio": p.c_n_ratio,
            "max_practical_kg_ha": p.max_practical_kg_ha,
            "bag_kg": p.bag_kg,
            "price_per_bag": p.price_per_bag,
            "price_updated_at": p.price_updated_at,
            "status": p.status,
            "active": p.active,
        }
        for p in db.query(OrganicProduct).filter(OrganicProduct.active.is_(True)).all()
    ]

    try:
        res = compute_fertilizer_plan(
            crop_id=crop_id,
            area_m2=area_m2,
            source_type=payload.source_type,
            stage=payload.stage,
            organic_share_pct=payload.organic_share_pct,
            products=prods,
            soil_classes=shc_classes,
            ph=payload.ph if payload.ph is not None else (shc.ph if shc else None),
            ec_dsm=payload.ec_dsm if payload.ec_dsm is not None else (shc.ec_dsm if shc else None),
            moisture_state=moisture_state,
            soil_test_age_days=soil_age_days,
            rain_next_48h_mm=fc.get("rain_next_48h_mm", 0.0),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    prev_ver = db.query(FertilizerPlan).filter(FertilizerPlan.plot_id == plt_obj.id).count()
    pid = f"fpl_{uuid.uuid4().hex[:10]}"
    plan_row = FertilizerPlan(
        id=pid,
        plot_id=plt_obj.id,
        user_id=plt_obj.user_id,
        version=prev_ver + 1,
        inputs_json=json.dumps(payload.model_dump()),
        results_json=json.dumps(res),
        warnings_json=json.dumps(res["warnings"]),
        language=payload.language,
    )
    db.add(plan_row)
    db.commit()
    return {"id": pid, "version": plan_row.version, **res}


@router.get("/api/plots/{plot_id}/fertilizer-plans")
def list_fertilizer_plans(plot_id: str, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == plot_id).first(), actor, label="Plot")
    rows = db.query(FertilizerPlan).filter(FertilizerPlan.plot_id == plt_obj.id).order_by(FertilizerPlan.version.desc()).all()
    return {
        "plans": [
            {
                "id": r.id,
                "version": r.version,
                "created_at": r.created_at.isoformat(),
                "language": r.language,
                **json.loads(r.results_json),
            }
            for r in rows
        ]
    }


@router.get("/api/dashboard/farmer")
async def get_farmer_dashboard(
    farm_id: str | None = None,
    plot_id: str | None = None,
    include_simulated: bool = True,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Aggregated real-table dashboard for the logged-in farmer (strictly scoped by user_id)."""
    farms = scoped_query(db, Farm, actor).order_by(Farm.created_at.desc()).all()
    if not farms:
        return {"has_farm": False, "farms": []}

    active_farm = next((f for f in farms if f.id == farm_id), farms[0])
    plots = db.query(Plot).filter(Plot.farm_id == active_farm.id).order_by(Plot.created_at.asc()).all()
    active_plot = next((p for p in plots if p.id == plot_id), plots[0] if plots else None)
    mock_mode = demo_access_enabled(db, actor.user_id)
    if mock_mode:
        ensure_farmer_demo_history(db, actor.user_id, active_farm, plots)

    # Robot & Patrol Summary
    robot_query = db.query(Robot).filter(Robot.farm_id == active_farm.id)
    if mock_mode:
        robot = robot_query.filter(Robot.simulated.is_(True)).order_by(Robot.created_at.desc()).first() or robot_query.filter(Robot.simulated.is_(False)).first()
    else:
        robot = robot_query.filter(Robot.simulated.is_(False)).first()
    patrol_query = db.query(PatrolSession).filter(PatrolSession.farm_id == active_farm.id)
    if not mock_mode:
        patrol_query = patrol_query.filter(PatrolSession.source != "simulator")
    patrols = patrol_query.order_by(PatrolSession.started_at.desc()).limit(10).all()
    last_patrol = patrols[0] if patrols else None

    # Latest soil sensor reading & SHC test
    reading_q = db.query(SensorReading).filter(SensorReading.farm_id == active_farm.id)
    if not mock_mode:
        reading_q = reading_q.filter(SensorReading.source != "simulator")
    if active_plot:
        reading_q = reading_q.filter(SensorReading.plot_id == active_plot.id)
    latest_reading = reading_q.order_by(SensorReading.ts.desc()).first()

    latest_shc = (
        db.query(SoilTest).filter(SoilTest.plot_id == active_plot.id).order_by(SoilTest.created_at.desc()).first()
        if active_plot
        else None
    )

    # Weather & 5-day Wind Forecast
    weather_raw = await fetch_weather(db, active_farm.centroid_lat, active_farm.centroid_lon)
    forecast = extract_forecast_summary(weather_raw)
    if mock_mode and weather_raw.get("current", {}).get("temperature_2m") is None:
        now = datetime.now(timezone.utc)
        forecast = {
            "source": "demo_simulation",
            "fetched_at": now.isoformat(),
            "current": {"temp_c": 26.4, "humidity_pct": 48, "precip_mm": 0.0, "wind_speed_kmh": 8.2, "wind_gusts_kmh": 14.1, "wind_dir_deg": 245},
            "forecast_5d": [{"date": (now + timedelta(days=i)).date().isoformat(), "temp_max_c": round(28.0 + (i % 3) * 0.6, 1), "temp_min_c": round(17.5 + (i % 2) * 0.7, 1), "rain_prob_pct": [10, 15, 5, 20, 10][i]} for i in range(5)],
        }
    crop_for_weather = active_plot.crop_id if active_plot else None
    weather_risk = evaluate_weather_risk(weather_raw, crop_id=crop_for_weather)

    # Needs attention (active alerts & recent non-healthy scans for owner's farm)
    own_scans_query = (
        db.query(Scan)
        .filter(Scan.user_id == active_farm.user_id)
    )
    farm_plot_ids = [plot.id for plot in plots]
    if farm_plot_ids:
        own_scans_query = own_scans_query.filter(Scan.plot_id.in_(farm_plot_ids))
    if active_plot:
        own_scans_query = own_scans_query.filter(Scan.plot_id == active_plot.id)
    if not mock_mode:
        own_scans_query = own_scans_query.filter(Scan.simulated.is_(False))
    own_scans = own_scans_query.order_by(Scan.created_at.desc()).limit(15).all()
    needs_attention = [
        {
            "scan_id": s.id,
            "plot_id": s.plot_id,
            "crop_id": s.crop_id,
            "decision_state": s.decision_state,
            "top_threat_id": s.top_threat_id,
            "severity": json.loads(s.severity_json or "{}"),
            "source": s.source,
            "simulated": s.simulated,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in own_scans
        if s.decision_state not in ("healthy",)
    ]
    recent_scans = [
        {
            "id": scan.id,
            "plot_id": scan.plot_id,
            "crop_id": scan.crop_id,
            "decision_state": scan.decision_state,
            "top_threat_id": scan.top_threat_id,
            "source": scan.source,
            "simulated": bool(scan.simulated),
            "created_at": scan.created_at.isoformat() if scan.created_at else None,
        }
        for scan in own_scans[:8]
    ]

    # Anonymized nearby outbreak counts (~1 km rounded coordinates; NO other farmer names!)
    anonymized_nearby: dict[str, Any] = {}
    recent_other = db.query(Scan).filter(Scan.user_id != active_farm.user_id, Scan.decision_state.in_(["likely", "confirmed"]), Scan.top_threat_id.isnot(None)).all()
    for sc in recent_other:
        if sc.lat is None or sc.lon is None:
            continue
        dist = haversine_km(active_farm.centroid_lat, active_farm.centroid_lon, sc.lat, sc.lon)
        if dist <= 15.0:
            key = f"{sc.crop_id}:{sc.top_threat_id}"
            band = "<5 km" if dist < 5.0 else "5-15 km"
            if key not in anonymized_nearby:
                anonymized_nearby[key] = {"crop_id": sc.crop_id, "threat_id": sc.top_threat_id, "distance_band": band, "count": 0, "approx_lat": round(sc.lat, 2), "approx_lon": round(sc.lon, 2)}
            anonymized_nearby[key]["count"] += 1

    # Crop calendar for active plot
    crop_calendar = None
    if active_plot:
        stage = active_plot.stage if active_plot.stage_overridden else compute_stage_from_sowing(active_plot.sowing_date, active_plot.crop_id)
        dur = CROP_DURATION_DAYS.get(active_plot.crop_id or "", 120)
        days_since = None
        if active_plot.sowing_date:
            try:
                sd = datetime.fromisoformat(active_plot.sowing_date[:10]).replace(tzinfo=timezone.utc)
                days_since = max(0, (datetime.now(timezone.utc) - sd).days)
            except Exception:
                pass
        crop_calendar = {
            "crop_id": active_plot.crop_id,
            "sowing_date": active_plot.sowing_date,
            "days_since_sowing": days_since,
            "expected_duration_days": dur,
            "stage": stage,
            "expected_harvest_date": active_plot.expected_harvest_date or suggest_harvest_date(active_plot.sowing_date, active_plot.crop_id),
            "provenance": "computed",
        }

    # Latest fertilizer plan & crop suggestion
    latest_fert = db.query(FertilizerPlan).filter(FertilizerPlan.plot_id == active_plot.id).order_by(FertilizerPlan.version.desc()).first() if active_plot else None
    latest_sug = db.query(CropSuggestion).filter(CropSuggestion.plot_id == active_plot.id).order_by(CropSuggestion.computed_at.desc()).first() if active_plot else None
    own_escalations = db.query(Escalation).filter(Escalation.farmer_id == active_farm.user_id).order_by(Escalation.created_at.desc()).limit(5).all()

    return {
        "has_farm": True,
        "farms": [{"id": f.id, "name": f.name, "village": f.village, "district": f.district, "area_conversions": area_conversions(f.area_m2), "simulated": f.simulated} for f in farms],
        "active_farm": {
            "id": active_farm.id,
            "name": active_farm.name,
            "state": active_farm.state,
            "district": active_farm.district,
            "taluka": active_farm.taluka,
            "village": active_farm.village,
            "centroid_lat": active_farm.centroid_lat,
            "centroid_lon": active_farm.centroid_lon,
            "boundary_geojson": json.loads(active_farm.boundary_geojson) if active_farm.boundary_geojson else None,
            "area_conversions": area_conversions(active_farm.area_m2),
            "simulated": active_farm.simulated,
        },
        "plots": [
            {
                "id": p.id,
                "name": p.name,
                "crop_id": p.crop_id,
                "stage": p.stage,
                "geometry_geojson": json.loads(p.geometry_geojson),
                "area_conversions": area_conversions(p.area_m2),
            }
            for p in plots
        ],
        "active_plot_id": active_plot.id if active_plot else None,
        "robot": {
            "id": robot.id,
            "name": robot.name,
            "serial": robot.serial,
            "firmware": robot.firmware,
            "status": robot.status,
            "battery_v": robot.battery_v,
            "battery_pct": 82 if mock_mode and robot.simulated else None,
            "mode": robot.mode,
            "last_seen_at": (datetime.now(timezone.utc) - timedelta(minutes=4)).isoformat() if mock_mode and robot.simulated else (robot.last_seen_at.isoformat() if robot.last_seen_at else None),
            "provenance": "simulator" if robot.simulated else "measured_by_robot",
            "simulated": bool(robot.simulated),
        } if robot else None,
        "patrol_summary": {
            "patrols_count": len(patrols),
            "last_patrol_at": last_patrol.started_at.isoformat() if last_patrol else None,
            "last_distance_m": last_patrol.distance_m if last_patrol else 0.0,
            "last_cells_covered": last_patrol.cells_covered if last_patrol else 0,
            "last_source": last_patrol.source if last_patrol else None,
        },
        "patrol_history": [
            {
                "id": session.id,
                "status": session.status,
                "started_at": session.started_at.isoformat() if session.started_at else None,
                "ended_at": session.ended_at.isoformat() if session.ended_at else None,
                "distance_m": session.distance_m,
                "cells_covered": session.cells_covered,
                "source": session.source,
                "simulated": session.source == "simulator",
            }
            for session in patrols[:8]
        ],
        "recent_scans": recent_scans,
        "mock_mode": bool(mock_mode),
        "demo_farm_health": {"healthy": 18, "watch": 4, "unknown": 2} if mock_mode else None,
        "soil_snapshot": {
            "robot_reading": {
                "soil_moisture_raw": latest_reading.soil_moisture_raw,
                "soil_moisture_pct": latest_reading.soil_moisture_pct,
                "air_temp_c": latest_reading.air_temp_c,
                "humidity_pct": latest_reading.humidity_pct,
                "ts": latest_reading.ts.isoformat(),
                "provenance": latest_reading.source,
                "simulated": latest_reading.source == "simulator",
            } if latest_reading else None,
            "soil_health_card": {
                "sample_date": latest_shc.sample_date,
                "n_kg_ha": latest_shc.n_kg_ha,
                "p_kg_ha": latest_shc.p_kg_ha,
                "k_kg_ha": latest_shc.k_kg_ha,
                "oc_pct": latest_shc.oc_pct,
                "ph": latest_shc.ph,
                "ec_dsm": latest_shc.ec_dsm,
                "classes": json.loads(latest_shc.classes_json or "{}"),
                "provenance": "entered_by_user",
            } if latest_shc else ({"sample_date": (datetime.now(timezone.utc) - timedelta(days=12)).date().isoformat(), "n_kg_ha": 238, "p_kg_ha": 21.5, "k_kg_ha": 276, "oc_pct": 0.62, "ph": 6.8, "ec_dsm": 0.31, "classes": {"nitrogen": "medium", "phosphorus": "medium", "potassium": "high"}, "provenance": "demo_simulation", "simulated": True} if mock_mode else None),
        },
        "weather_and_wind": {**forecast, "disease_weather_risk": weather_risk},
        "needs_attention": needs_attention,
        "crop_calendar": crop_calendar,
        "latest_fertilizer_plan": json.loads(latest_fert.results_json) if latest_fert else None,
        "latest_next_crop": json.loads(latest_sug.results_json) if latest_sug else None,
        "expert_cases": [{"id": e.id, "scan_id": e.scan_id, "status": e.status, "urgency": e.urgency, "expert_reply": e.expert_reply, "confirmed_threat_id": e.confirmed_threat_id} for e in own_escalations],
        "nearby_anonymized_outbreaks": list(anonymized_nearby.values()),
    }
