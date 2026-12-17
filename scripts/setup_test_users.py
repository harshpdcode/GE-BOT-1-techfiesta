"""Create realistic test accounts & populated multi-user farm data for manual QA/demo.

Usage:
  python -m scripts.setup_test_users
  python -m scripts.setup_test_users --farmer-pass <PASS> --admin-pass <PASS>

Security rule: No default/hardcoded passwords live in git. When flags are omitted,
secure random passwords are generated at runtime and printed once to stdout.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from apps.api.database import Base, SessionLocal, configure_database, get_engine  # noqa: E402
from apps.api.main import app, init_app_state  # noqa: E402
from apps.api.models import Escalation, OrganicProduct, Robot, Scan, User  # noqa: E402
from apps.api.services.auth_service import hash_password, hash_token  # noqa: E402


def _rect(lon: float, lat: float, dl: float = 0.0012, da: float = 0.0010) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [[[lon, lat], [lon + dl, lat], [lon + dl, lat + da], [lon, lat + da], [lon, lat]]],
    }


def _gen_pass() -> str:
    return "Gebot!" + secrets.token_urlsafe(8)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create populated test users for GE-BOT-1.")
    parser.add_argument("--admin-pass", default=None, help="Password for test admin (min 8 chars)")
    parser.add_argument("--farmer-pass", default=None, help="Password for test farmers (min 8 chars)")
    parser.add_argument("--db-url", default=None, help="Optional database URL override")
    args = parser.parse_args()

    if args.db_url:
        os.environ["DATABASE_URL"] = args.db_url
        configure_database(args.db_url)

    admin_pw = args.admin_pass or _gen_pass()
    farmer_pw = args.farmer_pass or _gen_pass()
    if len(admin_pw) < 8 or len(farmer_pw) < 8:
        raise ValueError("Passwords must be at least 8 characters.")

    Base.metadata.create_all(bind=get_engine())
    init_app_state()

    client = TestClient(app)

    def ensure_user(phone: str, name: str, email: str, role: str, lang: str, state: str, district: str, taluka: str, village: str) -> User:
        with SessionLocal() as db:
            u = db.query(User).filter(User.phone == phone).first()
            if not u:
                u = User(
                    id=f"usr_{phone[-4:]}_{secrets.token_hex(3)}",
                    name=name,
                    phone=phone,
                    email=email,
                    password_hash=hash_password(admin_pw if role == "admin" else farmer_pw),
                    role=role,
                    is_agronomist=(role == "admin"),
                    is_active=True,
                    language=lang,
                    state=state,
                    district=district,
                    taluka=taluka,
                    village=village,
                    onboarding_status="completed",
                    consents_json=json.dumps({"data_use": True, "photo_use": True, "exif_location": True}),
                )
                db.add(u)
                db.commit()
                db.refresh(u)
            else:
                u.password_hash = hash_password(admin_pw if role == "admin" else farmer_pw)
                u.is_active = True
                u.onboarding_status = "completed"
                db.commit()
                db.refresh(u)
            return u

    def login_client(identifier: str, pw: str) -> TestClient:
        c = TestClient(app)
        resp = c.post("/api/auth/login", json={"identifier": identifier, "password": pw})
        assert resp.status_code == 200, resp.text
        csrf = resp.json()["csrf_token"]
        c.headers.update({"X-CSRF-Token": csrf})
        return c

    admin_user = ensure_user(
        "9900000001", "Dr. Aarav Kulkarni (Admin)", "admin@gebot1.local", "admin", "en",
        "Maharashtra", "Pune", "Haveli", "Uruli Kanchan"
    )
    gu_farmer = ensure_user(
        "9800000001", "Rameshbhai Patel", "ramesh.patel@farmer.local", "farmer", "gu",
        "Gujarat", "Anand", "Anand", "Karamsad"
    )
    mh_farmer = ensure_user(
        "9800000002", "Sunita Deshmukh", "sunita.deshmukh@farmer.local", "farmer", "mr",
        "Maharashtra", "Pune", "Haveli", "Uruli Kanchan"
    )

    # Setup Gujarat Farm + 2 Plots + SHC + Rotation + Fertilizer + Robot Patrol
    gu_client = login_client("9800000001", farmer_pw)
    gu_farms = gu_client.get("/api/farms").json().get("farms", [])
    if not gu_farms:
        f_res = gu_client.post(
            "/api/farms",
            json={
                "name": "Patel Krishi Farm (Anand)",
                "state": "Gujarat",
                "district": "Anand",
                "taluka": "Anand",
                "village": "Karamsad",
                "boundary_geojson": _rect(72.898, 22.548, 0.0020, 0.0014),
                "land_type": "irrigated",
                "water_source": "borewell",
                "irrigation_method": "drip",
                "soil_type": "alluvial",
                "practice": "organic",
            },
        )
        assert f_res.status_code == 201, f_res.text
        gu_farm_id = f_res.json()["id"]

        p1 = gu_client.post(
            f"/api/farms/{gu_farm_id}/plots",
            json={
                "name": "East Plot (Wheat)",
                "crop_id": "wheat",
                "variety": "GW 496",
                "sowing_date": (date.today() - timedelta(days=62)).isoformat(),
                "previous_crop_id": "groundnut",
                "geometry_geojson": _rect(72.8981, 22.5481, 0.0009, 0.0012),
                "cell_size_m": 20,
            },
        )
        p2 = gu_client.post(
            f"/api/farms/{gu_farm_id}/plots",
            json={
                "name": "West Plot (Tomato)",
                "crop_id": "tomato",
                "variety": "Arka Rakshak",
                "sowing_date": (date.today() - timedelta(days=48)).isoformat(),
                "previous_crop_id": "moong",
                "geometry_geojson": _rect(72.8991, 22.5481, 0.0008, 0.0012),
                "cell_size_m": 20,
            },
        )
        p1_id = p1.json()["id"]
        p2_id = p2.json()["id"]

        # Add SHC Soil Tests
        gu_client.post(
            f"/api/plots/{p1_id}/soil-tests",
            json={"source": "soil_health_card", "sample_date": (date.today() - timedelta(days=120)).isoformat(),
                  "n_kg_ha": 235, "p_kg_ha": 12.5, "k_kg_ha": 205, "oc_pct": 0.46, "ph": 7.3, "ec_dsm": 0.52, "s": 12, "zn": 0.7},
        )
        gu_client.post(
            f"/api/plots/{p2_id}/soil-tests",
            json={"source": "soil_health_card", "sample_date": (date.today() - timedelta(days=90)).isoformat(),
                  "n_kg_ha": 310, "p_kg_ha": 19.0, "k_kg_ha": 245, "oc_pct": 0.62, "ph": 6.8, "ec_dsm": 0.45, "s": 14, "zn": 0.9},
        )
        # Save Next Crop + Fertilizer Plans
        gu_client.post(f"/api/plots/{p1_id}/next-crop", json={"target_season": "Kharif", "language": "gu"})
        gu_client.post(f"/api/plots/{p1_id}/fertilizer-plan", json={"source_type": "animal_waste", "stage": "basal", "organic_share_pct": 100, "language": "gu"})
        gu_client.post(f"/api/plots/{p2_id}/fertilizer-plan", json={"source_type": "animal_waste", "stage": "basal", "organic_share_pct": 100, "language": "gu"})

        bot_token = "gebot_test_anand_" + secrets.token_hex(8)
        with SessionLocal() as db:
            bot = Robot(
                id="bot_anand_01",
                name="GE-BOT-1 Anand Alpha",
                serial="GEBOT-GJ-001",
                owner_user_id=gu_farmer.id,
                farm_id=gu_farm_id,
                token_hash=hash_token(bot_token),
                firmware="v2.4.1",
                last_seen_at=datetime.now(timezone.utc),
                status="online",
            )
            db.add(bot)
            db.commit()

        # Run a realistic patrol via the public /api/robot/* API
        r_hdrs = {"Authorization": f"Bearer {bot_token}"}
        r_client = TestClient(app)
        m_resp = r_client.get("/api/robot/mission", headers=r_hdrs)
        pts = m_resp.json().get("points", []) if m_resp.status_code == 200 else []
        if pts:
            sess_resp = r_client.post(
                "/api/robot/sessions",
                headers=r_hdrs,
                json={"status": "running", "source": "simulator", "idempotency_key": "setup_sim_sess_1"},
            )
            sess_id = sess_resp.json()["id"]
            now_iso = datetime.now(timezone.utc).isoformat()
            hb = r_client.post(
                "/api/robot/heartbeat",
                headers=r_hdrs,
                json={"battery_v": 12.4, "mode": "auto", "lat": pts[0]["lat"], "lon": pts[0]["lon"], "firmware": "v2.4.1", "source": "simulator"},
            )
            assert hb.status_code == 200, hb.text
            tb = r_client.post(
                "/api/robot/telemetry/batch",
                headers=r_hdrs,
                json={
                    "session_id": sess_id,
                    "source": "simulator",
                    "points": [
                        {
                            "ts": now_iso,
                            "lat": pt["lat"],
                            "lon": pt["lon"],
                            "heading": 90.0,
                            "speed": 0.45,
                            "battery_v": round(12.4 - idx * 0.05, 2),
                            "mode": "auto",
                            "gps_quality": 4.0,
                            "idempotency_key": f"setup_tel_{idx}",
                        }
                        for idx, pt in enumerate(pts[:6])
                    ],
                },
            )
            assert tb.status_code == 200, tb.text
            rb = r_client.post(
                "/api/robot/readings/batch",
                headers=r_hdrs,
                json={
                    "session_id": sess_id,
                    "source": "simulator",
                    "readings": [
                        {
                            "ts": now_iso,
                            "lat": pt["lat"],
                            "lon": pt["lon"],
                            "soil_moisture_raw": 520.0 if idx % 2 == 0 else 440.0,
                            "air_temp_c": 27.5,
                            "humidity_pct": 62.0,
                            "idempotency_key": f"setup_rd_{idx}",
                        }
                        for idx, pt in enumerate(pts[:6])
                    ],
                },
            )
            assert rb.status_code == 200, rb.text
            sample_img = next((ROOT / "ml").rglob("*.jpg"), None)
            if sample_img:
                with sample_img.open("rb") as f_img:
                    sc_r = r_client.post(
                        "/api/robot/scans",
                        headers=r_hdrs,
                        data={"session_id": sess_id, "lat": str(pts[0]["lat"]), "lon": str(pts[0]["lon"]), "ts": now_iso, "source": "simulator", "bypass_quality_gate": "true"},
                        files={"image": (sample_img.name, f_img, "image/jpeg")},
                    )
                    assert sc_r.status_code == 200, sc_r.text
            ptch = r_client.patch(
                f"/api/robot/sessions/{sess_id}",
                headers=r_hdrs,
                json={"status": "completed", "distance_m": 185.0, "cells_covered": min(len(pts), 6)},
            )
            assert ptch.status_code == 200, ptch.text

    # Setup Maharashtra Farm + 2 Plots + SHC + Service Request + Phone Scan
    mh_client = login_client("9800000002", farmer_pw)
    mh_farms = mh_client.get("/api/farms").json().get("farms", [])
    if not mh_farms:
        f_res = mh_client.post(
            "/api/farms",
            json={
                "name": "Deshmukh Bagh (Uruli Kanchan)",
                "state": "Maharashtra",
                "district": "Pune",
                "taluka": "Haveli",
                "village": "Uruli Kanchan",
                "boundary_geojson": _rect(74.125, 18.492, 0.0020, 0.0014),
                "land_type": "irrigated",
                "water_source": "canal",
                "irrigation_method": "drip",
                "soil_type": "black_cotton",
                "practice": "mixed",
            },
        )
        assert f_res.status_code == 201, f_res.text
        mh_farm_id = f_res.json()["id"]
        p1 = mh_client.post(
            f"/api/farms/{mh_farm_id}/plots",
            json={
                "name": "Plot A (Grapes)",
                "crop_id": "grape",
                "variety": "Thompson Seedless",
                "sowing_date": (date.today() - timedelta(days=95)).isoformat(),
                "previous_crop_id": "onion",
                "geometry_geojson": _rect(74.1251, 18.4921, 0.0009, 0.0012),
                "cell_size_m": 20,
            },
        )
        p2 = mh_client.post(
            f"/api/farms/{mh_farm_id}/plots",
            json={
                "name": "Plot B (Tomato)",
                "crop_id": "tomato",
                "variety": "Abhinav",
                "sowing_date": (date.today() - timedelta(days=40)).isoformat(),
                "previous_crop_id": "soybean",
                "geometry_geojson": _rect(74.1261, 18.4921, 0.0008, 0.0012),
                "cell_size_m": 20,
            },
        )
        p2_id = p2.json()["id"]
        mh_client.post(
            f"/api/plots/{p2_id}/soil-tests",
            json={"source": "soil_health_card", "sample_date": (date.today() - timedelta(days=180)).isoformat(),
                  "n_kg_ha": 290, "p_kg_ha": 16.5, "k_kg_ha": 270, "oc_pct": 0.58, "ph": 6.7, "ec_dsm": 0.39},
        )
        mh_client.post("/api/service-requests", json={"farm_id": mh_farm_id, "request_type": "robot_visit", "notes": "Weekly patrol request for grape canopy"})
        mh_client.post(f"/api/plots/{p2_id}/next-crop", json={"target_season": "Kharif", "language": "mr"})
        mh_client.post(f"/api/plots/{p2_id}/fertilizer-plan", json={"source_type": "crop_waste", "stage": "vegetative", "organic_share_pct": 75, "language": "mr"})

    print("\n=== GE-BOT-1 TEST ACCOUNTS READY ===")
    print(f"Admin   : phone=9900000001  email=admin@gebot1.local   password={admin_pw}")
    print(f"Farmer 1: phone=9800000001 (Gujarati, Anand Farm + Paired Robot) password={farmer_pw}")
    print(f"Farmer 2: phone=9800000002 (Marathi, Pune Farm + Visit Req)      password={farmer_pw}")
    print("====================================\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
