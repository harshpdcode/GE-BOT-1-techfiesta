"""Knowledge base synchronization and strictly verified-only retrieval."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from apps.api.config import get_settings
from apps.api.models import (
    KnowledgeCrop,
    KnowledgeIntervention,
    KnowledgeRegion,
    KnowledgeThreat,
)

IPM_ORDER = {"cultural": 0, "biological": 1, "organic": 2, "chemical": 3}


def _truthy(val: str | None) -> bool:
    return str(val or "").strip().lower() in ("true", "1", "yes")


class KnowledgeStore:
    """In-memory indexed view of CSV/JSON agronomy knowledge backed by SQLite sync."""

    def __init__(self, knowledge_dir: Path | None = None, ml_dir: Path | None = None) -> None:
        settings = get_settings()
        self.knowledge_dir = knowledge_dir or settings.knowledge_dir
        self.ml_dir = ml_dir or settings.ml_dir
        self.crops: dict[str, dict[str, Any]] = {}
        self.regions: dict[str, dict[str, Any]] = {}
        self.crop_seasons: list[dict[str, Any]] = []
        self.threats: dict[str, dict[str, Any]] = {}
        self.threat_crops: list[dict[str, Any]] = []
        self.interventions: list[dict[str, Any]] = []
        self.weather_rules: dict[str, Any] = {}
        self.helplines: dict[str, Any] = {}
        self.verification_summary: dict[str, Any] = {}
        self._loaded = False

    def load(self) -> None:
        self.crops.clear()
        self.regions.clear()
        self.crop_seasons.clear()
        self.threats.clear()
        self.threat_crops.clear()
        self.interventions.clear()

        with open(self.knowledge_dir / "crops.csv", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                self.crops[row["crop_id"]] = row

        with open(self.knowledge_dir / "regions.csv", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                row["zone_number"] = int(row["zone_number"])
                row["lat"] = float(row["lat"])
                row["lon"] = float(row["lon"])
                row["primary_demo_hub"] = _truthy(row.get("primary_demo_hub"))
                self.regions[row["region_id"]] = row

        with open(self.knowledge_dir / "crop_region_season.csv", newline="", encoding="utf-8") as f:
            self.crop_seasons = list(csv.DictReader(f))

        with open(self.knowledge_dir / "threats.csv", newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                row["is_quarantine_or_notifiable"] = _truthy(row.get("is_quarantine_or_notifiable"))
                self.threats[row["threat_id"]] = row

        with open(self.knowledge_dir / "threat_crop.csv", newline="", encoding="utf-8") as f:
            self.threat_crops = list(csv.DictReader(f))

        with open(self.knowledge_dir / "interventions.csv", newline="", encoding="utf-8") as f:
            self.interventions = list(csv.DictReader(f))

        self.weather_rules = json.loads((self.knowledge_dir / "weather_rules.json").read_text(encoding="utf-8"))
        self.helplines = json.loads((self.knowledge_dir / "helplines.json").read_text(encoding="utf-8"))

        report_path = self.knowledge_dir / "verification_report.md"
        if report_path.exists():
            txt = report_path.read_text(encoding="utf-8")
            passed = re.search(r"\*\*Passed:\*\*\s*(\d+)", txt)
            failed = re.search(r"\*\*Failed:\*\*\s*(\d+)", txt)
            unverified = re.search(r"\*\*UNVERIFIED:\*\*\s*(\d+)", txt)
            self.verification_summary = {
                "passed": int(passed.group(1)) if passed else 0,
                "failed": int(failed.group(1)) if failed else 0,
                "unverified": int(unverified.group(1)) if unverified else 0,
                "total_rows": len(self.interventions),
            }
        self._loaded = True

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()

    def sync_to_db(self, db: Session) -> None:
        self.ensure_loaded()
        if db.query(KnowledgeCrop).count() == 0:
            for r in self.crops.values():
                db.add(KnowledgeCrop(
                    crop_id=r["crop_id"],
                    common_name_en=r["common_name_en"],
                    scientific_name=r["scientific_name"],
                    tier=r["tier"],
                    local_name_en=r["local_name_en"],
                    local_name_hi=r["local_name_hi"],
                    local_name_mr=r["local_name_mr"],
                    local_name_gu=r["local_name_gu"],
                    advisory_note=r.get("advisory_note", ""),
                    source_name=r["source_name"],
                    source_url=r["source_url"],
                    retrieved_at=r["retrieved_at"],
                ))
        if db.query(KnowledgeRegion).count() == 0:
            for r in self.regions.values():
                db.add(KnowledgeRegion(
                    region_id=r["region_id"],
                    state=r["state"],
                    district=r["district"],
                    agro_climatic_zone=r["agro_climatic_zone"],
                    zone_number=int(r["zone_number"]),
                    lat=float(r["lat"]),
                    lon=float(r["lon"]),
                    primary_demo_hub=bool(r["primary_demo_hub"]),
                ))
        if db.query(KnowledgeThreat).count() == 0:
            for r in self.threats.values():
                db.add(KnowledgeThreat(
                    threat_id=r["threat_id"],
                    name_en=r["name_en"],
                    scientific_name=r["scientific_name"],
                    category=r["category"],
                    symptoms_leaf=r.get("symptoms_leaf", ""),
                    symptoms_stem=r.get("symptoms_stem", ""),
                    symptoms_fruit_or_other=r.get("symptoms_fruit_or_other", ""),
                    susceptible_stages=r.get("susceptible_stages", ""),
                    favourable_weather=r.get("favourable_weather", ""),
                    spread_notes=r.get("spread_notes", ""),
                    is_quarantine_or_notifiable=bool(r["is_quarantine_or_notifiable"]),
                    quarantine_note=r.get("quarantine_note", ""),
                    local_name_hi=r.get("local_name_hi", ""),
                    local_name_mr=r.get("local_name_mr", ""),
                    local_name_gu=r.get("local_name_gu", ""),
                    source_name=r["source_name"],
                    source_url=r["source_url"],
                    retrieved_at=r["retrieved_at"],
                ))
        if db.query(KnowledgeIntervention).count() == 0:
            for r in self.interventions:
                db.add(KnowledgeIntervention(
                    threat_id=r["threat_id"],
                    crop_id=r["crop_id"],
                    type=r["type"],
                    active_ingredient_or_practice=r["active_ingredient_or_practice"],
                    formulation=r["formulation"],
                    dose=r["dose"],
                    water_volume=r["water_volume"],
                    waiting_period_days=r["waiting_period_days"],
                    application_notes=r["application_notes"],
                    safety_notes=r["safety_notes"],
                    evidence_tier=r["evidence_tier"],
                    source_name=r["source_name"],
                    source_url=r["source_url"],
                    source_type=r["source_type"],
                    retrieved_at=r["retrieved_at"],
                    verified_by=r["verified_by"],
                    status=r["status"],
                ))
        db.commit()

    def get_verified_interventions(
        self,
        threat_id: str,
        crop_id: str | None = None,
        allow_chemical: bool = True,
    ) -> list[dict[str, Any]]:
        """Return strictly verified interventions in IPM order.

        Rows with status != 'verified' or missing source_url are NEVER returned.
        When allow_chemical is False (e.g. 'possible' / medium uncertainty), chemical doses are omitted.
        """
        self.ensure_loaded()
        out = []
        for row in self.interventions:
            if row.get("status") != "verified":
                continue
            if not row.get("source_url", "").startswith("http"):
                continue
            if row["threat_id"] != threat_id:
                continue
            if crop_id and row["crop_id"] != crop_id:
                continue
            if not allow_chemical and row["type"] == "chemical":
                continue
            out.append(dict(row))
        out.sort(key=lambda r: (IPM_ORDER.get(r["type"], 9), 0 if r["evidence_tier"] == "A" else 1 if r["evidence_tier"] == "B" else 2))
        return out

    def get_crop_local_name(self, crop_id: str, language: str = "en") -> str:
        self.ensure_loaded()
        crop = self.crops.get(crop_id)
        if not crop:
            return crop_id
        return crop.get(f"local_name_{language}") or crop["common_name_en"]

    def get_threat_local_name(self, threat_id: str, language: str = "en") -> str:
        self.ensure_loaded()
        threat = self.threats.get(threat_id)
        if not threat:
            return threat_id
        if language in ("hi", "mr", "gu") and threat.get(f"local_name_{language}"):
            return threat[f"local_name_{language}"]
        return threat["name_en"]

    def get_crop_threats(self, crop_id: str) -> list[dict[str, Any]]:
        self.ensure_loaded()
        tids = [r["threat_id"] for r in self.threat_crops if r["crop_id"] == crop_id]
        return [self.threats[t] for t in tids if t in self.threats]

    def search_knowledge(self, query: str, crop_id: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        """Simple deterministic keyword retrieval over verified threats & interventions for grounded chat."""
        self.ensure_loaded()
        q_tokens = {t.lower() for t in re.findall(r"[a-zA-Z0-9\u0900-\u097F\u0A80-\u0AFF]+", query) if len(t) > 1}
        scored: list[tuple[int, dict[str, Any]]] = []
        for tid, t in self.threats.items():
            # Find linked crops
            linked_crops = [tc["crop_id"] for tc in self.threat_crops if tc["threat_id"] == tid]
            if crop_id and crop_id not in linked_crops:
                continue
            blob = " ".join([
                tid, t["name_en"], t["scientific_name"], t["symptoms_leaf"],
                t["favourable_weather"], t.get("local_name_hi", ""),
                t.get("local_name_mr", ""), t.get("local_name_gu", ""),
                " ".join(linked_crops),
            ]).lower()
            score = sum(2 if tok in t["name_en"].lower() or tok in tid else 1 for tok in q_tokens if tok in blob)
            if crop_id and crop_id in linked_crops:
                score += 1
            if score > 0:
                intervs = self.get_verified_interventions(tid, crop_id=crop_id, allow_chemical=True)
                scored.append((score, {"threat": t, "crops": linked_crops, "interventions": intervs}))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:limit]]


_store: KnowledgeStore | None = None


def get_knowledge_store() -> KnowledgeStore:
    global _store
    if _store is None:
        _store = KnowledgeStore()
        _store.load()
    return _store
