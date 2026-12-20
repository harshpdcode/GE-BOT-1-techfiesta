"""Transparent zone health computation (green/yellow/red/grey) from leaf, soil, and canopy data."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.models import CellStatus, Plot, PlotCell, Scan, SensorReading, SoilTest


def load_zone_rules() -> dict[str, Any]:
    path = get_settings().knowledge_dir / "zone_rules.json"
    return json.loads(path.read_text(encoding="utf-8"))


def compute_canopy_exg(image_path: Path) -> float | None:
    """Compute mean normalized Excess-Green Index (2G - R - B) / 255 as a relative canopy indicator."""
    try:
        with Image.open(image_path) as image:
            rgb = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0
        if rgb.size == 0:
            return None
        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        exg = 2.0 * g - r - b
        return round(float(np.mean(exg)), 4)
    except Exception:
        return None


def evaluate_soil_moisture_state(
    moisture_raw: float | None,
    moisture_pct: float | None,
    rules: dict[str, Any],
) -> tuple[str, str | None]:
    cfg = rules["soil_moisture_thresholds"]
    if moisture_pct is not None:
        band = cfg["calibrated_pct"]
        if moisture_pct < band["dry_severe_below"]:
            return "dry_severe", f"Calibrated soil moisture critically low ({moisture_pct:.1f}%)"
        if moisture_pct < band["dry_watch_below"]:
            return "dry_watch", f"Calibrated soil moisture low ({moisture_pct:.1f}%)"
        if moisture_pct > band["wet_severe_above"]:
            return "wet_severe", f"Soil waterlogged risk ({moisture_pct:.1f}%)"
        if moisture_pct > band["wet_watch_above"]:
            return "wet_watch", f"Soil moisture high ({moisture_pct:.1f}%)"
        return "ok", None

    if moisture_raw is not None:
        # Uncalibrated 12-bit ESP32 ADC (0..4095): higher raw typically means drier soil
        norm = max(0.0, min(1.0, float(moisture_raw) / 4095.0))
        u = cfg["uncalibrated_raw_ratio"]
        if norm >= u["dry_severe_above_norm"]:
            return "dry_severe", f"Soil moisture raw critically dry (raw={int(moisture_raw)}, uncalibrated)"
        if norm >= u["dry_watch_above_norm"]:
            return "dry_watch", f"Soil moisture raw trending dry (raw={int(moisture_raw)}, uncalibrated)"
        if norm <= u["wet_severe_below_norm"]:
            return "wet_severe", f"Soil moisture raw very wet/saturated (raw={int(moisture_raw)}, uncalibrated)"
        if norm <= u["wet_watch_below_norm"]:
            return "wet_watch", f"Soil moisture raw high (raw={int(moisture_raw)}, uncalibrated)"
        return "ok", "Relative moisture ok (uncalibrated ADC; add probe curve to show %)"

    return "unknown", None


def compute_cell_status(
    db: Session,
    cell: PlotCell,
    plot: Plot | None = None,
    as_of: datetime | None = None,
    rules: dict[str, Any] | None = None,
) -> CellStatus:
    rules = rules or load_zone_rules()
    now = as_of or datetime.now(timezone.utc)
    freshness_cutoff = now - timedelta(days=int(rules.get("freshness_window_days", 7)))
    leaf_cutoff = now - timedelta(days=int(rules.get("leaf_scan_window_days", 14)))

    # Latest scan assigned to this cell up to as_of
    scan_q = (
        db.query(Scan)
        .filter(Scan.cell_id == cell.id, Scan.created_at <= now)
        .order_by(Scan.created_at.desc())
    )
    latest_scan = scan_q.first()

    # Latest sensor reading in cell up to as_of
    reading_q = (
        db.query(SensorReading)
        .filter(SensorReading.cell_id == cell.id, SensorReading.ts <= now)
        .order_by(SensorReading.ts.desc())
    )
    latest_reading = reading_q.first()

    reasons: list[str] = []
    leaf_state = "unknown"
    soil_state = "unknown"
    plant_state = "unknown"
    confidence = 0.0
    last_obs: datetime | None = None
    src = "computed"

    # Evaluate leaf health within leaf_scan_window_days
    if latest_scan and latest_scan.created_at:
        sc_ts = latest_scan.created_at if latest_scan.created_at.tzinfo else latest_scan.created_at.replace(tzinfo=timezone.utc)
        if sc_ts >= leaf_cutoff:
            last_obs = sc_ts
            src = latest_scan.source or "computed"
            sev = json.loads(latest_scan.severity_json or "{}")
            risk = json.loads(latest_scan.risk_json or "{}")
            confidence = float(risk.get("image_evidence", 0.0))
            sev_bucket = sev.get("bucket", "unknown")
            low_conf_cutoff = float(rules.get("low_confidence_cutoff", 0.80))

            if latest_scan.decision_state in ("likely", "confirmed"):
                if confidence >= low_conf_cutoff and sev_bucket in ("moderate", "high", "severe"):
                    leaf_state = "red"
                    reasons.append(f"Confirmed/likely {latest_scan.top_threat_id or 'disease'} ({sev_bucket} severity, {int(confidence*100)}% conf)")
                else:
                    leaf_state = "yellow"
                    reasons.append(f"Moderate/low-severity finding ({latest_scan.top_threat_id or latest_scan.decision_state})")
            elif latest_scan.decision_state in ("possible", "uncertain", "advisory_only", "healthy_at_risk"):
                leaf_state = "yellow"
                reasons.append(f"Watch state ({latest_scan.decision_state.replace('_', ' ')})")
            elif latest_scan.decision_state == "healthy":
                leaf_state = "green"
                reasons.append("Leaf scan healthy")

            if latest_scan.canopy_exg is not None:
                exg_min = float(rules.get("plant_greenness_exg", {}).get("watch_below", 0.04))
                if latest_scan.canopy_exg < exg_min:
                    plant_state = "low_greenness"
                    reasons.append(f"Relative canopy ExG low ({latest_scan.canopy_exg:.3f}; indicator only)")
                else:
                    plant_state = "ok"

    # Evaluate soil moisture within freshness_window_days
    if latest_reading and latest_reading.ts:
        rd_ts = latest_reading.ts if latest_reading.ts.tzinfo else latest_reading.ts.replace(tzinfo=timezone.utc)
        if rd_ts >= freshness_cutoff:
            if last_obs is None or rd_ts > last_obs:
                last_obs = rd_ts
            if src == "computed":
                src = latest_reading.source
            s_state, s_reason = evaluate_soil_moisture_state(
                latest_reading.soil_moisture_raw, latest_reading.soil_moisture_pct, rules
            )
            soil_state = s_state
            if s_reason:
                reasons.append(s_reason)

    # Include plot-level Soil Health Card pH/EC watch check if soil tests exist
    if plot:
        shc = db.query(SoilTest).filter(SoilTest.plot_id == plot.id).order_by(SoilTest.created_at.desc()).first()
        if shc and ((shc.ph is not None and (shc.ph < 5.5 or shc.ph > 8.5)) or (shc.ec_dsm is not None and shc.ec_dsm >= 4.0)):
            if soil_state == "ok":
                soil_state = "shc_stress"
            reasons.append("Soil Health Card indicates pH/EC stress on plot")

    # Combine into cell status: unknown is NEVER green
    if leaf_state == "red" or soil_state in ("dry_severe", "wet_severe"):
        status = "red"
    elif (
        leaf_state == "yellow"
        or soil_state in ("dry_watch", "wet_watch", "shc_stress")
        or plant_state == "low_greenness"
        or (leaf_state == "green" and soil_state == "unknown")
        or (soil_state == "ok" and leaf_state == "unknown")
    ):
        status = "yellow"
    elif leaf_state == "green" and soil_state == "ok":
        status = "green"
    else:
        status = "grey"
        if not reasons:
            reasons.append("No data yet within freshness window")

    row = db.query(CellStatus).filter(CellStatus.cell_id == cell.id).first()
    if row is None:
        row = CellStatus(cell_id=cell.id, plot_id=cell.plot_id)
        db.add(row)

    row.status = status
    row.leaf_state = leaf_state
    row.soil_state = soil_state
    row.plant_state = plant_state
    row.soil_moisture_raw = latest_reading.soil_moisture_raw if latest_reading else None
    row.soil_moisture_pct = latest_reading.soil_moisture_pct if latest_reading else None
    row.air_temp_c = latest_reading.air_temp_c if latest_reading else None
    row.humidity_pct = latest_reading.humidity_pct if latest_reading else None
    row.canopy_exg = latest_scan.canopy_exg if latest_scan else None
    row.reasons_json = json.dumps(reasons)
    row.source = src
    row.last_observed_at = last_obs
    row.confidence = confidence
    row.computed_at = datetime.now(timezone.utc)
    return row
