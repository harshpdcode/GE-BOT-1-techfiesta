"""Resumable 6-step farmer onboarding wizard & LGD location endpoints."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field as PydField
from sqlalchemy import func
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.models import AuditLog, Farm, Plot, PlotCell, Robot, ServiceRequest, SoilTest, User
from apps.api.services.auth_service import serialize_user
from apps.api.services.geo_service import area_conversions, generate_plot_cells, geodesic_metrics, parse_polygon_geojson
from apps.api.utils.auth import Actor, get_current_actor

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])
settings = get_settings()


def _load_lgd() -> dict[str, Any]:
    return json.loads((settings.knowledge_dir / "lgd_locations.json").read_text(encoding="utf-8"))


class Step1Profile(BaseModel):
    name: str = PydField(..., min_length=2, max_length=120)
    language: str = "en"
    village: str | None = None
    alternate_contact: str | None = None


class Step2Location(BaseModel):
    state: str
    district: str
    taluka: str | None = None
    village: str | None = None
    state_lgd: str | None = None
    district_lgd: str | None = None
    taluka_lgd: str | None = None
    village_lgd: str | None = None
    lat: float | None = None
    lon: float | None = None


class Step3FarmBasics(BaseModel):
    farm_name: str = PydField(..., min_length=2, max_length=120)
    declared_area: float = PydField(..., gt=0)
    area_unit: str = "acre"  # acre|hectare|guntha
    land_type: str = "irrigated"
    water_source: str = "borewell"
    irrigation_method: str = "drip"
    soil_type: str = "black_cotton"
    practice: str = "conventional"


class Step4CropsAndShc(BaseModel):
    current_crop_id: str
    sowing_date: str | None = None
    previous_crop_id: str | None = None
    has_soil_health_card: bool = False
    sample_date: str | None = None
    n_kg_ha: float | None = None
    p_kg_ha: float | None = None
    k_kg_ha: float | None = None
    oc_pct: float | None = None
    ph: float | None = None
    ec_dsm: float | None = None


class Step5MapDraw(BaseModel):
    boundary_geojson: dict[str, Any]
    default_plot_name: str | None = "Plot 1"


class Step6RobotChoice(BaseModel):
    mode: str = "skip"  # pair|request_visit|skip
    pairing_code: str | None = None
    preferred_date: str | None = None
    notes: str | None = ""


@router.get("/lgd")
def get_lgd_locations() -> dict[str, Any]:
    return _load_lgd()


@router.get("")
def get_onboarding_state(actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    farm = db.query(Farm).filter(Farm.user_id == actor.user_id).order_by(Farm.created_at.desc()).first()
    plots = db.query(Plot).filter(Plot.user_id == actor.user_id).all()
    return {
        "user": serialize_user(user),
        "farm": {
            "id": farm.id,
            "name": farm.name,
            "state": farm.state,
            "district": farm.district,
            "taluka": farm.taluka,
            "village": farm.village,
            "area_m2": farm.area_m2,
            "area_conversions": area_conversions(farm.area_m2),
            "boundary_geojson": json.loads(farm.boundary_geojson) if farm.boundary_geojson else None,
            "centroid_lat": farm.centroid_lat,
            "centroid_lon": farm.centroid_lon,
            "land_type": farm.land_type,
            "water_source": farm.water_source,
            "irrigation_method": farm.irrigation_method,
            "soil_type": farm.soil_type,
            "practice": farm.practice,
        }
        if farm
        else None,
        "plots_count": len(plots),
    }


def _ensure_user_farm(db: Session, user: User) -> Farm:
    farm = db.query(Farm).filter(Farm.user_id == user.id).order_by(Farm.created_at.desc()).first()
    if not farm:
        farm = Farm(
            id=f"frm_{uuid.uuid4().hex[:10]}",
            user_id=user.id,
            name=f"{user.name}'s Farm",
            state=user.state or "Maharashtra",
            district=user.district or "Pune",
            taluka=user.taluka,
            village=user.village,
            village_lgd=user.village_lgd_code,
            simulated=False,
        )
        db.add(farm)
        db.flush()
    return farm


@router.put("/step/1")
def save_step1(payload: Step1Profile, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    user.name = payload.name.strip()
    user.language = payload.language
    if payload.village:
        user.village = payload.village.strip()
    user.alternate_contact = payload.alternate_contact
    data = json.loads(user.onboarding_data_json or "{}")
    data["step1"] = payload.model_dump()
    user.onboarding_data_json = json.dumps(data)
    if user.onboarding_status == "step_1":
        user.onboarding_status = "step_2"
    db.commit()
    return {"user": serialize_user(user)}


@router.put("/step/2")
def save_step2(payload: Step2Location, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    user.state = payload.state
    user.district = payload.district
    user.taluka = payload.taluka
    user.village = payload.village
    user.village_lgd_code = payload.village_lgd

    farm = _ensure_user_farm(db, user)
    farm.state = payload.state
    farm.district = payload.district
    farm.taluka = payload.taluka
    farm.village = payload.village
    farm.state_lgd = payload.state_lgd
    farm.district_lgd = payload.district_lgd
    farm.taluka_lgd = payload.taluka_lgd
    farm.village_lgd = payload.village_lgd
    if payload.lat is not None and payload.lon is not None:
        farm.centroid_lat = payload.lat
        farm.centroid_lon = payload.lon

    data = json.loads(user.onboarding_data_json or "{}")
    data["step2"] = payload.model_dump()
    user.onboarding_data_json = json.dumps(data)
    if user.onboarding_status in ("step_1", "step_2"):
        user.onboarding_status = "step_3"
    db.commit()
    return {"user": serialize_user(user), "farm_id": farm.id}


@router.put("/step/3")
def save_step3(payload: Step3FarmBasics, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    farm = _ensure_user_farm(db, user)
    farm.name = payload.farm_name.strip()
    farm.land_type = payload.land_type
    farm.water_source = payload.water_source
    farm.irrigation_method = payload.irrigation_method
    farm.soil_type = payload.soil_type
    farm.practice = payload.practice

    # Convert declared area into m2 as initial placeholder until step 5 map draw overrides via geodesic calculation
    unit_mult = {"acre": 4046.8564224, "hectare": 10000.0, "guntha": 101.17141}.get(payload.area_unit, 4046.8564224)
    if not farm.boundary_geojson:
        farm.area_m2 = round(payload.declared_area * unit_mult, 2)

    data = json.loads(user.onboarding_data_json or "{}")
    data["step3"] = payload.model_dump()
    user.onboarding_data_json = json.dumps(data)
    if user.onboarding_status in ("step_1", "step_2", "step_3"):
        user.onboarding_status = "step_4"
    db.commit()
    return {"user": serialize_user(user), "farm_id": farm.id, "declared_conversions": area_conversions(farm.area_m2)}


@router.put("/step/4")
def save_step4(payload: Step4CropsAndShc, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    data = json.loads(user.onboarding_data_json or "{}")
    data["step4"] = payload.model_dump()
    user.onboarding_data_json = json.dumps(data)
    if user.onboarding_status in ("step_1", "step_2", "step_3", "step_4"):
        user.onboarding_status = "step_5"
    db.commit()
    return {"user": serialize_user(user)}


@router.put("/step/5")
def save_step5(payload: Step5MapDraw, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    farm = _ensure_user_farm(db, user)
    poly = parse_polygon_geojson(payload.boundary_geojson)
    gm = geodesic_metrics(poly)
    if gm["area_m2"] < 50.0:
        raise HTTPException(status_code=400, detail="Drawn farm boundary is too small (< 50 sq m).")

    farm.boundary_geojson = gm["geojson"]
    farm.area_m2 = gm["area_m2"]
    farm.perimeter_m = gm["perimeter_m"]
    farm.centroid_lat = gm["centroid_lat"]
    farm.centroid_lon = gm["centroid_lon"]
    farm.bbox_min_lat, farm.bbox_min_lon, farm.bbox_max_lat, farm.bbox_max_lon = gm["bbox"]

    # Create initial plot from boundary if none exists yet, carrying step 4 crop + SHC soil test
    data = json.loads(user.onboarding_data_json or "{}")
    step4 = data.get("step4", {})
    existing_plot = db.query(Plot).filter(Plot.farm_id == farm.id).first()
    if not existing_plot:
        pid = f"plt_{uuid.uuid4().hex[:10]}"
        crop_id = step4.get("current_crop_id")
        plt_obj = Plot(
            id=pid,
            farm_id=farm.id,
            user_id=user.id,
            name=(payload.default_plot_name or "Plot 1").strip(),
            geometry_geojson=gm["geojson"],
            area_m2=gm["area_m2"],
            perimeter_m=gm["perimeter_m"],
            centroid_lat=gm["centroid_lat"],
            centroid_lon=gm["centroid_lon"],
            bbox_min_lat=farm.bbox_min_lat,
            bbox_min_lon=farm.bbox_min_lon,
            bbox_max_lat=farm.bbox_max_lat,
            bbox_max_lon=farm.bbox_max_lon,
            crop_id=crop_id,
            sowing_date=step4.get("sowing_date"),
            previous_crop_id=step4.get("previous_crop_id"),
            irrigation_method=farm.irrigation_method,
            stage="vegetative",
            cell_size_m=settings.default_cell_size_m,
            simulated=False,
        )
        db.add(plt_obj)
        db.flush()
        for cdict in generate_plot_cells(pid, poly, settings.default_cell_size_m):
            db.add(PlotCell(**cdict))

        if step4.get("has_soil_health_card") and any(step4.get(k) is not None for k in ("n_kg_ha", "p_kg_ha", "k_kg_ha", "ph", "oc_pct")):
            db.add(
                SoilTest(
                    id=f"shc_{uuid.uuid4().hex[:10]}",
                    plot_id=pid,
                    user_id=user.id,
                    source="soil_health_card",
                    sample_date=step4.get("sample_date") or "2026-12-01",
                    same_plot_confirmed=True,
                    n_kg_ha=step4.get("n_kg_ha"),
                    p_kg_ha=step4.get("p_kg_ha"),
                    k_kg_ha=step4.get("k_kg_ha"),
                    oc_pct=step4.get("oc_pct"),
                    ph=step4.get("ph"),
                    ec_dsm=step4.get("ec_dsm"),
                    entered_by=user.id,
                )
            )

    if user.onboarding_status in ("step_1", "step_2", "step_3", "step_4", "step_5"):
        user.onboarding_status = "step_6"
    db.commit()
    return {"user": serialize_user(user), "farm_id": farm.id, "area": area_conversions(farm.area_m2)}


@router.put("/step/6")
def save_step6(payload: Step6RobotChoice, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = db.query(User).filter(User.id == actor.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    farm = _ensure_user_farm(db, user)

    msg = "Onboarding completed."
    if payload.mode == "pair":
        code = (payload.pairing_code or "").strip().upper()
        if not code:
            raise HTTPException(status_code=400, detail="Enter the robot serial number or pairing code.")
        robot = db.query(Robot).filter(func.upper(func.trim(Robot.pairing_code)) == code).first()
        if not robot:
            robot = db.query(Robot).filter(func.upper(func.trim(Robot.serial)) == code).first()
        if not robot:
            raise HTTPException(status_code=404, detail="Robot not found. Check the serial number or pairing code shown in the admin robot list.")
        if robot.owner_user_id and robot.owner_user_id != user.id:
            raise HTTPException(status_code=409, detail="This robot is already paired with another farmer. Ask an administrator to reassign it.")
        robot.owner_user_id = user.id
        robot.farm_id = farm.id
        robot.pairing_code = None
        msg = f"Paired robot {robot.name} ({robot.serial}) to {farm.name}."
    elif payload.mode == "request_visit":
        req = ServiceRequest(
            id=f"srv_{uuid.uuid4().hex[:10]}",
            user_id=user.id,
            farm_id=farm.id,
            request_type="robot_visit",
            preferred_date=payload.preferred_date,
            notes=payload.notes or "Requested during farmer onboarding",
            status="requested",
        )
        db.add(req)
        msg = "Robot visit request submitted to administrator."

    user.onboarding_status = "completed"
    db.add(AuditLog(actor_role=actor.role, actor_id=actor.user_id, action="complete_onboarding", target_type="user", target_id=user.id))
    db.commit()
    return {"user": serialize_user(user), "message": msg}
