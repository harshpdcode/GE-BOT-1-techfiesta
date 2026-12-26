#!/usr/bin/env python3
"""Forward GE-BOT-1 Pi/ESP32 sensor data to the live FastAPI robot API.

ESP32 sends one JSON object per line over USB serial. GPS and flight status
are read from the APM MAVLink stream. Failed uploads are kept in a local
SQLite outbox and retried after internet/API recovery.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import serial
from pymavlink import mavutil

LOG = logging.getLogger("gebot-pi-agent")
API_URL = os.getenv("GEBOT_API_URL", "https://ge-bot-1-techfiesta.vercel.app").rstrip("/")
ROBOT_TOKEN = os.getenv("GEBOT_ROBOT_TOKEN", "").strip()
SENSOR_PORT = os.getenv("GEBOT_SENSOR_SERIAL", "/dev/ttyUSB0")
SENSOR_BAUD = int(os.getenv("GEBOT_SENSOR_BAUD", "115200"))
MAVLINK_PORT = os.getenv("GEBOT_MAVLINK_PORT", "/dev/serial0")
MAVLINK_BAUD = int(os.getenv("GEBOT_MAVLINK_BAUD", "57600"))
OUTBOX_PATH = Path(os.getenv("GEBOT_OUTBOX_PATH", str(Path.home() / ".local/share/gebot/outbox.sqlite3")))
HEARTBEAT_SECONDS = max(2.0, float(os.getenv("GEBOT_HEARTBEAT_SECONDS", "5")))
RUNNING = True


def stop_agent(_signum: int, _frame: Any) -> None:
    global RUNNING
    RUNNING = False


class Outbox:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS pending (id TEXT PRIMARY KEY, endpoint TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL)")
        self.db.commit()

    def enqueue(self, endpoint: str, payload: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT OR IGNORE INTO pending (id, endpoint, payload, created_at) VALUES (?, ?, ?, ?)",
            (payload.get("idempotency_key") or uuid.uuid4().hex, endpoint, json.dumps(payload, separators=(",", ":")), datetime.now(timezone.utc).isoformat()),
        )
        self.db.commit()

    def flush(self, client: httpx.Client) -> int:
        rows = self.db.execute("SELECT id, endpoint, payload FROM pending ORDER BY created_at LIMIT 40").fetchall()
        sent = 0
        for row_id, endpoint, payload in rows:
            try:
                response = client.post(endpoint, json=json.loads(payload))
                response.raise_for_status()
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                LOG.warning("Upload pending (%s): %s", endpoint, exc)
                break
            self.db.execute("DELETE FROM pending WHERE id = ?", (row_id,))
            self.db.commit()
            sent += 1
        return sent

    def close(self) -> None:
        self.db.close()


def valid_sensor_record(record: dict[str, Any]) -> bool:
    return any(record.get(key) is not None for key in ("soil_moisture_raw", "air_temp_c", "humidity_pct", "battery_v"))


def main() -> int:
    if not ROBOT_TOKEN:
        LOG.error("Set GEBOT_ROBOT_TOKEN to the one-time device token issued in the admin panel.")
        return 2

    logging.basicConfig(level=os.getenv("GEBOT_LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, stop_agent)
    signal.signal(signal.SIGINT, stop_agent)
    OUTBOX_PATH.parent.mkdir(parents=True, exist_ok=True)

    headers = {"Authorization": f"Bearer {ROBOT_TOKEN}", "Accept": "application/json"}
    outbox = Outbox(OUTBOX_PATH)
    last_position: dict[str, Any] = {}
    last_battery: float | None = None
    last_mode = "unknown"
    last_heartbeat = 0.0

    try:
        LOG.info("Connecting to APM MAVLink at %s", MAVLINK_PORT)
        autopilot = mavutil.mavlink_connection(MAVLINK_PORT, baud=MAVLINK_BAUD, autoreconnect=True)
        autopilot.wait_heartbeat(timeout=30)
        LOG.info("APM heartbeat received; opening ESP32 serial at %s", SENSOR_PORT)
        sensor_serial = serial.Serial(SENSOR_PORT, SENSOR_BAUD, timeout=1)

        with httpx.Client(base_url=API_URL, headers=headers, timeout=12.0) as client:
            LOG.info("Live API uplink ready at %s; local retry queue: %s", API_URL, OUTBOX_PATH)
            while RUNNING:
                mav_message = autopilot.recv_match(blocking=False)
                while mav_message is not None:
                    if mav_message.get_type() == "GLOBAL_POSITION_INT":
                        last_position = {
                            "lat": mav_message.lat / 10_000_000.0,
                            "lon": mav_message.lon / 10_000_000.0,
                            "heading": (mav_message.hdg / 100.0) if mav_message.hdg != 65535 else None,
                            "speed": ((mav_message.vx ** 2 + mav_message.vy ** 2) ** 0.5) / 100.0,
                        }
                    elif mav_message.get_type() == "SYS_STATUS" and mav_message.voltage_battery not in (0, 65535):
                        last_battery = mav_message.voltage_battery / 1000.0
                    elif mav_message.get_type() == "HEARTBEAT":
                        last_mode = autopilot.flightmode or "unknown"
                    mav_message = autopilot.recv_match(blocking=False)

                raw_line = sensor_serial.readline()
                if raw_line:
                    try:
                        sensor = json.loads(raw_line.decode("utf-8").strip())
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        LOG.warning("Ignored invalid ESP32 JSON line")
                        continue
                    if not isinstance(sensor, dict) or not valid_sensor_record(sensor):
                        LOG.warning("Ignored ESP32 record with no supported sensor values")
                        continue

                    now = datetime.now(timezone.utc).isoformat()
                    battery_v = sensor.get("battery_v") or last_battery
                    mode = str(sensor.get("mode") or last_mode or "unknown")
                    if battery_v is not None and time.monotonic() - last_heartbeat >= HEARTBEAT_SECONDS:
                        heartbeat = {"battery_v": float(battery_v), "mode": mode}
                        if "lat" in last_position and "lon" in last_position:
                            heartbeat.update({"lat": last_position["lat"], "lon": last_position["lon"]})
                        outbox.enqueue("/api/robot/heartbeat", heartbeat)
                        last_heartbeat = time.monotonic()

                    if "lat" in last_position and "lon" in last_position:
                        record_id = str(sensor.get("idempotency_key") or f"pi-{uuid.uuid4().hex}")
                        point = {
                            "ts": str(sensor.get("ts") or now),
                            "lat": last_position["lat"],
                            "lon": last_position["lon"],
                            "heading": last_position.get("heading"),
                            "speed": last_position.get("speed"),
                            "battery_v": float(battery_v) if battery_v is not None else None,
                            "mode": mode,
                            "idempotency_key": f"{record_id}-gps",
                        }
                        outbox.enqueue("/api/robot/telemetry/batch", {"source": "robot", "points": [point]})
                        reading = {key: sensor.get(key) for key in ("soil_moisture_raw", "air_temp_c", "humidity_pct")}
                        reading.update({"ts": str(sensor.get("ts") or now), "lat": last_position["lat"], "lon": last_position["lon"], "idempotency_key": f"{record_id}-reading"})
                        if any(reading.get(key) is not None for key in ("soil_moisture_raw", "air_temp_c", "humidity_pct")):
                            outbox.enqueue("/api/robot/readings/batch", {"source": "robot", "readings": [reading]})
                    else:
                        LOG.warning("Sensor record held until APM GPS fix is available")

                outbox.flush(client)
    except (OSError, serial.SerialException, httpx.HTTPError) as exc:
        LOG.exception("Robot uplink stopped: %s", exc)
        return 1
    finally:
        outbox.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
