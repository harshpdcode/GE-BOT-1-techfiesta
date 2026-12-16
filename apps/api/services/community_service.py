"""Community outbreak signal using haversine radius queries across recent confirmed/likely scans."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.models import Alert, Field, Scan
from apps.api.services.weather_service import haversine_km


def compute_neighbour_signal(
    db: Session,
    lat: float | None,
    lon: float | None,
    crop_id: str | None,
    threat_id: str | None,
    exclude_scan_id: str | None = None,
) -> dict[str, Any]:
    """Count nearby confirmed/likely cases within OUTBREAK_RADIUS_KM and OUTBREAK_WINDOW_DAYS."""
    settings = get_settings()
    if lat is None or lon is None or not crop_id:
        return {"nearby_cases": 0, "radius_km": settings.outbreak_radius_km, "window_days": settings.outbreak_window_days, "score": 0.0, "outbreak_triggered": False, "reason": None}

    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.outbreak_window_days)
    recent_scans = (
        db.query(Scan)
        .filter(Scan.created_at >= cutoff)
        .filter(Scan.decision_state.in_(["likely", "confirmed"]))
        .all()
    )

    nearby = 0
    for sc in recent_scans:
        if exclude_scan_id and sc.id == exclude_scan_id:
            continue
        if sc.crop_id != crop_id:
            continue
        if threat_id and sc.top_threat_id != threat_id:
            continue
        if sc.lat is None or sc.lon is None:
            continue
        if haversine_km(lat, lon, sc.lat, sc.lon) <= settings.outbreak_radius_km:
            nearby += 1

    outbreak = nearby >= settings.outbreak_min_cases
    score = min(1.0, round(nearby / max(1, settings.outbreak_min_cases), 3))
    reason = (
        f"{nearby} confirmed/likely cases within {settings.outbreak_radius_km:.0f} km in last {settings.outbreak_window_days} days"
        if nearby > 0
        else None
    )
    return {
        "nearby_cases": nearby,
        "radius_km": settings.outbreak_radius_km,
        "window_days": settings.outbreak_window_days,
        "score": score,
        "outbreak_triggered": outbreak,
        "reason": reason,
    }


def maybe_raise_outbreak_alerts(
    db: Session,
    scan: Scan,
    neighbour_info: dict[str, Any],
    threat_name: str,
) -> list[Alert]:
    """If N+ cases occur within X km, raise nearby outbreak alerts for sibling fields growing the same crop."""
    if not neighbour_info.get("outbreak_triggered") or scan.lat is None or scan.lon is None or not scan.crop_id or not scan.top_threat_id:
        return []
    settings = get_settings()
    fields = db.query(Field).filter(Field.crop_id == scan.crop_id).all()
    created_alerts: list[Alert] = []
    for fld in fields:
        if haversine_km(scan.lat, scan.lon, fld.lat, fld.lon) > settings.outbreak_radius_km:
            continue
        existing = (
            db.query(Alert)
            .filter(Alert.field_id == fld.id, Alert.threat_id == scan.top_threat_id, Alert.is_outbreak_alert.is_(True), Alert.status == "active")
            .first()
        )
        if existing:
            continue
        import json
        import uuid

        al = Alert(
            id=f"al_outbreak_{uuid.uuid4().hex[:10]}",
            field_id=fld.id,
            scan_id=scan.id,
            threat_id=scan.top_threat_id,
            crop_id=scan.crop_id,
            level="high",
            title=f"Nearby outbreak: {threat_name}",
            reasons_json=json.dumps([neighbour_info["reason"]]),
            status="active",
            is_outbreak_alert=True,
            simulated=scan.simulated,
        )
        db.add(al)
        created_alerts.append(al)
    if created_alerts:
        db.commit()
    return created_alerts
