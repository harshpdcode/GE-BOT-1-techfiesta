#!/usr/bin/env python3
"""Bundle verified project crop guidance for offline Pi results."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KNOWLEDGE = ROOT / "knowledge"
ASSETS = HERE / "assets"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def main() -> None:
    classes = json.loads((ASSETS / "classes.json").read_text(encoding="utf-8"))["classes"]
    crops = {row["crop_id"]: row for row in read_csv(KNOWLEDGE / "crops.csv")}
    threats = {row["threat_id"]: row for row in read_csv(KNOWLEDGE / "threats.csv")}
    interventions = read_csv(KNOWLEDGE / "interventions.csv")
    taxonomy_text = (KNOWLEDGE / "../ml/taxonomy.yaml").resolve().read_text(encoding="utf-8")
    mapping: dict[str, str | None] = {}
    in_mapping = False
    for line in taxonomy_text.splitlines():
        if line.strip() == "class_to_threat_id:":
            in_mapping = True
            continue
        if in_mapping and line and not line.startswith(" "):
            break
        if in_mapping:
            match = re.match(r"^  ([A-Za-z0-9_]+):\s*(null|[A-Za-z0-9_]+)\s*$", line)
            if match:
                mapping[match.group(1)] = None if match.group(2) == "null" else match.group(2)

    output: dict[str, dict] = {"version": 1, "crops": {}, "classes": {}}
    for crop_id, row in crops.items():
        output["crops"][crop_id] = {
            "name": row.get("common_name_en") or crop_id.title(),
            "scientific_name": row.get("scientific_name") or None,
        }
    for class_id in classes:
        if class_id == "not_a_leaf_or_unclear":
            continue
        crop_id, label = class_id.split("__", 1)
        threat_id = mapping.get(class_id)
        threat = threats.get(threat_id) if threat_id else None
        actions = []
        if threat_id:
            for row in interventions:
                if row.get("threat_id") != threat_id or row.get("status", "").lower() != "verified":
                    continue
                if row.get("evidence_tier") != "A":
                    continue
                actions.append({
                    "type": row.get("type", ""),
                    "practice": row.get("active_ingredient_or_practice", ""),
                    "formulation": row.get("formulation", ""),
                    "dose": row.get("dose", ""),
                    "water_volume": row.get("water_volume", ""),
                    "waiting_period_days": row.get("waiting_period_days", ""),
                    "application_notes": row.get("application_notes", ""),
                    "safety_notes": row.get("safety_notes", ""),
                    "source_name": row.get("source_name", ""),
                    "source_url": row.get("source_url", ""),
                })
        output["classes"][class_id] = {
            "crop_id": crop_id,
            "condition_name": "Healthy leaf" if label == "healthy" else (threat.get("name_en") if threat else label.replace("_", " ").title()),
            "class_label": label.replace("_", " ").title(),
            "threat_id": threat_id,
            "symptoms": threat.get("symptoms_leaf") if threat else None,
            "actions": actions,
            "source_url": threat.get("source_url") if threat else None,
        }

    (ASSETS / "scan_advice.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(output['classes'])} class entries across {len(output['crops'])} catalog crops")


if __name__ == "__main__":
    main()
