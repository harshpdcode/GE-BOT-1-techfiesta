"""Phase 2 FastAPI decision logic, Gemini numeric guard, RBAC, EXIF, and KB verification tests."""

from __future__ import annotations

import io
import json
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from apps.api.config import get_settings
from apps.api.database import Base, SessionLocal, configure_database, get_engine
from apps.api.main import app, init_app_state
from apps.api.services.decision_engine import make_decision
from apps.api.services.gemini_service import check_numeric_consistency, get_gemini_service
from apps.api.services.knowledge_service import get_knowledge_store
from apps.api.services.weather_service import compute_indo_blightcast_p_days
from apps.api.utils.auth import ACCESS_COOKIE_NAME, rate_limiter
import jwt


def _make_jpeg_bytes(sharp_leaf: bool = True, with_exif: bool = False) -> bytes:
    arr = np.zeros((256, 256, 3), dtype=np.uint8)
    if sharp_leaf:
        # High-contrast green checkerboard texture so Laplacian blur & green coverage pass
        arr[20:236, 20:236] = (45, 175, 45)
        arr[20:236:10, 20:236] = (30, 140, 35)
    else:
        arr[:, :] = (12, 12, 12)
    im = Image.fromarray(arr, mode="RGB")
    buf = io.BytesIO()
    if with_exif:
        exif = im.getexif()
        exif[0x010F] = "DemoPhoneMaker"  # Make tag
        im.save(buf, format="JPEG", quality=92, exif=exif.tobytes())
    else:
        im.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_ge-bot-1.db"
    configure_database(f"sqlite:///{db_path.as_posix()}")
    rate_limiter.reset()
    init_app_state()
    with TestClient(app) as c:
        yield c


def test_health_metrics_and_evidence_endpoints(client: TestClient):
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    h = r_health.json()
    assert h["status"] == "ok"
    assert h["model"]["loaded"] is True
    assert h["weather_attribution"] == "Weather data by Open-Meteo.com"

    from apps.api.models import User
    db = SessionLocal()
    try:
        db.query(User).filter(User.id == "expert_kvk_pune").update({"is_active": True})
        db.commit()
    finally:
        db.close()
    admin_cookies = _auth_cookies("expert_kvk_pune", "admin", is_agronomist=True)
    assert client.get("/api/metrics").status_code == 401
    r_metrics = client.get("/api/metrics", cookies=admin_cookies)
    assert r_metrics.status_code == 200
    m = r_metrics.json()
    assert "lab_test" in m and "field_test" in m

    assert client.get("/api/evidence").status_code == 401
    r_ev = client.get("/api/evidence", cookies=admin_cookies)
    assert r_ev.status_code == 200
    ev = r_ev.json()
    assert len(ev["limitations"]) >= 4
    assert ev["knowledge_verification"]["failed"] == 0


def test_unverified_interventions_never_returned(client: TestClient):
    # cumin_alternaria_blight has 1 UNVERIFIED row (Jeera fermented buttermilk) in knowledge/interventions.csv
    r = client.get("/api/knowledge/threat/cumin_alternaria_blight")
    assert r.status_code == 200
    data = r.json()
    for iv in data["interventions"]:
        assert iv["status"] == "verified"
        assert iv["source_url"].startswith("http")
    assert data["kcc_helpline"]["toll_free_number"] == "1800-180-1551"


def test_numeric_guard_rejects_mismatched_dose_and_falls_back():
    source_record = {
        "threat_id": "tomato_early_blight",
        "crop_id": "tomato",
        "active_ingredient_or_practice": "Azoxystrobin",
        "formulation": "23% SC",
        "dose": "500 ml/ha (1 ml/L)",
        "water_volume": "500 L/ha",
        "waiting_period_days": "3",
        "application_notes": "Foliar spray at early symptom appearance",
        "safety_notes": "Wear gloves and mask",
    }
    ok_true, _ = check_numeric_consistency(
        "Spray Azoxystrobin 23% SC at 500 ml/ha (1 ml/L) in 500 L/ha water and wait 3 days before harvest.",
        source_record,
    )
    assert ok_true is True

    # Altered numbers (e.g. hallucinated 900 ml/ha or 1 day instead of 3 days) MUST fail
    ok_false, reason = check_numeric_consistency(
        "Spray Azoxystrobin 23% SC at 900 ml/ha in 500 L/ha water and wait 3 days.",
        source_record,
    )
    assert ok_false is False
    assert "unexpected_numbers" in reason

    ok_missing_wait, _ = check_numeric_consistency(
        "Spray Azoxystrobin 23% SC at 500 ml/ha in 500 L/ha water.",
        source_record,
    )
    assert ok_missing_wait is False

    gemini = get_gemini_service()
    res = gemini.simplify_recommendation(
        source_record,
        language="en",
        custom_generator=lambda _r, _l: "Spray 999 ml/ha immediately!",
    )
    assert res["fallback_used"] is True
    assert "500 ml/ha" in res["text"]
    assert "3 days" in res["text"]


def test_decision_states_at_threshold_edges(client: TestClient, tmp_path: Path):
    img_path = tmp_path / "leaf.jpg"
    img_path.write_bytes(_make_jpeg_bytes(sharp_leaf=True))

    db = SessionLocal()
    try:
        # Cool + very humid synthetic 7-day weather forcing Indo-Blightcast trigger
        times = [f"2026-11-{10 + h // 24:02d}T{h % 24:02d}:00" for h in range(168)]
        humid_weather = {
            "status": "live",
            "hourly": {
                "time": times,
                "temperature_2m": [20.5] * 168,
                "relative_humidity_2m": [94.0] * 168,
                "precipitation": [0.2] * 168,
                "dew_point_2m": [19.5] * 168,
            },
        }
        thresholds = {"likely_conf": 0.80, "likely_margin": 0.15, "possible_conf": 0.55, "possible_margin": 0.08}

        # 1. Likely disease -> chemical + cultural/bio allowed
        d_likely = make_decision(
            db,
            image_path=img_path,
            crop_id="tomato",
            stage="flowering",
            lat=18.52,
            lon=73.85,
            state="Maharashtra",
            language="en",
            symptom_answers={},
            weather_payload=humid_weather,
            classifier_override={
                "model_loaded": True,
                "quality": {"ok": True, "reason": "ok", "leaf_coverage_pct": 80.0},
                "predictions": [
                    {"class_id": "tomato__early_blight", "crop_id": "tomato", "threat_id": "tomato_early_blight", "is_healthy": False, "probability": 0.88},
                    {"class_id": "tomato__septoria_leaf_spot", "crop_id": "tomato", "threat_id": "tomato_septoria_leaf_spot", "is_healthy": False, "probability": 0.09},
                ],
                "top1_prob": 0.88,
                "margin": 0.79,
                "severity": {"lesion_pct": 12.0, "bucket": "moderate", "leaf_coverage_pct": 80.0, "note": "estimate from this photo"},
                "out_of_scope": False,
                "thresholds": thresholds,
            },
        )
        assert d_likely["decision_state"] == "likely"
        assert any(iv["type"] == "chemical" for iv in d_likely["interventions"])

        # 2. Possible (medium confidence) -> NO chemical dose allowed!
        d_possible = make_decision(
            db,
            image_path=img_path,
            crop_id="tomato",
            stage="vegetative",
            lat=18.52,
            lon=73.85,
            state="Maharashtra",
            language="en",
            symptom_answers={},
            weather_payload=humid_weather,
            classifier_override={
                "model_loaded": True,
                "quality": {"ok": True, "reason": "ok", "leaf_coverage_pct": 80.0},
                "predictions": [
                    {"class_id": "tomato__early_blight", "crop_id": "tomato", "threat_id": "tomato_early_blight", "is_healthy": False, "probability": 0.65},
                    {"class_id": "tomato__late_blight", "crop_id": "tomato", "threat_id": "tomato_late_blight", "is_healthy": False, "probability": 0.30},
                ],
                "top1_prob": 0.65,
                "margin": 0.35,
                "severity": {"lesion_pct": 8.0, "bucket": "low", "leaf_coverage_pct": 80.0, "note": "estimate from this photo"},
                "out_of_scope": False,
                "thresholds": thresholds,
            },
        )
        assert d_possible["decision_state"] == "possible"
        assert all(iv["type"] != "chemical" for iv in d_possible["interventions"])

        # 3. Healthy but humid weather -> preventive healthy_at_risk early warning!
        d_har = make_decision(
            db,
            image_path=img_path,
            crop_id="potato",
            stage="flowering",
            lat=24.17,
            lon=72.44,
            state="Gujarat",
            language="gu",
            symptom_answers={},
            weather_payload=humid_weather,
            classifier_override={
                "model_loaded": True,
                "quality": {"ok": True, "reason": "ok", "leaf_coverage_pct": 85.0},
                "predictions": [
                    {"class_id": "potato__healthy", "crop_id": "potato", "threat_id": None, "is_healthy": True, "probability": 0.94},
                    {"class_id": "potato__late_blight", "crop_id": "potato", "threat_id": "potato_late_blight", "is_healthy": False, "probability": 0.04},
                ],
                "top1_prob": 0.94,
                "margin": 0.90,
                "severity": {"lesion_pct": 0.0, "bucket": "none", "leaf_coverage_pct": 85.0, "note": "estimate from this photo"},
                "out_of_scope": False,
                "thresholds": thresholds,
            },
        )
        assert d_har["decision_state"] == "healthy_at_risk"
        assert d_har["risk"]["weather"]["rule_id"] == "indo_blightcast_potato_late_blight"
        assert d_har["risk"]["weather"]["summary"]["triggered"] is True

        # 4. Uncertain / below threshold -> should_escalate is True
        d_unc = make_decision(
            db,
            image_path=img_path,
            crop_id="tomato",
            stage="vegetative",
            lat=18.52,
            lon=73.85,
            state="Maharashtra",
            language="en",
            symptom_answers={},
            weather_payload=humid_weather,
            classifier_override={
                "model_loaded": True,
                "quality": {"ok": True, "reason": "ok", "leaf_coverage_pct": 70.0},
                "predictions": [
                    {"class_id": "tomato__early_blight", "crop_id": "tomato", "threat_id": "tomato_early_blight", "is_healthy": False, "probability": 0.42},
                    {"class_id": "tomato__bacterial_spot", "crop_id": "tomato", "threat_id": "tomato_bacterial_spot", "is_healthy": False, "probability": 0.39},
                ],
                "top1_prob": 0.42,
                "margin": 0.03,
                "severity": {"lesion_pct": 5.0, "bucket": "low", "leaf_coverage_pct": 70.0, "note": "estimate from this photo"},
                "out_of_scope": False,
                "thresholds": thresholds,
            },
        )
        assert d_unc["decision_state"] == "uncertain"
        assert d_unc["should_escalate"] is True

        # 5. Advisory tier crop (e.g. cumin) -> advisory_only + escalation
        d_adv = make_decision(
            db,
            image_path=img_path,
            crop_id="cumin",
            stage="flowering",
            lat=23.58,
            lon=72.37,
            state="Gujarat",
            language="gu",
            symptom_answers={"spots": True},
            weather_payload=humid_weather,
            classifier_override={
                "model_loaded": True,
                "quality": {"ok": True, "reason": "ok", "leaf_coverage_pct": 75.0},
                "predictions": [],
                "severity": {"lesion_pct": 10.0, "bucket": "moderate", "leaf_coverage_pct": 75.0, "note": "estimate from this photo"},
            },
        )
        assert d_adv["tier"] == "advisory"
        assert d_adv["decision_state"] == "advisory_only"
        assert d_adv["should_escalate"] is True
    finally:
        db.close()


def test_header_auth_is_rejected_and_removed(client: TestClient):
    """Verify X-Role / X-User-Id spoofing is ignored and returns 401 across protected endpoints."""
    spoof_headers = {"X-Role": "admin", "X-User-Id": "admin_fpo_demo"}
    r_field = client.post(
        "/api/fields",
        headers=spoof_headers,
        json={"name": "Spoof Plot", "crop_id": "tomato", "lat": 18.5, "lon": 73.8},
    )
    assert r_field.status_code == 401

    r_scan = client.post(
        "/api/scan",
        headers={"X-Role": "farmer", "X-User-Id": "farmer_demo"},
        data={"crop_id": "tomato", "language": "en"},
        files={"image": ("leaf.jpg", _make_jpeg_bytes(sharp_leaf=True), "image/jpeg")},
    )
    assert r_scan.status_code == 401

    r_patch = client.patch(
        "/api/escalations/sim_esc_001",
        headers={"X-Role": "expert", "X-User-Id": "expert_kvk_pune"},
        json={"status": "resolved", "expert_reply": "Spoofed"},
    )
    assert r_patch.status_code == 401


def _auth_cookies(user_id: str, role: str, is_agronomist: bool = False) -> dict[str, str]:
    tok = jwt.encode(
        {"sub": user_id, "role": role, "is_agronomist": is_agronomist, "exp": int(time.time() + 600)},
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    return {ACCESS_COOKIE_NAME: tok}


def test_exif_stripping_role_access_and_chat_fallback(client: TestClient):
    from apps.api.models import User
    db = SessionLocal()
    try:
        db.query(User).filter(User.id.in_(["farmer_demo", "expert_kvk_pune"])).update({"is_active": True})
        db.commit()
    finally:
        db.close()

    farmer_cookies = _auth_cookies("farmer_demo", "farmer")
    admin_cookies = _auth_cookies("expert_kvk_pune", "admin", is_agronomist=True)

    # Upload dark image first -> retake_required
    r_dark = client.post(
        "/api/scan",
        cookies=farmer_cookies,
        data={"crop_id": "tomato", "language": "mr"},
        files={"image": ("dark.jpg", _make_jpeg_bytes(sharp_leaf=False), "image/jpeg")},
    )
    assert r_dark.status_code == 200
    assert r_dark.json()["decision_state"] == "retake_required"

    # Upload sharp image with EXIF tag and exif_consent=false -> EXIF stripped cleanly
    r_scan = client.post(
        "/api/scan",
        cookies=farmer_cookies,
        data={"crop_id": "tomato", "stage": "flowering", "language": "hi", "ask_expert": "true", "exif_consent": "false"},
        files={"image": ("leaf.jpg", _make_jpeg_bytes(sharp_leaf=True, with_exif=True), "image/jpeg")},
    )
    assert r_scan.status_code == 200
    scan_data = r_scan.json()
    assert scan_data["exif_stripped"] is True
    saved_file = Path(get_settings().uploads_dir) / Path(scan_data["image_url"]).name
    with Image.open(saved_file) as saved_im:
        assert not saved_im.getexif()

    esc_id = scan_data["escalation_id"]
    assert esc_id is not None

    # Farmer session cookie MUST be forbidden (403) from resolving escalations (even if spoof header X-Role=admin is sent)
    r_forbid = client.patch(
        f"/api/escalations/{esc_id}",
        cookies=farmer_cookies,
        headers={"X-Role": "admin", "X-User-Id": "admin_fpo_demo"},
        json={"status": "resolved", "expert_reply": "Test", "confirmed_threat_id": "tomato_early_blight"},
    )
    assert r_forbid.status_code == 403

    # Admin session cookie CAN resolve escalation cleanly
    r_admin = client.patch(
        f"/api/escalations/{esc_id}",
        cookies=admin_cookies,
        json={"status": "resolved", "confirmed_threat_id": "tomato_early_blight", "expert_reply": "Remove lower spotted leaves.", "reply_language": "en"},
    )
    assert r_admin.status_code == 200
    assert r_admin.json()["status"] == "resolved"

    # Grounded chat works offline / without Gemini key and cites verified URLs or offers escalation
    r_chat = client.post("/api/chat", cookies=farmer_cookies, json={"question": "tomato early blight", "crop_id": "tomato", "language": "en"})
    assert r_chat.status_code == 200
    assert len(r_chat.json()["sources"]) >= 1

    r_unknown_chat = client.post("/api/chat", cookies=farmer_cookies, json={"question": "mars hydroponic orchid", "language": "en"})
    assert r_unknown_chat.status_code == 200
    assert r_unknown_chat.json()["offer_escalation"] is True
    assert r_unknown_chat.json()["kcc_helpline"] == "1800-180-1551"


def test_indo_blightcast_threshold_logic():
    times = [f"2026-11-{10 + h // 24:02d}T{h % 24:02d}:00" for h in range(168)]
    res_high = compute_indo_blightcast_p_days([21.0] * 168, [92.0] * 168, times)
    assert res_high["p_days_7d"] > 52.5
    assert res_high["night_rh_7d"] > 525.0
    assert res_high["triggered"] is True

    res_low = compute_indo_blightcast_p_days([34.0] * 168, [40.0] * 168, times)
    assert res_low["triggered"] is False


def test_seed_demo_simulated_toggle_and_outbreak_alerts(client: TestClient):
    from scripts.seed_demo import main as seed_main

    assert seed_main() == 0

    r_sim_on = client.get("/api/alerts?include_simulated=true")
    assert r_sim_on.status_code == 200
    d_on = r_sim_on.json()
    assert d_on["simulated_present"] is True
    assert len(d_on["alerts"]) > 10
    assert any(a["is_outbreak_alert"] for a in d_on["alerts"])
    assert d_on["kpis"]["scans_this_week"] >= 40
    assert d_on["kpis"]["pending_expert_cases"] >= 2

    # Turning simulated off MUST exclude every simulated alert and field
    r_sim_off = client.get("/api/alerts?include_simulated=false")
    assert r_sim_off.status_code == 200
    assert len(r_sim_off.json()["alerts"]) == 0

    r_fields_off = client.get("/api/fields?include_simulated=false")
    assert r_fields_off.status_code == 200
    assert len(r_fields_off.json()["fields"]) == 0

    # Built frontend SPA index should be served on root if dist/ exists
    dist_idx = Path(__file__).resolve().parents[1] / "apps" / "web" / "dist" / "index.html"
    if dist_idx.exists():
        r_spa = client.get("/")
        assert r_spa.status_code == 200
        assert "GE-BOT-1" in r_spa.text
