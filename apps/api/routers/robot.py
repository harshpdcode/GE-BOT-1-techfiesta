"""Device-authenticated Robot API (/api/robot/*) & farmer robot-status view."""

from __future__ import annotations

import json
import ipaddress
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field as PydField
from shapely.geometry import Point, shape
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.models import (
    Alert,
    AppSetting,
    AuditLog,
    Escalation,
    Farm,
    PatrolSession,
    Plot,
    PlotCell,
    Robot,
    RobotCommand,
    RobotTelemetry,
    Scan,
    SensorReading,
)
from apps.api.services.decision_engine import make_decision
from apps.api.services.demo_mode import demo_access_enabled
from apps.api.services.geo_service import find_cell_for_point
from apps.api.services.mission_planner import plan_farm_mission
from apps.api.services.weather_service import fetch_weather, haversine_km
from apps.api.services.zone_engine import compute_canopy_exg, compute_cell_status
from apps.api.utils.auth import Actor, enforce_rate_limit, get_current_actor, get_robot_actor
from apps.api.utils.image_utils import save_validated_upload

router = APIRouter(tags=["robot"])
settings = get_settings()


def _parse_ts(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _check_farm_geofence(farm: Farm | None, lat: float, lon: float) -> None:
    if not farm:
        return
    if farm.boundary_geojson:
        poly = shape(json.loads(farm.boundary_geojson))
        # Allow 15m margin for ~2.5m GPS error
        if not poly.buffer(0.00016).contains(Point(lon, lat)):
            raise HTTPException(status_code=422, detail=f"Coordinates ({lat}, {lon}) lie outside assigned farm geofence.")
    elif haversine_km(farm.centroid_lat, farm.centroid_lon, lat, lon) > 5.0:
        raise HTTPException(status_code=422, detail="Coordinates are >5 km away from farm center.")


def _calibrate_moisture(raw: float | None, robot: Robot) -> float | None:
    if raw is None:
        return None
    cal = json.loads(robot.calibration_json or "{}")
    dry_raw = cal.get("dry_raw")
    wet_raw = cal.get("wet_raw")
    if dry_raw is not None and wet_raw is not None and float(dry_raw) != float(wet_raw):
        pct = (float(dry_raw) - float(raw)) / (float(dry_raw) - float(wet_raw)) * 100.0
        return round(max(0.0, min(100.0, pct)), 1)
    return None


class HeartbeatPayload(BaseModel):
    battery_v: float = PydField(..., ge=5.0, le=30.0)
    mode: str = "idle"
    lat: float | None = PydField(default=None, ge=-90.0, le=90.0)
    lon: float | None = PydField(default=None, ge=-180.0, le=180.0)
    firmware: str | None = None
    source: str = "robot"


class SessionStartPayload(BaseModel):
    status: str = "running"
    source: str = "robot"
    idempotency_key: str | None = None


class SessionPatchPayload(BaseModel):
    status: str  # running|paused|completed|aborted
    distance_m: float | None = PydField(default=None, ge=0.0, le=200000.0)
    cells_covered: int | None = PydField(default=None, ge=0)


class TelemetryPoint(BaseModel):
    ts: str | None = None
    lat: float = PydField(..., ge=-90.0, le=90.0)
    lon: float = PydField(..., ge=-180.0, le=180.0)
    heading: float | None = PydField(default=None, ge=0.0, le=360.0)
    speed: float | None = PydField(default=None, ge=0.0, le=15.0)
    battery_v: float | None = PydField(default=None, ge=5.0, le=30.0)
    mode: str = "auto"
    gps_quality: float | None = PydField(default=None, ge=0.0, le=50.0)
    idempotency_key: str | None = None


class TelemetryBatchPayload(BaseModel):
    session_id: str | None = None
    source: str = "robot"
    points: list[TelemetryPoint]


class SensorReadingItem(BaseModel):
    ts: str | None = None
    lat: float = PydField(..., ge=-90.0, le=90.0)
    lon: float = PydField(..., ge=-180.0, le=180.0)
    soil_moisture_raw: float | None = PydField(default=None, ge=0.0, le=4095.0)
    air_temp_c: float | None = PydField(default=None, ge=-10.0, le=65.0)
    humidity_pct: float | None = PydField(default=None, ge=0.0, le=100.0)
    idempotency_key: str | None = None


class ReadingsBatchPayload(BaseModel):
    session_id: str | None = None
    source: str = "robot"
    readings: list[SensorReadingItem]


class FarmerRobotPairPayload(BaseModel):
    code: str = PydField(..., min_length=2, max_length=80)


class RobotConnectionPayload(BaseModel):
    ip_address: str = PydField(..., min_length=2, max_length=45)


class FarmerRobotCommandPayload(BaseModel):
    command_type: Literal["start_patrol", "pause_patrol", "resume_patrol", "return_to_base", "stop_patrol", "fetch_status"]


class RobotCommandAckPayload(BaseModel):
    status: Literal["completed", "failed"]
    result: str | None = PydField(default=None, max_length=500)


def _resolve_source(requested: str) -> str:
    if requested == "simulator":
        if not settings.allow_simulator:
            raise HTTPException(status_code=403, detail="Simulator ingestion disabled in production (ALLOW_SIMULATOR=false).")
        return "simulator"
    return "measured_by_robot"


@router.post("/api/robot/heartbeat", dependencies=[Depends(enforce_rate_limit("robot", settings.rate_limit_robot_per_min))])
def robot_heartbeat(payload: HeartbeatPayload, robot: Robot = Depends(get_robot_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    if payload.lat is not None and payload.lon is not None and robot.farm_id:
        farm = db.query(Farm).filter(Farm.id == robot.farm_id).first()
        _check_farm_geofence(farm, payload.lat, payload.lon)
        robot.last_lat = payload.lat
        robot.last_lon = payload.lon
    robot.battery_v = payload.battery_v
    robot.mode = payload.mode
    if payload.firmware:
        robot.firmware = payload.firmware
    robot.last_seen_at = datetime.now(timezone.utc)
    robot.status = "patrolling" if payload.mode in ("auto", "patrolling") else "online"
    db.commit()
    return {"robot_id": robot.id, "status": robot.status, "last_seen_at": robot.last_seen_at.isoformat()}


@router.get("/api/robot/commands/next")
def get_next_robot_command(robot: Robot = Depends(get_robot_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Device-agent poll endpoint. Unacknowledged commands are redelivered after 30 seconds."""
    now = datetime.now(timezone.utc)
    retry_before = now - timedelta(seconds=30)
    command = (
        db.query(RobotCommand)
        .filter(
            RobotCommand.robot_id == robot.id,
            or_(RobotCommand.status == "queued", (RobotCommand.status == "delivered") & (RobotCommand.delivered_at < retry_before)),
        )
        .order_by(RobotCommand.created_at.asc())
        .first()
    )
    if not command:
        return {"command": None}
    command.status = "delivered"
    command.delivered_at = now
    robot.last_seen_at = now
    db.commit()
    return {"command": {"id": command.id, "type": command.command_type, "payload": json.loads(command.payload_json or "{}"), "created_at": command.created_at.isoformat()}}


@router.post("/api/robot/commands/{command_id}/ack")
def acknowledge_robot_command(command_id: str, payload: RobotCommandAckPayload, robot: Robot = Depends(get_robot_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    command = db.query(RobotCommand).filter(RobotCommand.id == command_id, RobotCommand.robot_id == robot.id).first()
    if not command:
        raise HTTPException(status_code=404, detail="Robot command not found.")
    command.status = payload.status
    command.result_text = payload.result
    command.completed_at = datetime.now(timezone.utc)
    robot.last_seen_at = command.completed_at
    db.commit()
    return {"id": command.id, "status": command.status}


@router.get("/api/robot/mission")
def get_robot_mission(robot: Robot = Depends(get_robot_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    if not robot.farm_id:
        raise HTTPException(status_code=404, detail="Robot is not assigned to any farm.")
    farm = db.query(Farm).filter(Farm.id == robot.farm_id).first()
    plots = db.query(Plot).filter(Plot.farm_id == farm.id).all()
    cells_by_plot = {p.id: db.query(PlotCell).filter(PlotCell.plot_id == p.id).all() for p in plots}
    points = plan_farm_mission(plots, cells_by_plot, farm.centroid_lat, farm.centroid_lon)
    planned_sess = (
        db.query(PatrolSession)
        .filter(PatrolSession.robot_id == robot.id, PatrolSession.status == "planned")
        .order_by(PatrolSession.started_at.desc())
        .first()
    )
    return {
        "robot_id": robot.id,
        "farm_id": farm.id,
        "planned_session_id": planned_sess.id if planned_sess else None,
        "points": points,
    }


@router.post("/api/robot/sessions", status_code=201)
def create_robot_session(payload: SessionStartPayload, robot: Robot = Depends(get_robot_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    if not robot.farm_id or not robot.owner_user_id:
        raise HTTPException(status_code=400, detail="Robot must be assigned to a farm before starting a session.")
    if payload.idempotency_key:
        existing = db.query(PatrolSession).filter(PatrolSession.idempotency_key == payload.idempotency_key).first()
        if existing:
            return {"id": existing.id, "status": existing.status, "idempotent_replay": True, "source": existing.source}

    src = "simulator" if payload.source == "simulator" else "robot"
    if src == "simulator" and not settings.allow_simulator:
        raise HTTPException(status_code=403, detail="Simulator disabled.")

    sid = f"pat_{uuid.uuid4().hex[:10]}"
    sess = PatrolSession(
        id=sid,
        robot_id=robot.id,
        farm_id=robot.farm_id,
        user_id=robot.owner_user_id,
        status=payload.status,
        source=src,
        idempotency_key=payload.idempotency_key,
    )
    db.add(sess)
    robot.status = "patrolling" if payload.status == "running" else "online"
    robot.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": sid, "status": sess.status, "source": sess.source, "idempotent_replay": False}


@router.patch("/api/robot/sessions/{session_id}")
def patch_robot_session(session_id: str, payload: SessionPatchPayload, robot: Robot = Depends(get_robot_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    sess = db.query(PatrolSession).filter(PatrolSession.id == session_id, PatrolSession.robot_id == robot.id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Patrol session not found for this robot.")
    sess.status = payload.status
    if payload.distance_m is not None:
        sess.distance_m = payload.distance_m
    if payload.cells_covered is not None:
        sess.cells_covered = payload.cells_covered
    if payload.status in ("completed", "aborted"):
        sess.ended_at = datetime.now(timezone.utc)
        robot.status = "online"
    db.commit()
    return {"id": sess.id, "status": sess.status, "distance_m": sess.distance_m, "cells_covered": sess.cells_covered}


@router.post("/api/robot/telemetry/batch")
def post_telemetry_batch(payload: TelemetryBatchPayload, robot: Robot = Depends(get_robot_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    farm = db.query(Farm).filter(Farm.id == robot.farm_id).first() if robot.farm_id else None
    src = "simulator" if payload.source == "simulator" else "robot"
    if src == "simulator" and not settings.allow_simulator:
        raise HTTPException(status_code=403, detail="Simulator disabled.")

    inserted = 0
    skipped = 0
    for pt in payload.points:
        if pt.idempotency_key and db.query(RobotTelemetry).filter(RobotTelemetry.idempotency_key == pt.idempotency_key).first():
            skipped += 1
            continue
        _check_farm_geofence(farm, pt.lat, pt.lon)
        db.add(
            RobotTelemetry(
                robot_id=robot.id,
                session_id=payload.session_id,
                ts=_parse_ts(pt.ts),
                lat=pt.lat,
                lon=pt.lon,
                heading=pt.heading,
                speed=pt.speed,
                battery_v=pt.battery_v,
                mode=pt.mode,
                gps_quality=pt.gps_quality,
                source=src,
                idempotency_key=pt.idempotency_key,
            )
        )
        robot.last_lat, robot.last_lon = pt.lat, pt.lon
        if pt.battery_v is not None:
            robot.battery_v = pt.battery_v
        inserted += 1

    robot.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    return {"inserted": inserted, "skipped_duplicates": skipped}


@router.post("/api/robot/readings/batch")
def post_readings_batch(payload: ReadingsBatchPayload, robot: Robot = Depends(get_robot_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    if not robot.farm_id:
        raise HTTPException(status_code=400, detail="Robot is not assigned to a farm.")
    farm = db.query(Farm).filter(Farm.id == robot.farm_id).first()
    src = _resolve_source(payload.source)
    plots = db.query(Plot).filter(Plot.farm_id == farm.id).all()
    all_cells = {p.id: db.query(PlotCell).filter(PlotCell.plot_id == p.id).all() for p in plots}

    inserted = 0
    skipped = 0
    touched_cells: set[str] = set()
    cell_to_plot: dict[str, Plot] = {}

    for item in payload.readings:
        if item.idempotency_key and db.query(SensorReading).filter(SensorReading.idempotency_key == item.idempotency_key).first():
            skipped += 1
            continue
        _check_farm_geofence(farm, item.lat, item.lon)

        matched_plot = None
        matched_cell = None
        for p in plots:
            if shape(json.loads(p.geometry_geojson)).buffer(0.0001).contains(Point(item.lon, item.lat)):
                matched_plot = p
                matched_cell = find_cell_for_point(all_cells[p.id], item.lat, item.lon)
                break

        db.add(
            SensorReading(
                id=f"rd_{uuid.uuid4().hex[:12]}",
                session_id=payload.session_id,
                robot_id=robot.id,
                farm_id=farm.id,
                plot_id=matched_plot.id if matched_plot else None,
                cell_id=matched_cell.id if matched_cell else None,
                ts=_parse_ts(item.ts),
                lat=item.lat,
                lon=item.lon,
                soil_moisture_raw=item.soil_moisture_raw,
                soil_moisture_pct=_calibrate_moisture(item.soil_moisture_raw, robot),
                air_temp_c=item.air_temp_c,
                humidity_pct=item.humidity_pct,
                source=src,
                idempotency_key=item.idempotency_key,
            )
        )
        inserted += 1
        if matched_cell and matched_plot:
            touched_cells.add(matched_cell.id)
            cell_to_plot[matched_cell.id] = matched_plot

    db.flush()
    for cid in touched_cells:
        c_obj = db.query(PlotCell).filter(PlotCell.id == cid).first()
        if c_obj:
            compute_cell_status(db, c_obj, plot=cell_to_plot[cid])

    db.commit()
    return {"inserted": inserted, "skipped_duplicates": skipped, "updated_cells": len(touched_cells)}


@router.post("/api/robot/scans")
async def post_robot_scan(
    image: UploadFile = File(...),
    lat: float | None = Form(default=None),
    lon: float | None = Form(default=None),
    ts: str | None = Form(default=None),
    session_id: str | None = Form(default=None),
    source: str = Form(default="robot"),
    idempotency_key: str | None = Form(default=None),
    robot: Robot = Depends(get_robot_actor),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not robot.farm_id or not robot.owner_user_id:
        raise HTTPException(status_code=400, detail="Robot not linked to a farm.")
    if idempotency_key:
        existing = db.query(Scan).filter(Scan.idempotency_key == idempotency_key).first()
        if existing:
            return {"id": existing.id, "decision_state": existing.decision_state, "idempotent_replay": True}

    farm = db.query(Farm).filter(Farm.id == robot.farm_id).first()
    if (lat is None) != (lon is None):
        raise HTTPException(status_code=422, detail="Send both latitude and longitude, or omit both when GPS has no fix.")
    if lat is not None and lon is not None:
        _check_farm_geofence(farm, lat, lon)
    src = "simulator" if source == "simulator" else "robot"
    if src == "simulator" and not settings.allow_simulator:
        raise HTTPException(status_code=403, detail="Simulator disabled.")

    saved_path, exif_stripped = await save_validated_upload(image, keep_exif_consent=True)
    exg = compute_canopy_exg(saved_path)

    plots = db.query(Plot).filter(Plot.farm_id == farm.id).all()
    matched_plot: Plot | None = None
    matched_cell: PlotCell | None = None
    for p in plots:
        if lat is not None and lon is not None and shape(json.loads(p.geometry_geojson)).buffer(0.0001).contains(Point(lon, lat)):
            matched_plot = p
            cells = db.query(PlotCell).filter(PlotCell.plot_id == p.id).all()
            matched_cell = find_cell_for_point(cells, lat, lon)
            break

    # A scan without GPS can still be saved and shown to the farmer. Use the
    # assigned farm center only for contextual weather risk; keep the scan's
    # own lat/lon NULL so the UI and map never imply a GPS fix existed.
    weather_lat = lat if lat is not None else (farm.centroid_lat if farm else None)
    weather_lon = lon if lon is not None else (farm.centroid_lon if farm else None)
    weather_payload = await fetch_weather(db, weather_lat, weather_lon) if weather_lat is not None and weather_lon is not None else {}
    crop_id = matched_plot.crop_id if matched_plot else None
    stage = matched_plot.stage if matched_plot else "vegetative"
    res = make_decision(
        db,
        image_path=saved_path,
        crop_id=crop_id,
        stage=stage,
        lat=weather_lat,
        lon=weather_lon,
        state=farm.state,
        language="en",
        symptom_answers={},
        weather_payload=weather_payload,
    )

    top_threat = res.get("top_threat")
    top_threat_id = top_threat["threat_id"] if top_threat else None
    scope_rejected = res.get("quality", {}).get("reason") in ("not_a_leaf", "unsupported_crop", "crop_mismatch", "scope_unverified")
    resolved_crop_id = None if scope_rejected else (crop_id or (res["predictions"][0]["crop_id"] if res["predictions"] else None))
    sid = f"scn_{uuid.uuid4().hex[:12]}"
    scan_ts = _parse_ts(ts)
    is_sim = src == "simulator"
    sc = Scan(
        id=sid,
        plot_id=matched_plot.id if matched_plot else None,
        cell_id=matched_cell.id if matched_cell else None,
        session_id=session_id,
        user_id=robot.owner_user_id,
        image_path=str(saved_path),
        exif_stripped=exif_stripped,
        exif_consent=True,
        crop_id=resolved_crop_id,
        stage=stage,
        language="en",
        tier=res["tier"],
        source=src,
        canopy_exg=exg,
        quality_json=json.dumps(res["quality"]),
        predictions_json=json.dumps(res["predictions"]),
        severity_json=json.dumps(res["severity"]),
        risk_json=json.dumps(res["risk"]),
        decision_state=res["decision_state"],
        top_threat_id=top_threat_id,
        lat=lat,
        lon=lon,
        idempotency_key=idempotency_key,
        simulated=is_sim,
        created_at=scan_ts,
    )
    db.add(sc)
    db.flush()

    if res["should_escalate"]:
        db.add(
            Escalation(
                id=f"esc_{uuid.uuid4().hex[:10]}",
                scan_id=sid,
                plot_id=matched_plot.id if matched_plot else None,
                farmer_id=robot.owner_user_id,
                status="pending",
                urgency="high" if res["severity"].get("bucket") in ("high", "severe") else "medium",
                reason=res.get("escalation_reason") or "Robot scan flagged for review",
                simulated=is_sim,
            )
        )

    if res["decision_state"] in ("likely", "healthy_at_risk") and top_threat_id:
        db.add(
            Alert(
                id=f"al_{uuid.uuid4().hex[:10]}",
                farm_id=farm.id,
                plot_id=matched_plot.id if matched_plot else None,
                cell_id=matched_cell.id if matched_cell else None,
                user_id=robot.owner_user_id,
                scan_id=sid,
                threat_id=top_threat_id,
                crop_id=resolved_crop_id or "unknown",
                level="high" if res["decision_state"] == "likely" else "watch",
                title=f"{top_threat['name_en']} ({res['decision_state'].replace('_', ' ')})",
                reasons_json=json.dumps(res["risk"].get("reasons", [])),
                status="active",
                simulated=is_sim,
            )
        )

    if matched_cell:
        compute_cell_status(db, matched_cell, plot=matched_plot)
    db.commit()
    return {
        "id": sid,
        "plot_id": matched_plot.id if matched_plot else None,
        "cell_id": matched_cell.id if matched_cell else None,
        "decision_state": res["decision_state"],
        "top_threat_id": top_threat_id,
        "crop_id": resolved_crop_id,
        "gps_fix": lat is not None and lon is not None,
        "canopy_exg": exg,
        "source": src,
    }


def _robot_ip_setting(db: Session, robot_id: str) -> AppSetting | None:
    return db.query(AppSetting).filter(AppSetting.key == f"robot-ip:{robot_id}").first()


@router.post("/api/my-robot/pair")
def pair_my_robot(payload: FarmerRobotPairPayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    raise HTTPException(status_code=410, detail="Robot assignment is managed by an administrator. Ask your farm administrator to assign the robot to your account and farm.")


@router.put("/api/my-robot/connection")
def save_robot_connection(payload: RobotConnectionPayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    robots = db.query(Robot).filter(Robot.owner_user_id == actor.user_id).order_by(Robot.created_at.desc()).all()
    if not robots:
        raise HTTPException(status_code=404, detail="Pair a robot before saving its IP address.")
    try:
        address = ipaddress.ip_address(payload.ip_address.strip())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Enter a valid IPv4 or IPv6 address, without a port or URL.") from exc
    if address.is_unspecified or address.is_multicast:
        raise HTTPException(status_code=422, detail="Enter a usable robot IP address.")
    robot = robots[0]
    key = f"robot-ip:{robot.id}"
    setting = _robot_ip_setting(db, robot.id)
    if setting:
        setting.value_json = json.dumps({"ip_address": str(address)})
        setting.updated_by = actor.user_id
    else:
        db.add(AppSetting(key=key, value_json=json.dumps({"ip_address": str(address)}), updated_by=actor.user_id))
    db.commit()
    return {"robot_id": robot.id, "ip_address": str(address)}


@router.post("/api/my-robot/commands")
def queue_my_robot_command(payload: FarmerRobotCommandPayload, actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    robot = db.query(Robot).filter(Robot.owner_user_id == actor.user_id).order_by(Robot.created_at.desc()).first()
    if not robot:
        raise HTTPException(status_code=404, detail="Pair a robot before sending it commands.")
    # Never leave movement commands queued for a robot whose current state is unknown.
    # It could reconnect later and execute a stale command after field conditions change.
    if payload.command_type != "fetch_status":
        last_seen = robot.last_seen_at
        if last_seen is None:
            raise HTTPException(status_code=409, detail="Robot has not checked in yet. Fetch status after its agent connects before sending a movement command.")
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - last_seen > timedelta(minutes=settings.robot_offline_minutes):
            raise HTTPException(status_code=409, detail="Robot is offline or its status is stale. Refresh its status before sending a movement command.")
    queued_count = db.query(RobotCommand).filter(RobotCommand.robot_id == robot.id, RobotCommand.status.in_(["queued", "delivered"])).count()
    if queued_count >= 10:
        raise HTTPException(status_code=429, detail="The robot has 10 commands awaiting acknowledgement. Wait for it to check in before sending more.")
    command = RobotCommand(id=f"cmd_{uuid.uuid4().hex[:12]}", robot_id=robot.id, requested_by=actor.user_id, command_type=payload.command_type, payload_json="{}", status="queued")
    db.add(command)
    db.commit()
    return {"id": command.id, "command_type": command.command_type, "status": command.status, "created_at": command.created_at.isoformat()}


@router.get("/api/my-robot")
def get_my_robot_status(actor: Actor = Depends(get_current_actor), db: Session = Depends(get_db)) -> dict[str, Any]:
    mock_mode = demo_access_enabled(db, actor.user_id)
    robot_query = db.query(Robot).filter(Robot.owner_user_id == actor.user_id)
    if not mock_mode:
        robot_query = robot_query.filter(Robot.simulated.is_(False))
    robots = robot_query.order_by(Robot.created_at.desc()).all()
    if not robots:
        return {"robot": None, "patrols": [], "patrols_this_month": 0, "telemetry": [], "commands": []}
    r = robots[0]
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=settings.robot_offline_minutes)
    online_now = False
    if r.last_seen_at:
        ls = r.last_seen_at if r.last_seen_at.tzinfo else r.last_seen_at.replace(tzinfo=timezone.utc)
        online_now = ls >= cutoff
    computed_status = "online" if (mock_mode and r.simulated) else (r.status if online_now else "offline")

    session_query = db.query(PatrolSession).filter(PatrolSession.robot_id == r.id)
    telemetry_query = db.query(RobotTelemetry).filter(RobotTelemetry.robot_id == r.id)
    if not mock_mode:
        session_query = session_query.filter(PatrolSession.source != "simulator")
        telemetry_query = telemetry_query.filter(RobotTelemetry.source != "simulator")
    sessions = session_query.order_by(PatrolSession.started_at.desc()).limit(10).all()
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_query = db.query(PatrolSession).filter(PatrolSession.robot_id == r.id, PatrolSession.started_at >= month_start)
    if not mock_mode:
        month_query = month_query.filter(PatrolSession.source != "simulator")
    month_count = month_query.count()
    ip_setting = _robot_ip_setting(db, r.id)
    ip_address = json.loads(ip_setting.value_json).get("ip_address") if ip_setting else None
    telemetry_rows = telemetry_query.order_by(RobotTelemetry.ts.desc()).limit(20).all()
    command_rows = db.query(RobotCommand).filter(RobotCommand.robot_id == r.id).order_by(RobotCommand.created_at.desc()).limit(20).all()
    return {
        "robot": {
            "id": r.id,
            "name": r.name,
            "serial": r.serial,
            "farm_id": r.farm_id,
            "firmware": r.firmware,
            "battery_v": r.battery_v,
            "mode": r.mode,
            "status": computed_status,
            "last_lat": r.last_lat,
            "last_lon": r.last_lon,
            "last_seen_at": (datetime.now(timezone.utc) - timedelta(minutes=4)).isoformat() if mock_mode and r.simulated else (r.last_seen_at.isoformat() if r.last_seen_at else None),
            "simulated": bool(r.simulated),
            "ip_address": ip_address,
            "connected": bool(mock_mode and r.simulated) or online_now,
        },
        "patrols": [
            {
                "id": s.id,
                "status": s.status,
                "started_at": s.started_at.isoformat(),
                "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                "distance_m": s.distance_m,
                "cells_covered": s.cells_covered,
                "source": s.source,
            }
            for s in sessions
        ],
        "patrols_this_month": month_count,
        "telemetry": [{"ts": row.ts.isoformat(), "lat": row.lat, "lon": row.lon, "battery_v": row.battery_v, "mode": row.mode, "speed": row.speed} for row in telemetry_rows],
        "commands": [{"id": row.id, "command_type": row.command_type, "status": row.status, "result": row.result_text, "created_at": row.created_at.isoformat(), "completed_at": row.completed_at.isoformat() if row.completed_at else None} for row in command_rows],
    }
