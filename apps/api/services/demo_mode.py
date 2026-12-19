"""Per-farmer mock-mode access and realistic, clearly simulated robot history."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from apps.api.models import AppSetting, Farm, PatrolSession, Plot, Robot, RobotTelemetry, Scan, SensorReading


def demo_access_enabled(db: Session, user_id: str) -> bool:
    setting = db.query(AppSetting).filter(AppSetting.key == f"shared_demo_access:{user_id}").first()
    if not setting:
        return False
    try:
        return bool(json.loads(setting.value_json).get("enabled", False))
    except (TypeError, json.JSONDecodeError):
        return False


def ensure_farmer_demo_history(db: Session, user_id: str, farm: Farm, plots: list[Plot]) -> Robot | None:
    """Materialize a stable week of sample history for the farmer's own selected farm."""
    robot = (
        db.query(Robot)
        .filter(Robot.owner_user_id == user_id, Robot.farm_id == farm.id, Robot.simulated.is_(True))
        .order_by(Robot.created_at.desc())
        .first()
    )
    if not robot:
        digest = hashlib.sha1(f"{user_id}:{farm.id}".encode()).hexdigest()[:10].upper()
        robot = Robot(
            id=f"mock_robot_{digest.lower()}",
            name="GE-BOT-1 Field Demo",
            serial=f"MOCK-{digest}",
            owner_user_id=user_id,
            farm_id=farm.id,
            firmware="demo-1.0",
            battery_v=12.2,
            mode="idle",
            last_lat=farm.centroid_lat,
            last_lon=farm.centroid_lon,
            status="online",
            simulated=True,
        )
        db.add(robot)
        db.flush()

    # A stable per-farm marker makes repeated dashboard polling safe and cheap,
    # while still adding history if the farmer maps another plot later.
    digest = hashlib.sha1(f"{user_id}:{farm.id}:{robot.id}".encode()).hexdigest()[:16]
    marker_key = f"mock_history:{digest}"
    marker = db.query(AppSetting).filter(AppSetting.key == marker_key).first()
    marker_data = {}
    if marker:
        try:
            marker_data = json.loads(marker.value_json)
        except (TypeError, json.JSONDecodeError):
            marker_data = {}
    seeded_plot_ids = set(marker_data.get("plot_ids", []))
    selected_plots = [plot for plot in plots if plot.id not in seeded_plot_ids]
    if marker and not selected_plots:
        return robot

    now = datetime.now(timezone.utc)
    target_plot = selected_plots[0] if selected_plots else (plots[0] if plots else None)
    batch = hashlib.sha1(",".join(plot.id for plot in selected_plots).encode()).hexdigest()[:8] if selected_plots else "farm"
    # Each sample day reads like a normal robot patrol summary with a modest route.
    for day_index, (distance, coverage, battery) in enumerate(((680, 34, 12.5), (745, 38, 12.4), (590, 29, 12.35), (810, 42, 12.3), (625, 31, 12.2), (720, 36, 12.15))):
        started = now - timedelta(days=6 - day_index, hours=2 + day_index % 3)
        session_id = f"mock_pat_{digest}_{batch}_{day_index + 1}"
        session = PatrolSession(
            id=session_id,
            robot_id=robot.id,
            farm_id=farm.id,
            user_id=user_id,
            started_at=started,
            ended_at=started + timedelta(minutes=28 + day_index * 2),
            status="completed",
            planned_points_json="[]",
            distance_m=float(distance),
            cells_covered=coverage,
            source="simulator",
            idempotency_key=f"mock-session-{digest}-{batch}-{day_index + 1}",
        )
        db.add(session)
        reading_plot = selected_plots[day_index % len(selected_plots)] if selected_plots else None
        lat = reading_plot.centroid_lat if reading_plot else farm.centroid_lat
        lon = reading_plot.centroid_lon if reading_plot else farm.centroid_lon
        # Three measured-looking positions make the robot trail visible on maps.
        for point_index, (dlat, dlon) in enumerate(((0.0000, 0.0000), (0.00035, 0.00022), (0.00012, -0.00028))):
            db.add(RobotTelemetry(
                robot_id=robot.id,
                session_id=session_id,
                ts=started + timedelta(minutes=point_index * 12),
                lat=lat + dlat,
                lon=lon + dlon,
                heading=float((day_index * 57 + point_index * 95) % 360),
                speed=0.45 if point_index else 0.0,
                battery_v=battery - point_index * 0.03,
                mode="auto",
                gps_quality=0.96,
                source="simulator",
                idempotency_key=f"mock-telemetry-{digest}-{batch}-{day_index + 1}-{point_index + 1}",
            ))
        moisture = (38, 36, 34, 32, 35, 37)[day_index]
        db.add(SensorReading(
            id=f"mock_read_{digest}_{batch}_{day_index + 1}",
            session_id=session_id,
            robot_id=robot.id,
            farm_id=farm.id,
            plot_id=reading_plot.id if reading_plot else None,
            ts=started + timedelta(minutes=20),
            lat=lat,
            lon=lon,
            soil_moisture_raw=moisture * 10,
            soil_moisture_pct=float(moisture),
            air_temp_c=25.2 + day_index * 0.4,
            humidity_pct=48.0 - day_index * 1.2,
            source="simulator",
            idempotency_key=f"mock-reading-{digest}-{batch}-{day_index + 1}",
        ))

    # Include a balanced scan history so the farmer can explore issue tracking.
    if selected_plots:
        for plot in selected_plots:
            crop = (plot.crop_id or "tomato").lower()
            threat = {"tomato": "tomato_early_blight", "wheat": "wheat_leaf_rust", "rice": "rice_blast", "cotton": "cotton_bacterial_blight", "potato": "potato_early_blight"}.get(crop, "leaf_spot")
            events = ((5, "possible", threat), (3, "healthy", None), (1, "healthy", None))
            plot_digest = hashlib.sha1(plot.id.encode()).hexdigest()[:6]
            for day_ago, state, threat_id in events:
                scan_id = f"mock_scan_{digest}_{plot_digest}_{day_ago}"
                if db.query(Scan.id).filter(Scan.id == scan_id).first():
                    continue
                when = now - timedelta(days=day_ago, hours=3)
                db.add(Scan(
                    id=scan_id,
                    plot_id=plot.id,
                    user_id=user_id,
                    crop_id=crop,
                    stage=plot.stage or "vegetative",
                    language="en",
                    tier="advisory",
                    source="simulator",
                    quality_json=json.dumps({"ok": True, "note": "Illustrative mock-mode record"}),
                    predictions_json="[]",
                    severity_json=json.dumps({"bucket": "low" if state == "possible" else "none", "lesion_pct": 8 if state == "possible" else 0}),
                    risk_json=json.dumps({"reasons": ["Illustrative mock-mode record"]}),
                    decision_state=state,
                    top_threat_id=threat_id,
                    lat=plot.centroid_lat,
                    lon=plot.centroid_lon,
                    simulated=True,
                    created_at=when,
                ))

    robot.battery_v = 12.15
    robot.mode = "idle"
    robot.last_lat = target_plot.centroid_lat if target_plot else farm.centroid_lat
    robot.last_lon = target_plot.centroid_lon if target_plot else farm.centroid_lon
    robot.last_seen_at = now - timedelta(minutes=4)
    robot.status = "online"
    marker_payload = {"farm_id": farm.id, "plot_ids": sorted(seeded_plot_ids | {plot.id for plot in selected_plots})}
    if marker:
        marker.value_json = json.dumps(marker_payload)
        marker.updated_by = user_id
    else:
        db.add(AppSetting(key=marker_key, value_json=json.dumps(marker_payload), updated_by=user_id))
    db.commit()
    return robot
