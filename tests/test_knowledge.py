"""Phase 0 tests validating KhetRaksha knowledge base integrity and rules."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE = ROOT / "knowledge"

REQUIRED_INTERVENTION_COLS = [
    "threat_id",
    "crop_id",
    "type",
    "active_ingredient_or_practice",
    "formulation",
    "dose",
    "water_volume",
    "waiting_period_days",
    "application_notes",
    "safety_notes",
    "evidence_tier",
    "source_name",
    "source_url",
    "source_type",
    "retrieved_at",
    "verified_by",
    "status",
]


def test_agro_climatic_zones_complete():
    with open(KNOWLEDGE / "agro_climatic_zones.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 15
    assert {int(r["zone_number"]) for r in rows} == set(range(1, 16))


def test_regions_cover_maharashtra_and_gujarat():
    with open(KNOWLEDGE / "regions.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    states = {r["state"] for r in rows}
    assert "Maharashtra" in states
    assert "Gujarat" in states
    districts = {r["district"] for r in rows}
    assert "Pune" in districts
    assert "Anand" in districts


def test_crops_scope_8_to_15_trained():
    with open(KNOWLEDGE / "crops.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    trained = [r for r in rows if r["tier"] == "trained"]
    advisory = [r for r in rows if r["tier"] == "advisory"]
    assert 8 <= len(trained) <= 15
    assert len(advisory) >= 1
    for r in rows:
        assert r["local_name_hi"] and r["local_name_mr"] and r["local_name_gu"]


def test_interventions_schema_and_no_unverified_leakage():
    with open(KNOWLEDGE / "crops.csv", newline="", encoding="utf-8") as f:
        crop_ids = {r["crop_id"] for r in csv.DictReader(f)}
    with open(KNOWLEDGE / "threats.csv", newline="", encoding="utf-8") as f:
        threat_ids = {r["threat_id"] for r in csv.DictReader(f)}
    with open(KNOWLEDGE / "interventions.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == REQUIRED_INTERVENTION_COLS
        rows = list(reader)

    assert len(rows) > 0
    verified_crops = set()
    for r in rows:
        assert r["crop_id"] in crop_ids
        assert r["threat_id"] in threat_ids
        assert r["type"] in {"cultural", "biological", "organic", "chemical"}
        assert r["evidence_tier"] in {"A", "B", "C"}
        if r["status"] != "UNVERIFIED":
            assert r["status"] == "verified"
            assert r["source_url"].startswith("https://")
            verified_crops.add(r["crop_id"])
            if r["type"] == "chemical":
                assert r["evidence_tier"] == "A"
    assert verified_crops == crop_ids


def test_weather_rules_indo_blightcast_and_generic():
    data = json.loads((KNOWLEDGE / "weather_rules.json").read_text(encoding="utf-8"))
    rules = {r["rule_id"]: r for r in data["rules"]}
    assert "indo_blightcast_potato_late_blight" in rules
    ib = rules["indo_blightcast_potato_late_blight"]
    assert ib["thresholds"]["p_days_7d_min"] == 52.5
    assert ib["thresholds"]["night_rh_7d_min"] == 525.0
    assert "73.6%" in ib["published_accuracy"]
    assert "generic_foliar_disease_favourable" in rules
    gen = rules["generic_foliar_disease_favourable"]
    assert gen["published_accuracy"] == "generic, not validated"


def test_verification_report_has_zero_failures():
    report = (KNOWLEDGE / "verification_report.md").read_text(encoding="utf-8")
    assert "**Failed:** 0" in report
