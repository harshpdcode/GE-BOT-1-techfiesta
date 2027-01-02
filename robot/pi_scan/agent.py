#!/usr/bin/env python3
"""Capture one scan package on a Raspberry Pi, save it locally, then sync it."""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import httpx
import pynmea2
import serial
from gpiozero import DigitalInputDevice

from edge_model import EdgeLeafModel
from outbox import ScanOutbox

LOG = logging.getLogger("gebot-pi-scan")
STOP = False


def stop(_signum: int, _frame: Any) -> None:
    global STOP
    STOP = True


def env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    return default if raw is None else raw.strip().lower() in ("1", "true", "yes", "on")


def capture_photo(camera_index: int, destination: Path) -> None:
    camera = cv2.VideoCapture(camera_index, cv2.CAP_V4L2)
    try:
        if not camera.isOpened():
            raise RuntimeError(f"Could not open USB camera index {camera_index}.")
        # Let auto-exposure/focus settle, then keep the latest readable frame.
        frame = None
        for _ in range(8):
            ok, candidate = camera.read()
            if ok and candidate is not None and candidate.size:
                frame = candidate
            time.sleep(0.12)
        if frame is None:
            raise RuntimeError("USB camera did not return a readable frame.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(destination), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92]):
            raise RuntimeError(f"Could not save camera image to {destination}.")
    finally:
        camera.release()


def read_sensor(port: str, baud: int, wait_seconds: float) -> dict[str, Any]:
    if not port:
        return {"status": "not_configured"}
    latest: dict[str, Any] | None = None
    try:
        with serial.Serial(port, baud, timeout=0.25) as stream:
            deadline = time.monotonic() + max(0.5, wait_seconds)
            while time.monotonic() < deadline:
                raw = stream.readline()
                if not raw:
                    continue
                try:
                    value = json.loads(raw.decode("utf-8").strip())
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if isinstance(value, dict) and any(value.get(k) is not None for k in ("soil_moisture_raw", "air_temp_c", "humidity_pct", "battery_v")):
                    latest = value
    except (OSError, serial.SerialException) as exc:
        return {"status": "unavailable", "error": str(exc)}
    return {"status": "ok", **latest} if latest else {"status": "no_sample"}


def read_gps(port: str, baud: int, max_age: float) -> dict[str, Any] | None:
    if not port:
        return None
    try:
        with serial.Serial(port, baud, timeout=0.4) as stream:
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                raw = stream.readline().decode("ascii", errors="ignore").strip()
                if not raw.startswith("$"):
                    continue
                try:
                    message = pynmea2.parse(raw)
                except pynmea2.ParseError:
                    continue
                if getattr(message, "sentence_type", "") == "RMC":
                    lat = getattr(message, "latitude", 0.0)
                    lon = getattr(message, "longitude", 0.0)
                    fix_time = getattr(message, "datetime", None)
                    if lat and lon and getattr(message, "status", "V") == "A" and fix_time:
                        if fix_time.tzinfo is None:
                            fix_time = fix_time.replace(tzinfo=timezone.utc)
                        age = abs((datetime.now(timezone.utc) - fix_time.astimezone(timezone.utc)).total_seconds())
                        if age <= max_age:
                            return {"lat": float(lat), "lon": float(lon), "fix_age_seconds": round(age, 2), "max_age_seconds": max_age}
    except (OSError, serial.SerialException) as exc:
        LOG.warning("GPS reader unavailable: %s", exc)
    return None


def upload_pending(outbox: ScanOutbox, client: httpx.Client) -> None:
    for row in outbox.pending():
        scan_id = str(row["id"])
        data: dict[str, str] = {"idempotency_key": scan_id, "ts": str(row["captured_at"]), "source": "robot"}
        if row["lat"] is not None and row["lon"] is not None:
            data["lat"] = str(row["lat"])
            data["lon"] = str(row["lon"])
        try:
            with open(row["image_path"], "rb") as photo:
                response = client.post("/api/robot/scans", data=data, files={"image": (Path(row["image_path"]).name, photo, "image/jpeg")})
            response.raise_for_status()
            body = response.json()
            server_scan_id = str(body["id"])

            sensor = json.loads(str(row["sensor_json"]))
            battery_v = sensor.get("battery_v")
            if battery_v is not None:
                heartbeat: dict[str, Any] = {"battery_v": float(battery_v), "mode": "idle"}
                if row["lat"] is not None and row["lon"] is not None:
                    heartbeat.update({"lat": float(row["lat"]), "lon": float(row["lon"])})
                heartbeat_response = client.post("/api/robot/heartbeat", json=heartbeat)
                heartbeat_response.raise_for_status()

            # The website's sensor-reading endpoint requires GPS. Do not invent
            # coordinates; keep this reading only in the local package if absent.
            reading_keys = ("soil_moisture_raw", "air_temp_c", "humidity_pct")
            has_location = row["lat"] is not None and row["lon"] is not None
            has_sensor_readings = any(sensor.get(k) is not None for k in reading_keys)
            if has_location and has_sensor_readings:
                reading = {k: sensor.get(k) for k in reading_keys}
                reading.update({"ts": str(row["captured_at"]), "lat": float(row["lat"]), "lon": float(row["lon"]), "idempotency_key": f"{scan_id}-sensor"})
                sensor_response = client.post("/api/robot/readings/batch", json={"source": "robot", "readings": [reading]})
                sensor_response.raise_for_status()
            outbox.uploaded(scan_id, server_scan_id, complete=(has_location or not has_sensor_readings))
            report_path = Path(row["image_path"]).with_suffix(".report.json")
            if report_path.is_file():
                try:
                    report = json.loads(report_path.read_text(encoding="utf-8"))
                    report["upload_state"] = "uploaded" if has_location or not has_sensor_readings else "partial_no_gps"
                    report["server_scan_id"] = server_scan_id
                    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                except (OSError, json.JSONDecodeError):
                    LOG.warning("Uploaded scan, but could not update local report %s", report_path)
            LOG.info("Uploaded package %s as website scan %s", scan_id, server_scan_id)
        except (OSError, httpx.HTTPError, ValueError, KeyError, json.JSONDecodeError) as exc:
            outbox.failed(scan_id, str(exc))
            LOG.warning("Package %s remains queued: %s", scan_id, exc)
            break


def scan_once(model: EdgeLeafModel, outbox: ScanOutbox, api: httpx.Client | None, camera_index: int, capture_dir: Path, sensor_port: str, sensor_baud: int, gps_port: str, gps_baud: int, gps_max_age: float) -> str:
    scan_id = f"pi-{uuid.uuid4().hex}"
    image_path = capture_dir / f"{scan_id}.jpg"
    captured_at = datetime.now(timezone.utc).isoformat()
    capture_photo(camera_index, image_path)
    prediction = model.predict(image_path, expected_crop_id=os.getenv("GEBOT_EXPECTED_CROP_ID") or None)
    sensor = read_sensor(sensor_port, sensor_baud, float(os.getenv("GEBOT_SENSOR_WAIT_SECONDS", "6")))
    gps = read_gps(gps_port, gps_baud, gps_max_age)
    gps_package = gps or {"status": "no_gps_fix", "lat": None, "lon": None}
    package = {
        "id": scan_id,
        "captured_at": captured_at,
        "photo": str(image_path),
        "model_result": prediction,
        "sensor_readings": sensor,
        "gps": gps_package,
        "upload_state": "pending",
    }
    outbox.add(scan_id, captured_at, image_path, prediction, sensor, gps_package)
    report_path = image_path.with_suffix(".report.json")
    report_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result = prediction
    if result.get("status") in ("likely", "possible", "uncertain"):
        LOG.info("Leaf scan: %s / %s (confidence %.1f%%, status %s)", result.get("crop_name", result.get("crop_id", "crop")), result.get("condition_name", "unknown"), 100.0 * float(result.get("confidence", 0.0)), result.get("status"))
        for item in result.get("recommendations", []):
            LOG.info("Guidance [%s]: %s; dose: %s; safety: %s; source: %s", item.get("type"), item.get("practice"), item.get("dose"), item.get("safety_notes"), item.get("source_url"))
    else:
        LOG.info("Leaf scan: %s (%s)", result.get("status", "no result"), result.get("message", "No diagnosis"))
    LOG.info("Saved scan package: %s", json.dumps(package, separators=(",", ":")))
    if api is not None:
        upload_pending(outbox, api)
    return scan_id


def main() -> int:
    parser = argparse.ArgumentParser(description="GE-BOT-1 Raspberry Pi stop-triggered offline leaf scan agent")
    parser.add_argument("--once", action="store_true", help="capture one package immediately; useful for bench setup")
    parser.add_argument("--no-upload", action="store_true", help="save locally without contacting the website")
    args = parser.parse_args()

    logging.basicConfig(level=os.getenv("GEBOT_LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    base = Path(__file__).resolve().parent
    model_dir = Path(os.getenv("GEBOT_MODEL_DIR", str(base / "assets")))
    capture_dir = Path(os.getenv("GEBOT_CAPTURE_DIR", str(Path.home() / ".local/share/gebot/pi-scan/photos")))
    outbox_path = Path(os.getenv("GEBOT_DB_PATH", str(Path.home() / ".local/share/gebot/pi-scan/outbox.sqlite3")))
    camera_index = int(os.getenv("GEBOT_CAMERA_INDEX", "0"))
    sensor_port = os.getenv("GEBOT_SENSOR_SERIAL", "/dev/ttyUSB0")
    sensor_baud = int(os.getenv("GEBOT_SENSOR_BAUD", "115200"))
    gps_port = os.getenv("GEBOT_GPS_SERIAL", "/dev/ttyUSB1")
    gps_baud = int(os.getenv("GEBOT_GPS_BAUD", "9600"))
    gps_max_age = float(os.getenv("GEBOT_GPS_MAX_AGE_SECONDS", "10"))
    cooldown = max(1.0, float(os.getenv("GEBOT_SCAN_COOLDOWN_SECONDS", "4")))
    api_url = os.getenv("GEBOT_API_URL", "https://ge-bot-1-techfiesta.vercel.app").rstrip("/")
    token = os.getenv("GEBOT_ROBOT_TOKEN", "").strip()
    api = None if args.no_upload else httpx.Client(base_url=api_url, headers={"Authorization": f"Bearer {token}"}, timeout=30.0) if token else None
    if not args.no_upload and api is None:
        LOG.warning("GEBOT_ROBOT_TOKEN is empty; scans will be saved locally and queued for upload.")

    model = EdgeLeafModel(model_dir)
    outbox = ScanOutbox(outbox_path)
    try:
        if args.once:
            scan_once(model, outbox, api, camera_index, capture_dir, sensor_port, sensor_baud, gps_port, gps_baud, gps_max_age)
            return 0
        pin = int(os.getenv("GEBOT_STOP_GPIO_BCM", "17"))
        active_high = env_bool("GEBOT_STOP_ACTIVE_HIGH", True)
        with DigitalInputDevice(pin, pull_up=not active_high) as stop_signal:
            LOG.info("Ready; waiting for stop trigger on BCM GPIO %d (%s-active).", pin, "high" if active_high else "low")
            was_active = False
            while not STOP:
                active = bool(stop_signal.value) if active_high else not bool(stop_signal.value)
                if active and not was_active:
                    scan_once(model, outbox, api, camera_index, capture_dir, sensor_port, sensor_baud, gps_port, gps_baud, gps_max_age)
                    time.sleep(cooldown)
                was_active = active
                if api is not None:
                    upload_pending(outbox, api)
                time.sleep(0.25)
    except Exception:
        LOG.exception("Pi scan agent stopped after an error.")
        return 1
    finally:
        outbox.close()
        if api is not None:
            api.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
