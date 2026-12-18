"""Tests for GIS geodesic geometry, Robot API, Simulator, Zone Engine, Rotation, Fertilizer, and PDF Reports."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from shapely.geometry import Polygon

from apps.api.cli import main as cli_main
from apps.api.database import SessionLocal, configure_database
from apps.api.main import app, init_app_state
from apps.api.models import Farm, Plot, PlotCell, Scan
from apps.api.services.fertilizer_engine import compute_fertilizer_plan, format_inr
from apps.api.services.geo_service import generate_plot_cells, geodesic_metrics, split_polygon_by_line, split_polygon_grid, validate_plot_inside_farm
from apps.api.services.rotation_engine import recommend_next_crop
from apps.api.services.zone_engine import compute_cell_status
from apps.api.utils.auth import rate_limiter
from scripts.simulate_robot import run_simulation


def _setup(tmp_path: Path, name: str = "full.db") -> Path:
    db_path = tmp_path / name
    configure_database(f"sqlite:///{db_path.as_posix()}")
    rate_limiter.reset()
    init_app_state()
    return db_path


def test_geometry_geodesic_area_split_and_cells():
    # ~100m x 100m square near Pune (18.52N, 73.85E) -> ~10,000 sq m (within 0.5%)
    dlat = 100.0 / 110687.0
    dlon = 100.0 / 105640.0
    poly = Polygon([(73.85, 18.52), (73.85 + dlon, 18.52), (73.85 + dlon, 18.52 + dlat), (73.85, 18.52 + dlat), (73.85, 18.52)])
    gm = geodesic_metrics(poly)
    assert 9900 <= gm["area_m2"] <= 10100

    parts = split_polygon_grid(poly, rows=1, cols=2)
    assert len(parts) == 2
    cut_parts = split_polygon_by_line(poly, [[73.85 + dlon / 2, 18.519], [73.85 + dlon / 2, 18.522]])
    assert len(cut_parts) == 2
    cells = generate_plot_cells("plt_test", parts[0], cell_size_m=10.0)
    assert 40 <= len(cells) <= 65

    farm = Polygon([(73.85, 18.52), (73.85 + dlon, 18.52), (73.85 + dlon, 18.52 + dlat), (73.85, 18.52 + dlat), (73.85, 18.52)])
    valid_part = Polygon([(73.85, 18.52), (73.85 + dlon / 2, 18.52), (73.85 + dlon / 2, 18.52 + dlat), (73.85, 18.52 + dlat), (73.85, 18.52)])
    validate_plot_inside_farm(valid_part, farm, [])
    validate_plot_inside_farm(farm, farm, [])  # Boundary may be selected as one plot.


def test_zone_engine_golden_cases(tmp_path: Path):
    _setup(tmp_path, "zone.db")
    db = SessionLocal()
    try:
        # Grey by default when no readings or scans exist (unknown is NEVER green)
        p = Plot(
            id="plt_z",
            farm_id="frm_z",
            user_id="usr_z",
            name="Z1",
            geometry_geojson='{"type":"Polygon","coordinates":[[[73.85,18.52],[73.851,18.52],[73.851,18.521],[73.85,18.521],[73.85,18.52]]]}',
            area_m2=10000,
            perimeter_m=400,
            centroid_lat=18.5205,
            centroid_lon=73.8505,
            crop_id="tomato",
        )
        c = PlotCell(
            id="cell_z",
            plot_id="plt_z",
            row=0,
            col=0,
            geometry_geojson=p.geometry_geojson,
            centroid_lat=18.5205,
            centroid_lon=73.8505,
        )
        db.add(p)
        db.add(c)
        db.commit()

        cs_grey = compute_cell_status(db, c, plot=p)
        assert cs_grey.status == "grey"

        # Low-confidence disease finding MUST be yellow (never red by itself!)
        sc_low = Scan(
            id="scn_low",
            plot_id="plt_z",
            cell_id="cell_z",
            user_id="usr_z",
            decision_state="possible",
            top_threat_id="tomato_early_blight",
            severity_json=json.dumps({"bucket": "moderate", "lesion_pct": 15.0}),
            risk_json=json.dumps({"image_evidence": 0.62}),
            source="robot",
            created_at=datetime.now(timezone.utc),
        )
        db.add(sc_low)
        db.commit()
        cs_yellow = compute_cell_status(db, c, plot=p)
        assert cs_yellow.status == "yellow"

        # High-confidence + moderate/severe lesion -> red
        sc_red = Scan(
            id="scn_red",
            plot_id="plt_z",
            cell_id="cell_z",
            user_id="usr_z",
            decision_state="likely",
            top_threat_id="tomato_early_blight",
            severity_json=json.dumps({"bucket": "high", "lesion_pct": 32.0}),
            risk_json=json.dumps({"image_evidence": 0.91}),
            source="robot",
            created_at=datetime.now(timezone.utc) + timedelta(seconds=5),
        )
        db.add(sc_red)
        db.commit()
        cs_red = compute_cell_status(db, c, plot=p, as_of=datetime.now(timezone.utc) + timedelta(minutes=1))
        assert cs_red.status == "red"

        # Healthy scan + healthy moisture -> green
        from apps.api.models import SensorReading
        db.add(
            Scan(
                id="scn_green",
                plot_id="plt_z",
                cell_id="cell_z",
                user_id="usr_z",
                decision_state="healthy",
                severity_json=json.dumps({"bucket": "none", "lesion_pct": 0.0}),
                risk_json=json.dumps({"image_evidence": 0.95}),
                source="robot",
                created_at=datetime.now(timezone.utc) + timedelta(minutes=2),
            )
        )
        db.add(
            SensorReading(
                id="rd_green",
                farm_id="frm_z",
                plot_id="plt_z",
                cell_id="cell_z",
                ts=datetime.now(timezone.utc) + timedelta(minutes=2),
                lat=18.5205,
                lon=73.8505,
                soil_moisture_raw=1900.0,
                air_temp_c=25.0,
                humidity_pct=65.0,
                source="measured_by_robot",
            )
        )
        db.commit()
        cs_green = compute_cell_status(db, c, plot=p, as_of=datetime.now(timezone.utc) + timedelta(minutes=3))
        assert cs_green.status == "green"

        # Freshness decay (>14d old) returns grey
        cs_stale = compute_cell_status(db, c, plot=p, as_of=datetime.now(timezone.utc) + timedelta(days=20))
        assert cs_stale.status == "grey"
    finally:
        db.close()


def test_rotation_and_fertilizer_golden_cases():
    # Rotation required test: Wheat in Gujarat -> Kharif: bajra vs moong/groundnut N-credit trade-off
    rot = recommend_next_crop(
        state="Gujarat",
        target_season="Kharif",
        current_or_last_crop_id="wheat",
        irrigation_method="drip",
        land_type="irrigated",
        ph=7.2,
        ec_dsm=0.8,
        n_class="low",
    )
    ranked_ids = [r["crop_id"] for r in rot["all_ranked"]]
    assert "moong" in ranked_ids and "groundnut" in ranked_ids and "bajra" in ranked_ids
    # Legumes (moong/groundnut) outrank cereal-after-cereal bajra when soil N is low after wheat
    assert ranked_ids.index("moong") < ranked_ids.index("bajra")
    bajra_rec = next(r for r in rot["all_ranked"] if r["crop_id"] == "bajra")
    assert any("Cereal-after-cereal" in w for w in bajra_rec["watch_out"])

    # Fertilizer golden check: 5 acres (~20234 m2) wheat, animal waste -> rate cap prevents 21.7 t/ha dumping!
    prods = [
        {"id": "p_vc", "name": "Go Earth Vermicompost Plus", "source_type": "animal_waste", "n_pct": 1.8, "p_pct": 1.5, "k_pct": 1.5, "c_n_ratio": 18.0, "max_practical_kg_ha": 5000.0, "bag_kg": 50.0, "price_per_bag": 400.0, "price_updated_at": "2026-12-17", "status": "team_provided_unverified", "active": True},
        {"id": "p_ash", "name": "Hardwood Bio-Potash Ash", "source_type": "crop_waste", "n_pct": 0.1, "p_pct": 1.6, "k_pct": 6.8, "c_n_ratio": 50.0, "max_practical_kg_ha": 1000.0, "bag_kg": 50.0, "price_per_bag": 250.0, "price_updated_at": "2026-12-17", "status": "team_provided_unverified", "active": True},
    ]
    plan = compute_fertilizer_plan(
        crop_id="tomato",
        area_m2=20234.3,
        source_type="animal_waste",
        stage="basal",
        organic_share_pct=100,
        products=prods,
        soil_classes={"n_kg_ha": "medium", "p_kg_ha": "low", "k_kg_ha": "medium"},
        rain_next_48h_mm=35.0,
    )
    assert plan["products"][0]["rate_kg_ha"] <= 5500.0  # bounded by 5 t/ha ICAR cap (whole-bag rounded)
    assert any(w["code"] == "heavy_rain_48h" for w in plan["warnings"])
    assert format_inr(591106) == "₹5,91,106"

    # Wood ash warning & exclusion when pH > 8.0
    plan_alk = compute_fertilizer_plan(
        crop_id="wheat",
        area_m2=10000.0,
        source_type="crop_waste",
        stage="basal",
        organic_share_pct=100,
        products=prods,
        ph=8.4,
    )
    assert any(w["code"] == "wood_ash_alkaline_saline" for w in plan_alk["warnings"])


def test_end_to_end_onboarding_map_robot_simulator_calc_admin_and_pdf(tmp_path: Path):
    _setup(tmp_path, "e2e.db")
    cli_main(["create-admin", "--name", "Admin One", "--phone", "9900000001", "--password", "SuperAdmin#1", "--agronomist"])

    with TestClient(app) as cf, TestClient(app) as cadm:
        # 1. Register farmer
        r_reg = cf.post(
            "/api/auth/register",
            json={
                "name": "Kisanben Patel",
                "phone": "9898000001",
                "password": "FarmerPass#1",
                "language": "gu",
                "consent_data_use": True,
                "consent_photo_use": True,
            },
        )
        assert r_reg.status_code == 201
        hdr = {"X-CSRF-Token": cf.cookies.get("gebot_csrf", "")}

        # 2. Onboarding steps 1..6 (Anand, Gujarat + boundary polygon)
        cf.put("/api/onboarding/step/1", headers=hdr, json={"name": "Kisanben Patel", "language": "gu", "village": "Vasad"}).raise_for_status()
        cf.put("/api/onboarding/step/2", headers=hdr, json={"state": "Gujarat", "district": "Anand", "taluka": "Anand", "village": "Vasad", "lat": 22.456, "lon": 73.062}).raise_for_status()
        cf.put("/api/onboarding/step/3", headers=hdr, json={"farm_name": "Vasad Green Farm", "declared_area": 2.0, "area_unit": "acre"}).raise_for_status()
        cf.put("/api/onboarding/step/4", headers=hdr, json={"current_crop_id": "tomato", "sowing_date": "2026-11-15", "previous_crop_id": "wheat", "has_soil_health_card": True, "n_kg_ha": 240, "p_kg_ha": 12, "k_kg_ha": 180, "ph": 7.1, "oc_pct": 0.45}).raise_for_status()
        cf.put(
            "/api/onboarding/step/5",
            headers=hdr,
            json={
                "boundary_geojson": {
                    "type": "Polygon",
                    "coordinates": [[[73.0615, 22.4555], [73.0625, 22.4555], [73.0625, 22.4565], [73.0615, 22.4565], [73.0615, 22.4555]]],
                },
                "default_plot_name": "Tomato Plot A",
            },
        ).raise_for_status()
        cf.put("/api/onboarding/step/6", headers=hdr, json={"mode": "request_visit"}).raise_for_status()

        dash = cf.get("/api/dashboard/farmer").json()
        assert dash["has_farm"] is True
        farm_id = dash["active_farm"]["id"]
        plot_id = dash["active_plot_id"]

        # 3. Admin logs in, registers a robot assigned to this farm, gets one-time bearer token
        cadm.post("/api/auth/login", json={"identifier": "9900000001", "password": "SuperAdmin#1"}).raise_for_status()
        ahdr = {"X-CSRF-Token": cadm.cookies.get("gebot_csrf", "")}
        r_rob = cadm.post("/api/admin/robots", headers=ahdr, json={"name": "GE-BOT-1 Unit 01", "serial": "GEB-2026-01", "farm_id": farm_id})
        assert r_rob.status_code == 201
        rob_token = r_rob.json()["one_time_token"]

        # 4. Run Robot Simulator via ASGI TestClient routes (using helper post calls matching simulate_robot)
        rob_hdr = {"Authorization": f"Bearer {rob_token}"}
        mission = cf.get("/api/robot/mission", headers=rob_hdr).json()
        assert len(mission["points"]) >= 1
        pt = mission["points"][0]

        # Reject out-of-geofence coordinate cleanly (422)
        r_geo_bad = cf.post("/api/robot/heartbeat", headers=rob_hdr, json={"battery_v": 12.5, "mode": "auto", "lat": 28.61, "lon": 77.20})
        assert r_geo_bad.status_code == 422

        # Reject out-of-range temperature (> 65C -> 422)
        r_rng_bad = cf.post(
            "/api/robot/readings/batch",
            headers=rob_hdr,
            json={"source": "simulator", "readings": [{"lat": pt["lat"], "lon": pt["lon"], "air_temp_c": 140.0}]},
        )
        assert r_rng_bad.status_code == 422

        # Post valid simulator session + readings with idempotency retry
        r_sess = cf.post("/api/robot/sessions", headers=rob_hdr, json={"status": "running", "source": "simulator", "idempotency_key": "k_sess_1"})
        assert r_sess.status_code == 201
        r_sess_dup = cf.post("/api/robot/sessions", headers=rob_hdr, json={"status": "running", "source": "simulator", "idempotency_key": "k_sess_1"})
        assert r_sess_dup.json()["idempotent_replay"] is True

        r_rd = cf.post(
            "/api/robot/readings/batch",
            headers=rob_hdr,
            json={"session_id": r_sess.json()["id"], "source": "simulator", "readings": [{"lat": pt["lat"], "lon": pt["lon"], "soil_moisture_raw": 3500, "air_temp_c": 26.2, "humidity_pct": 74.0, "idempotency_key": "k_rd_1"}]},
        )
        assert r_rd.status_code == 200 and r_rd.json()["inserted"] == 1

        # Cells show coloured status (dry_severe -> red)
        cells = cf.get(f"/api/plots/{plot_id}/cells").json()["cells"]
        assert any(c["status"] == "red" for c in cells)
        assert any(c["status"] == "grey" for c in cells)

        # 5. Create fertilizer plan & next-crop suggestion as farmer
        assert cf.post(f"/api/plots/{plot_id}/fertilizer-plan", headers=hdr, json={"source_type": "animal_waste", "organic_share_pct": 100}).status_code == 200
        assert cf.post(f"/api/plots/{plot_id}/next-crop", headers=hdr, json={"target_season": "Kharif", "language": "gu"}).status_code == 200

        # 6. Admin downloads Gujarati PDF report (Headless Chromium + embedded Noto Sans Gujarati)
        r_pdf = cadm.get(f"/api/admin/reports/farm/{farm_id}?language=gu")
        assert r_pdf.status_code == 200
        assert r_pdf.content.startswith(b"%PDF")

        # Farmer CANNOT open admin endpoints (403)
        assert cf.get("/api/admin/overview").status_code == 403
