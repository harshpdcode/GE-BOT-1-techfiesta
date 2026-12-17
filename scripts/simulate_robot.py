"""Public-API Robot Simulator (posts via /api/robot/* with source=simulator). Never inserts fake DB rows directly."""

from __future__ import annotations

import argparse
import os
import random
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def pick_test_images(crop_id: str | None) -> list[Path]:
    raw_dir = ROOT / "ml" / "data" / "raw"
    candidates: list[Path] = []
    # Prefer PlantDoc test set or crop-specific held-out field images
    for p in (raw_dir / "plantdoc" / "test").rglob("*.jpg"):
        if not crop_id or crop_id.lower() in p.parent.name.lower() or (crop_id == "chilli" and "pepper" in p.parent.name.lower()) or (crop_id == "maize" and "corn" in p.parent.name.lower()):
            candidates.append(p)
    if not candidates:
        candidates = list(raw_dir.rglob("*.jpg"))[:25]
    return candidates


def run_simulation(api_base: str, robot_token: str, crop_id: str | None = None, inject_disease: bool = True) -> dict:
    headers = {"Authorization": f"Bearer {robot_token}"}
    with httpx.Client(base_url=api_base, headers=headers, timeout=20.0) as client:
        mission = client.get("/api/robot/mission")
        mission.raise_for_status()
        mdata = mission.json()
        points = mdata["points"]
        if not points:
            raise RuntimeError("No mission points available (ensure farm has drawn plots).")

        # Start patrol session
        sess = client.post(
            "/api/robot/sessions",
            json={"status": "running", "source": "simulator", "idempotency_key": f"sim_sess_{uuid.uuid4().hex[:8]}"},
        )
        sess.raise_for_status()
        session_id = sess.json()["id"]

        # Heartbeat
        client.post(
            "/api/robot/heartbeat",
            json={"battery_v": 12.6, "mode": "auto", "lat": points[0]["lat"], "lon": points[0]["lon"], "source": "simulator"},
        ).raise_for_status()

        # Generate plausible readings & telemetry along mission points
        rng = random.Random(42)
        now = datetime.now(timezone.utc)
        telemetry = []
        readings = []
        battery = 12.6
        for idx, pt in enumerate(points):
            battery = round(max(11.1, battery - 0.08), 2)
            ts = now.isoformat()
            telemetry.append({
                "ts": ts,
                "lat": pt["lat"],
                "lon": pt["lon"],
                "heading": float((idx * 45) % 360),
                "speed": 0.5,
                "battery_v": battery,
                "mode": "auto",
                "gps_quality": 2.4,
                "idempotency_key": f"sim_tel_{session_id}_{idx}",
            })
            # Stress soil in one corner cell (~raw 3450 -> red/dry) if multiple points exist
            raw_moist = 3450.0 if (inject_disease and idx == 0) else float(rng.randint(1650, 2350))
            readings.append({
                "ts": ts,
                "lat": pt["lat"],
                "lon": pt["lon"],
                "soil_moisture_raw": raw_moist,
                "air_temp_c": round(27.5 + rng.uniform(-1.5, 2.5), 1),
                "humidity_pct": round(68.0 + rng.uniform(-6.0, 14.0), 1),
                "idempotency_key": f"sim_rd_{session_id}_{idx}",
            })

        client.post("/api/robot/telemetry/batch", json={"session_id": session_id, "source": "simulator", "points": telemetry}).raise_for_status()
        client.post("/api/robot/readings/batch", json={"session_id": session_id, "source": "simulator", "readings": readings}).raise_for_status()

        # Upload sample leaf scan images on first 2 inspection points
        scans_posted = []
        imgs = pick_test_images(crop_id or points[0].get("crop_id"))
        for idx, pt in enumerate(points[:2]):
            if not imgs:
                break
            img_path = imgs[idx % len(imgs)]
            with open(img_path, "rb") as f:
                resp = client.post(
                    "/api/robot/scans",
                    data={
                        "lat": str(pt["lat"]),
                        "lon": str(pt["lon"]),
                        "session_id": session_id,
                        "source": "simulator",
                        "idempotency_key": f"sim_scn_{session_id}_{idx}",
                    },
                    files={"image": (img_path.name, f, "image/jpeg")},
                )
                resp.raise_for_status()
                scans_posted.append(resp.json())

        # Complete session
        client.patch(
            f"/api/robot/sessions/{session_id}",
            json={"status": "completed", "distance_m": round(len(points) * 18.5, 1), "cells_covered": len(points)},
        ).raise_for_status()

        return {"session_id": session_id, "points": len(points), "scans": scans_posted, "source": "simulator"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate a GE-BOT-1 patrol through the public robot API.")
    parser.add_argument("--api", default=os.getenv("GEBOT_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--token", required=True, help="Bearer token of a registered robot")
    parser.add_argument("--crop", default=None)
    args = parser.parse_args()
    out = run_simulation(args.api, args.token, crop_id=args.crop)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
