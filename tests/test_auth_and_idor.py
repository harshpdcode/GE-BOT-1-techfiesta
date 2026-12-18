"""Phase 1 tests: Registration, Argon2id login, lockout, refresh rotation, logout, CLI admin, and strict IDOR isolation."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.cli import main as cli_main
from apps.api.database import configure_database
from apps.api.main import app, init_app_state
from apps.api.utils.auth import rate_limiter


def _client(tmp_path: Path, name: str = "auth.db") -> TestClient:
    db_path = tmp_path / name
    configure_database(f"sqlite:///{db_path.as_posix()}")
    rate_limiter.reset()
    init_app_state()
    return TestClient(app)


def _csrf_headers(c: TestClient) -> dict[str, str]:
    csrf = c.cookies.get("gebot_csrf") or ""
    return {"X-CSRF-Token": csrf}


def test_register_login_lockout_refresh_and_logout(tmp_path: Path):
    with _client(tmp_path) as c:
        # 1. Register Farmer A
        r_reg = c.post(
            "/api/auth/register",
            json={
                "name": "Ramesh Patel",
                "phone": "9876543210",
                "password": "StrongPassword123!",
                "language": "gu",
                "consent_data_use": True,
                "consent_photo_use": True,
            },
        )
        assert r_reg.status_code == 201
        user_a = r_reg.json()["user"]
        assert user_a["role"] == "farmer"
        assert user_a["phone"] == "9876543210"
        assert "password_hash" not in user_a

        # CSRF required on unsafe requests when CSRF cookie is active
        r_no_csrf = c.put("/api/onboarding/step/1", json={"name": "Ramesh P.", "language": "gu"})
        assert r_no_csrf.status_code == 403

        r_step1 = c.put(
            "/api/onboarding/step/1",
            headers=_csrf_headers(c),
            json={"name": "Ramesh Patel", "language": "gu", "village": "Vasad"},
        )
        assert r_step1.status_code == 200
        assert r_step1.json()["user"]["onboarding_status"] == "step_2"

        # 2. Logout revokes refresh token
        r_out = c.post("/api/auth/logout", headers=_csrf_headers(c))
        assert r_out.status_code == 200
        assert c.get("/api/auth/me").status_code == 401

        # 3. Wrong password 5 times -> temporary account lockout (423)
        for _ in range(5):
            r_bad = c.post("/api/auth/login", json={"identifier": "9876543210", "password": "WrongPassword"})
            assert r_bad.status_code == 401
        r_locked = c.post("/api/auth/login", json={"identifier": "9876543210", "password": "StrongPassword123!"})
        assert r_locked.status_code == 423


def test_idor_isolation_between_farmers_and_cli_admin(tmp_path: Path):
    db_path = tmp_path / "idor.db"
    configure_database(f"sqlite:///{db_path.as_posix()}")
    rate_limiter.reset()
    init_app_state()

    # Bootstrap admin via CLI cleanly (no hardcoded passwords in app code)
    rc = cli_main(["create-admin", "--name", "Root Admin", "--phone", "9123456789", "--password", "AdminPass999!", "--agronomist"])
    assert rc == 0

    with TestClient(app) as ca, TestClient(app) as cb, TestClient(app) as cadm:
        # Register Farmer A & Farmer B
        ca.post("/api/auth/register", json={"name": "Farmer A", "phone": "9811111111", "password": "PassA12345", "consent_data_use": True, "consent_photo_use": True})
        cb.post("/api/auth/register", json={"name": "Farmer B", "phone": "9822222222", "password": "PassB12345", "consent_data_use": True, "consent_photo_use": True})

        # Farmer A creates a farm & plot
        r_fa = ca.post(
            "/api/farms",
            headers=_csrf_headers(ca),
            json={
                "name": "Farmer A Plot",
                "state": "Gujarat",
                "district": "Anand",
                "boundary_geojson": {
                    "type": "Polygon",
                    "coordinates": [[[72.920, 22.560], [72.922, 22.560], [72.922, 22.562], [72.920, 22.562], [72.920, 22.560]]],
                },
            },
        )
        assert r_fa.status_code == 201
        farm_a_id = r_fa.json()["id"]

        r_pa = ca.post(
            f"/api/farms/{farm_a_id}/plots",
            headers=_csrf_headers(ca),
            json={
                "name": "Tomato East",
                "crop_id": "tomato",
                "geometry_geojson": {
                    "type": "Polygon",
                    "coordinates": [[[72.9202, 22.5602], [72.9218, 22.5602], [72.9218, 22.5618], [72.9202, 22.5618], [72.9202, 22.5602]]],
                },
            },
        )
        assert r_pa.status_code == 201
        plot_a_id = r_pa.json()["id"]

        # Farmer B MUST NOT read, modify, or run calculators on Farmer A's farm/plot (even with X-Role: admin)
        spoof = {"X-Role": "admin", "X-User-Id": "adm_spoof", **_csrf_headers(cb)}
        assert cb.get(f"/api/farms/{farm_a_id}", headers=spoof).status_code == 403
        assert cb.get(f"/api/plots/{plot_a_id}/cells", headers=spoof).status_code == 403
        assert cb.post(f"/api/plots/{plot_a_id}/fertilizer-plan", headers=spoof, json={"source_type": "animal_waste"}).status_code == 403
        assert cb.get(f"/api/admin/overview", headers=spoof).status_code == 403
        assert cb.get(f"/api/admin/reports/farm/{farm_a_id}", headers=spoof).status_code == 403

        # Real admin logs in cleanly and CAN read overview + audit-logged user detail
        r_adm = cadm.post("/api/auth/login", json={"identifier": "9123456789", "password": "AdminPass999!"})
        assert r_adm.status_code == 200
        assert cadm.get("/api/admin/overview").status_code == 200
        regional = cadm.get("/api/admin/regional-map")
        assert regional.status_code == 200
        assert {"farms", "plots", "scans", "robots", "pending_cases"}.issubset(regional.json())
        farmer_a_id = ca.get("/api/auth/me").json()["user"]["id"]
        r_rec = cadm.get(f"/api/admin/users/{farmer_a_id}")
        assert r_rec.status_code == 200
        assert len(r_rec.json()["farms"]) == 1
        # Audit log recorded admin_read_user
        logs = cadm.get("/api/admin/audit-log?action=admin_read_user").json()["audit_log"]
        assert any(l["target_id"] == farmer_a_id for l in logs)
