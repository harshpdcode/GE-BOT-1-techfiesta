"""Farm, Plot, Grid Cell, Nominatim Geocoding, and Patrol Trigger API routes."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field as PydField
from shapely.geometry import shape
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.models import (
    AuditLog,
    CellStatus,
    Farm,
    PatrolSession,
    Plot,
    PlotCell,
    Robot,
    Scan,
    SensorReading,
    ServiceRequest,
    SoilTest,
)
from apps.api.services.geo_service import (
    area_conversions,
    generate_plot_cells,
    geodesic_metrics,
    parse_polygon_geojson,
    split_polygon_by_line,
    split_polygon_grid,
    validate_plot_inside_farm,
)
from apps.api.services.knowledge_service import get_knowledge_store
from apps.api.services.mission_planner import plan_farm_mission
from apps.api.services.zone_engine import compute_cell_status
from apps.api.utils.auth import Actor, get_current_actor, require_owned, scoped_query

router = APIRouter(tags=["farms"])
settings = get_settings()

_GEOCODE_CACHE: dict[str, list[dict[str, Any]]] = {}

CROP_DURATION_DAYS = {
    "tomato": 115,
    "potato": 100,
    "grape": 150,
    "maize": 105,
    "chilli": 150,
    "groundnut": 115,
    "cotton": 165,
    "sugarcane": 330,
    "brinjal": 135,
    "wheat": 120,
    "pomegranate": 180,
    "soybean": 100,
    "onion": 125,
    "castor": 155,
    "cumin": 110,
    "bajra": 85,
    "moong": 65,
    "guar": 95,
    "sesame": 90,
    "sunflower": 95,
    "chickpea": 110,
}


def compute_stage_from_sowing(sowing_date: str | None, crop_id: str | None) -> str:
    if not sowing_date:
        return "vegetative"
    try:
        sd = datetime.fromisoformat(sowing_date[:10]).replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - sd).days
        dur = CROP_DURATION_DAYS.get(crop_id or "", 120)
        frac = days / max(1, dur)
        if frac < 0.15:
            return "seedling"
        if frac < 0.45:
            return "vegetative"
        if frac < 0.70:
            return "flowering"
        if frac < 0.90:
            return "fruiting"
        return "harvest"
    except Exception:
        return "vegetative"


def suggest_harvest_date(sowing_date: str | None, crop_id: str | None) -> str | None:
    if not sowing_date:
        return None
    try:
        sd = datetime.fromisoformat(sowing_date[:10])
        dur = CROP_DURATION_DAYS.get(crop_id or "", 120)
        return (sd + timedelta(days=dur)).date().isoformat()
    except Exception:
        return None


class FarmCreatePayload(BaseModel):
    name: str = PydField(..., min_length=2, max_length=120)
    state: str = "Maharashtra"
    district: str = "Pune"
    taluka: str | None = None
    village: str | None = None
    centroid_lat: float | None = PydField(default=None, ge=-90, le=90)
    centroid_lon: float | None = PydField(default=None, ge=-180, le=180)
    boundary_geojson: dict[str, Any] | None = None
    land_type: str = "irrigated"
    water_source: str = "borewell"
    irrigation_method: str = "drip"
    soil_type: str | None = None
    practice: str = "conventional"


def _resolve_lgd_coords(state: str, district: str, village: str | None) -> tuple[float, float]:
    try:
        lgd_path = get_settings().knowledge_dir / "lgd_locations.json"
        lgd = json.loads(lgd_path.read_text(encoding="utf-8"))
        for st in lgd.get("states", []):
            if st.get("name", "").lower() == (state or "").lower():
                for dist in st.get("districts", []):
                    if dist.get("name", "").lower() == (district or "").lower():
                        for tal in dist.get("talukas", []):
                            for vil in tal.get("villages", []):
                                if village and vil.get("name", "").lower() == village.lower():
                                    return float(vil["lat"]), float(vil["lon"])
                        # Fallback to first village in matching district
                        for tal in dist.get("talukas", []):
                            if tal.get("villages"):
                                v0 = tal["villages"][0]
                                return float(v0["lat"]), float(v0["lon"])
    except Exception:
        pass
    if (state or "").lower() == "gujarat":
        return 22.5645, 72.9289
    return 18.5204, 73.8567


class PlotCreatePayload(BaseModel):
    name: str = PydField(..., min_length=1, max_length=120)
    geometry_geojson: dict[str, Any]
    crop_id: str | None = None
    variety: str | None = None
    sowing_date: str | None = None
    expected_harvest_date: str | None = None
    previous_crop_id: str | None = None
    irrigation_method: str | None = None
    stage: str | None = None
    cell_size_m: float = 10.0
    notes: str | None = None


class PlotUpdatePayload(BaseModel):
    name: str | None = None
    geometry_geojson: dict[str, Any] | None = None
    crop_id: str | None = None
    variety: str | None = None
    sowing_date: str | None = None
    expected_harvest_date: str | None = None
    previous_crop_id: str | None = None
    irrigation_method: str | None = None
    stage: str | None = None
    cell_size_m: float | None = None
    notes: str | None = None


class PlotSplitPayload(BaseModel):
    mode: str = "grid"  # grid|line
    rows: int = 1
    cols: int = 2
    line_coords: list[list[float]] | None = None


class ServiceRequestPayload(BaseModel):
    farm_id: str | None = None
    plot_id: str | None = None
    request_type: str = "robot_visit"
    preferred_date: str | None = None
    notes: str = ""


def _serialize_plot(db: Session, p: Plot) -> dict[str, Any]:
    cells = db.query(PlotCell).filter(PlotCell.plot_id == p.id).all()
    statuses = {cs.cell_id: cs for cs in db.query(CellStatus).filter(CellStatus.plot_id == p.id).all()}
    summary = {"green": 0, "yellow": 0, "red": 0, "grey": 0}
    for c in cells:
        st = statuses[c.id].status if c.id in statuses else "grey"
        summary[st] = summary.get(st, 0) + 1
    return {
        "id": p.id,
        "farm_id": p.farm_id,
        "name": p.name,
        "geometry_geojson": json.loads(p.geometry_geojson),
        "area_m2": p.area_m2,
        "area_conversions": area_conversions(p.area_m2),
        "perimeter_m": p.perimeter_m,
        "centroid_lat": p.centroid_lat,
        "centroid_lon": p.centroid_lon,
        "crop_id": p.crop_id,
        "variety": p.variety,
        "sowing_date": p.sowing_date,
        "expected_harvest_date": p.expected_harvest_date or suggest_harvest_date(p.sowing_date, p.crop_id),
        "previous_crop_id": p.previous_crop_id,
        "irrigation_method": p.irrigation_method,
        "stage": p.stage if p.stage_overridden else compute_stage_from_sowing(p.sowing_date, p.crop_id),
        "cell_size_m": p.cell_size_m,
        "cells_count": len(cells),
        "zone_summary": summary,
        "notes": p.notes,
        "simulated": p.simulated,
    }


@router.get("/api/geocode")
async def geocode_place(q: str = Query(..., min_length=2, max_length=120), actor: Actor = Depends(get_current_actor)) -> dict[str, Any]:
    key = q.strip().lower()
    if key in _GEOCODE_CACHE:
        return {"results": _GEOCODE_CACHE[key], "cached": True, "attribution": "Nominatim / OpenStreetMap"}
    try:
        async with httpx.AsyncClient(timeout=8.0, headers={"User-Agent": "GE-BOT-1-AgriApp/1.0 (hackathon-demo)"}) as client:
            r = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": f"{q}, India", "format": "json", "limit": 5},
            )
            r.raise_for_status()
            rows = [
                {"display_name": item.get("display_name"), "lat": float(item["lat"]), "lon": float(item["lon"])}
                for item in r.json()
            ]
            _GEOCODE_CACHE[key] = rows
            return {"results": rows, "cached": False, "attribution": "Nominatim / OpenStreetMap"}
    except Exception:
        return {"results": [], "cached": False, "attribution": "Nominatim / OpenStreetMap"}


@router.get("/api/farms")
def list_farms(actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    farms = scoped_query(db, Farm, actor).order_by(Farm.created_at.desc()).all()
    out = []
    for f in farms:
        plots = db.query(Plot).filter(Plot.farm_id == f.id).all()
        robot = db.query(Robot).filter(Robot.farm_id == f.id).first()
        out.append({
            "id": f.id,
            "user_id": f.user_id,
            "name": f.name,
            "state": f.state,
            "district": f.district,
            "taluka": f.taluka,
            "village": f.village,
            "boundary_geojson": json.loads(f.boundary_geojson) if f.boundary_geojson else None,
            "area_m2": f.area_m2,
            "area_conversions": area_conversions(f.area_m2),
            "perimeter_m": f.perimeter_m,
            "centroid_lat": f.centroid_lat,
            "centroid_lon": f.centroid_lon,
            "land_type": f.land_type,
            "water_source": f.water_source,
            "irrigation_method": f.irrigation_method,
            "soil_type": f.soil_type,
            "practice": f.practice,
            "plots_count": len(plots),
            "plots": [_serialize_plot(db, p) for p in plots],
            "robot_id": robot.id if robot else None,
            "simulated": f.simulated,
            "created_at": f.created_at.isoformat() if f.created_at else None,
        })
    return {"farms": out}


@router.post("/api/farms", status_code=201)
def create_farm(payload: FarmCreatePayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    fid = f"frm_{uuid.uuid4().hex[:10]}"
    init_lat = payload.centroid_lat
    init_lon = payload.centroid_lon
    if init_lat is None or init_lon is None:
        init_lat, init_lon = _resolve_lgd_coords(payload.state, payload.district, payload.village)

    farm = Farm(
        id=fid,
        user_id=actor.user_id,
        name=payload.name.strip(),
        state=payload.state,
        district=payload.district,
        taluka=payload.taluka,
        village=payload.village,
        centroid_lat=init_lat,
        centroid_lon=init_lon,
        land_type=payload.land_type,
        water_source=payload.water_source,
        irrigation_method=payload.irrigation_method,
        soil_type=payload.soil_type,
        practice=payload.practice,
        simulated=False,
    )
    if payload.boundary_geojson:
        poly = parse_polygon_geojson(payload.boundary_geojson)
        gm = geodesic_metrics(poly)
        farm.boundary_geojson = gm["geojson"]
        farm.area_m2 = gm["area_m2"]
        farm.perimeter_m = gm["perimeter_m"]
        farm.centroid_lat = gm["centroid_lat"]
        farm.centroid_lon = gm["centroid_lon"]
        farm.bbox_min_lat, farm.bbox_min_lon, farm.bbox_max_lat, farm.bbox_max_lon = gm["bbox"]
    db.add(farm)
    db.add(AuditLog(actor_role=actor.role, actor_id=actor.user_id, action="create_farm", target_type="farm", target_id=fid))
    db.commit()
    return {"id": farm.id, "area_m2": farm.area_m2, "area_conversions": area_conversions(farm.area_m2), "centroid_lat": farm.centroid_lat, "centroid_lon": farm.centroid_lon}


@router.put("/api/farms/{farm_id}")
def update_farm(farm_id: str, payload: FarmCreatePayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    farm = require_owned(db.query(Farm).filter(Farm.id == farm_id).first(), actor, label="Farm")
    farm.name = payload.name.strip()
    farm.state = payload.state
    farm.district = payload.district
    farm.taluka = payload.taluka
    farm.village = payload.village
    farm.land_type = payload.land_type
    farm.water_source = payload.water_source
    farm.irrigation_method = payload.irrigation_method
    farm.soil_type = payload.soil_type
    farm.practice = payload.practice
    if payload.boundary_geojson:
        poly = parse_polygon_geojson(payload.boundary_geojson)
        gm = geodesic_metrics(poly)
        farm.boundary_geojson = gm["geojson"]
        farm.area_m2 = gm["area_m2"]
        farm.perimeter_m = gm["perimeter_m"]
        farm.centroid_lat = gm["centroid_lat"]
        farm.centroid_lon = gm["centroid_lon"]
        farm.bbox_min_lat, farm.bbox_min_lon, farm.bbox_max_lat, farm.bbox_max_lon = gm["bbox"]
    elif payload.centroid_lat is not None and payload.centroid_lon is not None:
        farm.centroid_lat = payload.centroid_lat
        farm.centroid_lon = payload.centroid_lon
    db.commit()
    return {"id": farm.id, "area_m2": farm.area_m2, "area_conversions": area_conversions(farm.area_m2)}


@router.get("/api/farms/{farm_id}")
def get_farm_detail(farm_id: str, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    farm = require_owned(db.query(Farm).filter(Farm.id == farm_id).first(), actor, label="Farm")
    if actor.role == "admin" and farm.user_id != actor.user_id:
        db.add(AuditLog(actor_role=actor.role, actor_id=actor.user_id, action="admin_read_farm", target_type="farm", target_id=farm.id))
        db.commit()
    plots = db.query(Plot).filter(Plot.farm_id == farm.id).order_by(Plot.created_at.asc()).all()
    return {
        "farm": {
            "id": farm.id,
            "user_id": farm.user_id,
            "name": farm.name,
            "state": farm.state,
            "district": farm.district,
            "taluka": farm.taluka,
            "village": farm.village,
            "boundary_geojson": json.loads(farm.boundary_geojson) if farm.boundary_geojson else None,
            "area_m2": farm.area_m2,
            "area_conversions": area_conversions(farm.area_m2),
            "perimeter_m": farm.perimeter_m,
            "centroid_lat": farm.centroid_lat,
            "centroid_lon": farm.centroid_lon,
            "land_type": farm.land_type,
            "water_source": farm.water_source,
            "irrigation_method": farm.irrigation_method,
            "soil_type": farm.soil_type,
            "practice": farm.practice,
            "simulated": farm.simulated,
        },
        "plots": [_serialize_plot(db, p) for p in plots],
    }


@router.post("/api/farms/{farm_id}/plots", status_code=201)
def create_plot(farm_id: str, payload: PlotCreatePayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    farm = require_owned(db.query(Farm).filter(Farm.id == farm_id).first(), actor, label="Farm")
    if not farm.boundary_geojson:
        raise HTTPException(status_code=400, detail="Draw and save the farm boundary before creating plots.")
    kb = get_knowledge_store()
    kb.ensure_loaded()
    if payload.crop_id and payload.crop_id not in kb.crops:
        raise HTTPException(status_code=400, detail=f"Crop '{payload.crop_id}' is not in the verified knowledge base.")

    plot_poly = parse_polygon_geojson(payload.geometry_geojson)
    farm_poly = parse_polygon_geojson(farm.boundary_geojson) if farm.boundary_geojson else None
    existing = db.query(Plot).filter(Plot.farm_id == farm.id).all()
    if any(p.name.strip().casefold() == payload.name.strip().casefold() for p in existing):
        raise HTTPException(status_code=409, detail="A plot with this name already exists in this farm.")
    siblings = [(p.name, shape(json.loads(p.geometry_geojson))) for p in existing]
    validate_plot_inside_farm(plot_poly, farm_poly, siblings)

    gm = geodesic_metrics(plot_poly)
    pid = f"plt_{uuid.uuid4().hex[:10]}"
    st = payload.stage or compute_stage_from_sowing(payload.sowing_date, payload.crop_id)
    exp_harv = payload.expected_harvest_date or suggest_harvest_date(payload.sowing_date, payload.crop_id)
    plt_obj = Plot(
        id=pid,
        farm_id=farm.id,
        user_id=farm.user_id,
        name=payload.name.strip(),
        geometry_geojson=gm["geojson"],
        area_m2=gm["area_m2"],
        perimeter_m=gm["perimeter_m"],
        centroid_lat=gm["centroid_lat"],
        centroid_lon=gm["centroid_lon"],
        bbox_min_lat=gm["bbox"][0],
        bbox_min_lon=gm["bbox"][1],
        bbox_max_lat=gm["bbox"][2],
        bbox_max_lon=gm["bbox"][3],
        crop_id=payload.crop_id,
        variety=payload.variety,
        sowing_date=payload.sowing_date,
        expected_harvest_date=exp_harv,
        previous_crop_id=payload.previous_crop_id,
        irrigation_method=payload.irrigation_method or farm.irrigation_method,
        stage=st,
        stage_overridden=bool(payload.stage),
        cell_size_m=max(5.0, min(25.0, payload.cell_size_m)),
        notes=payload.notes,
        simulated=farm.simulated,
    )
    db.add(plt_obj)
    db.flush()

    for cdict in generate_plot_cells(pid, plot_poly, plt_obj.cell_size_m):
        db.add(PlotCell(**cdict))

    db.add(AuditLog(actor_role=actor.role, actor_id=actor.user_id, action="create_plot", target_type="plot", target_id=pid))
    db.commit()
    return _serialize_plot(db, plt_obj)


@router.put("/api/plots/{plot_id}")
def update_plot(plot_id: str, payload: PlotUpdatePayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == plot_id).first(), actor, label="Plot")
    farm = db.query(Farm).filter(Farm.id == plt_obj.farm_id).first()
    kb = get_knowledge_store()
    kb.ensure_loaded()
    if payload.crop_id and payload.crop_id not in kb.crops:
        raise HTTPException(status_code=400, detail=f"Crop '{payload.crop_id}' is not in the knowledge base.")

    if payload.geometry_geojson is not None or payload.cell_size_m is not None:
        new_poly = parse_polygon_geojson(payload.geometry_geojson) if payload.geometry_geojson else parse_polygon_geojson(plt_obj.geometry_geojson)
        farm_poly = parse_polygon_geojson(farm.boundary_geojson) if (farm and farm.boundary_geojson) else None
        siblings = [(p.name, shape(json.loads(p.geometry_geojson))) for p in db.query(Plot).filter(Plot.farm_id == plt_obj.farm_id, Plot.id != plt_obj.id).all()]
        validate_plot_inside_farm(new_poly, farm_poly, siblings)
        gm = geodesic_metrics(new_poly)
        plt_obj.geometry_geojson = gm["geojson"]
        plt_obj.area_m2 = gm["area_m2"]
        plt_obj.perimeter_m = gm["perimeter_m"]
        plt_obj.centroid_lat = gm["centroid_lat"]
        plt_obj.centroid_lon = gm["centroid_lon"]
        plt_obj.bbox_min_lat, plt_obj.bbox_min_lon, plt_obj.bbox_max_lat, plt_obj.bbox_max_lon = gm["bbox"]
        if payload.cell_size_m is not None:
            plt_obj.cell_size_m = max(5.0, min(25.0, payload.cell_size_m))
        # Regenerate plot cells cleanly
        db.query(CellStatus).filter(CellStatus.plot_id == plt_obj.id).delete()
        db.query(PlotCell).filter(PlotCell.plot_id == plt_obj.id).delete()
        db.flush()
        for cdict in generate_plot_cells(plt_obj.id, new_poly, plt_obj.cell_size_m):
            db.add(PlotCell(**cdict))

    if payload.name is not None:
        plt_obj.name = payload.name.strip()
    if payload.crop_id is not None:
        plt_obj.crop_id = payload.crop_id
    if payload.variety is not None:
        plt_obj.variety = payload.variety
    if payload.sowing_date is not None:
        plt_obj.sowing_date = payload.sowing_date
        if not payload.expected_harvest_date:
            plt_obj.expected_harvest_date = suggest_harvest_date(payload.sowing_date, plt_obj.crop_id)
    if payload.expected_harvest_date is not None:
        plt_obj.expected_harvest_date = payload.expected_harvest_date
    if payload.previous_crop_id is not None:
        plt_obj.previous_crop_id = payload.previous_crop_id
    if payload.irrigation_method is not None:
        plt_obj.irrigation_method = payload.irrigation_method
    if payload.stage is not None:
        plt_obj.stage = payload.stage
        plt_obj.stage_overridden = True
    if payload.notes is not None:
        plt_obj.notes = payload.notes
    db.commit()
    return _serialize_plot(db, plt_obj)


@router.delete("/api/plots/{plot_id}")
def delete_plot(plot_id: str, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, str]:
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == plot_id).first(), actor, label="Plot")
    db.query(CellStatus).filter(CellStatus.plot_id == plt_obj.id).delete()
    db.query(PlotCell).filter(PlotCell.plot_id == plt_obj.id).delete()
    db.delete(plt_obj)
    db.add(AuditLog(actor_role=actor.role, actor_id=actor.user_id, action="delete_plot", target_type="plot", target_id=plot_id))
    db.commit()
    return {"status": "deleted"}


@router.post("/api/plots/{plot_id}/split")
def split_plot(plot_id: str, payload: PlotSplitPayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == plot_id).first(), actor, label="Plot")
    poly = parse_polygon_geojson(plt_obj.geometry_geojson)
    if payload.mode == "line" and payload.line_coords:
        parts = split_polygon_by_line(poly, payload.line_coords)
    else:
        parts = split_polygon_grid(poly, payload.rows, payload.cols)

    # Remove old plot cells and split into new child plots (replacing original)
    farm_id = plt_obj.farm_id
    owner_id = plt_obj.user_id
    base_name = plt_obj.name
    cell_sz = plt_obj.cell_size_m
    crop_id = plt_obj.crop_id
    sowing = plt_obj.sowing_date
    prev_crop = plt_obj.previous_crop_id
    irrig = plt_obj.irrigation_method
    sim = plt_obj.simulated

    db.query(CellStatus).filter(CellStatus.plot_id == plt_obj.id).delete()
    db.query(PlotCell).filter(PlotCell.plot_id == plt_obj.id).delete()
    db.delete(plt_obj)
    db.flush()

    created = []
    for idx, part_poly in enumerate(parts, 1):
        gm = geodesic_metrics(part_poly)
        pid = f"plt_{uuid.uuid4().hex[:10]}"
        child = Plot(
            id=pid,
            farm_id=farm_id,
            user_id=owner_id,
            name=f"{base_name} #{idx}",
            geometry_geojson=gm["geojson"],
            area_m2=gm["area_m2"],
            perimeter_m=gm["perimeter_m"],
            centroid_lat=gm["centroid_lat"],
            centroid_lon=gm["centroid_lon"],
            bbox_min_lat=gm["bbox"][0],
            bbox_min_lon=gm["bbox"][1],
            bbox_max_lat=gm["bbox"][2],
            bbox_max_lon=gm["bbox"][3],
            crop_id=crop_id,
            sowing_date=sowing,
            previous_crop_id=prev_crop,
            irrigation_method=irrig,
            cell_size_m=cell_sz,
            simulated=sim,
        )
        db.add(child)
        db.flush()
        for cdict in generate_plot_cells(pid, part_poly, cell_sz):
            db.add(PlotCell(**cdict))
        created.append(child)
    db.commit()
    return {"plots": [_serialize_plot(db, c) for c in created]}


@router.get("/api/plots/{plot_id}/cells")
def get_plot_cells(
    plot_id: str,
    as_of: str | None = None,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == plot_id).first(), actor, label="Plot")
    cells = db.query(PlotCell).filter(PlotCell.plot_id == plt_obj.id).order_by(PlotCell.row, PlotCell.col).all()

    as_of_dt = None
    if as_of:
        try:
            as_of_dt = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
            if as_of_dt.tzinfo is None:
                as_of_dt = as_of_dt.replace(tzinfo=timezone.utc)
        except Exception:
            as_of_dt = None

    out = []
    for c in cells:
        if as_of_dt is not None:
            cs = compute_cell_status(db, c, plot=plt_obj, as_of=as_of_dt)
        else:
            cs = db.query(CellStatus).filter(CellStatus.cell_id == c.id).first()
            if not cs:
                cs = compute_cell_status(db, c, plot=plt_obj)
                db.commit()
        out.append({
            "cell_id": c.id,
            "row": c.row,
            "col": c.col,
            "geometry_geojson": json.loads(c.geometry_geojson),
            "centroid_lat": c.centroid_lat,
            "centroid_lon": c.centroid_lon,
            "area_m2": c.area_m2,
            "status": cs.status,
            "leaf_state": cs.leaf_state,
            "soil_state": cs.soil_state,
            "plant_state": cs.plant_state,
            "soil_moisture_raw": cs.soil_moisture_raw,
            "soil_moisture_pct": cs.soil_moisture_pct,
            "air_temp_c": cs.air_temp_c,
            "humidity_pct": cs.humidity_pct,
            "canopy_exg": cs.canopy_exg,
            "reasons": json.loads(cs.reasons_json or "[]"),
            "source": cs.source,
            "last_observed_at": cs.last_observed_at.isoformat() if cs.last_observed_at else None,
            "confidence": cs.confidence,
        })
    return {"plot_id": plt_obj.id, "cells": out}


@router.get("/api/cells/{cell_id}")
def get_cell_drawer(cell_id: str, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    cell = db.query(PlotCell).filter(PlotCell.id == cell_id).first()
    if not cell:
        raise HTTPException(status_code=404, detail="Cell not found.")
    plt_obj = require_owned(db.query(Plot).filter(Plot.id == cell.plot_id).first(), actor, label="Plot")
    cs = db.query(CellStatus).filter(CellStatus.cell_id == cell.id).first() or compute_cell_status(db, cell, plot=plt_obj)
    db.commit()

    scans = db.query(Scan).filter(Scan.cell_id == cell.id).order_by(Scan.created_at.desc()).limit(10).all()
    readings = db.query(SensorReading).filter(SensorReading.cell_id == cell.id).order_by(SensorReading.ts.desc()).limit(15).all()
    kb = get_knowledge_store()
    kb.ensure_loaded()
    latest_threat = scans[0].top_threat_id if scans else None
    actions = kb.get_verified_interventions(latest_threat, crop_id=plt_obj.crop_id, allow_chemical=True)[:3] if latest_threat else []

    return {
        "cell": {
            "id": cell.id,
            "plot_id": plt_obj.id,
            "plot_name": plt_obj.name,
            "crop_id": plt_obj.crop_id,
            "status": cs.status,
            "leaf_state": cs.leaf_state,
            "soil_state": cs.soil_state,
            "plant_state": cs.plant_state,
            "reasons": json.loads(cs.reasons_json or "[]"),
            "source": cs.source,
            "last_observed_at": cs.last_observed_at.isoformat() if cs.last_observed_at else None,
        },
        "readings": [
            {
                "id": r.id,
                "ts": r.ts.isoformat(),
                "soil_moisture_raw": r.soil_moisture_raw,
                "soil_moisture_pct": r.soil_moisture_pct,
                "air_temp_c": r.air_temp_c,
                "humidity_pct": r.humidity_pct,
                "source": r.source,
            }
            for r in readings
        ],
        "scans": [
            {
                "id": s.id,
                "decision_state": s.decision_state,
                "top_threat_id": s.top_threat_id,
                "severity": json.loads(s.severity_json or "{}"),
                "source": s.source,
                "image_url": f"/uploads/{s.image_path.split('/')[-1].split('\\\\')[-1]}" if s.image_path else None,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in scans
        ],
        "actions": actions,
    }


@router.post("/api/farms/{farm_id}/patrols/start", status_code=201)
def start_planned_patrol(farm_id: str, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    farm = require_owned(db.query(Farm).filter(Farm.id == farm_id).first(), actor, label="Farm")
    robot = db.query(Robot).filter(Robot.farm_id == farm.id).first()
    if not robot:
        raise HTTPException(status_code=400, detail="No robot linked to this farm. Request a robot visit or pair a GE-BOT-1 first.")
    plots = db.query(Plot).filter(Plot.farm_id == farm.id).all()
    if not plots:
        raise HTTPException(status_code=400, detail="Draw at least one plot before starting a patrol mission.")
    cells_by_plot = {p.id: db.query(PlotCell).filter(PlotCell.plot_id == p.id).all() for p in plots}
    waypoints = plan_farm_mission(plots, cells_by_plot, farm.centroid_lat, farm.centroid_lon)

    sid = f"pat_{uuid.uuid4().hex[:10]}"
    sess = PatrolSession(
        id=sid,
        robot_id=robot.id,
        farm_id=farm.id,
        user_id=farm.user_id,
        status="planned",
        planned_points_json=json.dumps(waypoints),
        source="robot",
    )
    db.add(sess)
    db.commit()
    return {"session_id": sid, "robot_id": robot.id, "status": "planned", "waypoints": waypoints}


@router.post("/api/service-requests", status_code=201)
def create_service_request(payload: ServiceRequestPayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    if payload.farm_id:
        require_owned(db.query(Farm).filter(Farm.id == payload.farm_id).first(), actor, label="Farm")
    rid = f"srv_{uuid.uuid4().hex[:10]}"
    req = ServiceRequest(
        id=rid,
        user_id=actor.user_id,
        farm_id=payload.farm_id,
        plot_id=payload.plot_id,
        request_type=payload.request_type,
        preferred_date=payload.preferred_date,
        notes=payload.notes,
        status="requested",
    )
    db.add(req)
    db.commit()
    return {"id": rid, "status": req.status, "request_type": req.request_type}


@router.get("/api/service-requests")
def list_my_service_requests(actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = scoped_query(db, ServiceRequest, actor).order_by(ServiceRequest.created_at.desc()).all()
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
                "notes": r.notes,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }
