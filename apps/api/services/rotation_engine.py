"""Rule-based, explainable Next-Crop Rotation Engine with hard agronomic filters and sourced trade-offs."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from apps.api.config import get_settings
from apps.api.services.knowledge_service import get_knowledge_store

DEFAULT_WEIGHTS = {
    "legume_n_credit": 0.30,
    "disease_break": 0.25,
    "water_fit": 0.20,
    "nutrient_balance": 0.15,
    "diversification": 0.10,
}


def load_rotation_crops() -> dict[str, dict[str, Any]]:
    path = get_settings().knowledge_dir / "rotation_crops.csv"
    out: dict[str, dict[str, Any]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["crop_id"]] = {
                **r,
                "ph_min": float(r["ph_min"]),
                "ph_max": float(r["ph_max"]),
                "ec_max_dsm": float(r["ec_max_dsm"]),
                "min_rain_mm": float(r["min_rain_mm"]),
                "max_rain_mm": float(r["max_rain_mm"]),
                "legume_n_credit_pct_rdn": float(r["legume_n_credit_pct_rdn"]),
                "duration_days": int(r["duration_days"]),
            }
    return out


def recommend_next_crop(
    *,
    state: str,
    target_season: str,
    current_or_last_crop_id: str | None,
    irrigation_method: str = "drip",
    land_type: str = "irrigated",
    ph: float | None = None,
    ec_dsm: float | None = None,
    n_class: str | None = None,
    annual_rainfall_mm: float | None = None,
    plot_disease_history: list[str] | None = None,
    weights: dict[str, float] | None = None,
    language: str = "en",
) -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    rot_crops = load_rotation_crops()
    w = weights or DEFAULT_WEIGHTS
    disease_history = plot_disease_history or []

    last_crop = rot_crops.get(current_or_last_crop_id or "")
    last_family = last_crop["family"] if last_crop else None
    last_demand = last_crop["nutrient_demand"] if last_crop else "medium"
    last_group = last_crop["group_type"] if last_crop else ""

    # Index regional crop seasons from crop_region_season.csv
    season_by_crop: dict[str, list[dict[str, str]]] = {}
    for row in kb.crop_seasons:
        if row["state"].lower() == state.lower():
            season_by_crop.setdefault(row["crop_id"], []).append(row)

    recommendations: list[dict[str, Any]] = []
    avoid_list: list[dict[str, Any]] = []

    water_supply_rank = 3 if (land_type == "irrigated" and irrigation_method in ("drip", "sprinkler", "flood")) else (2 if land_type == "mixed" else 1)
    need_rank_map = {"low": 1, "medium": 2, "high": 3}

    for cid, cinfo in rot_crops.items():
        if cid == current_or_last_crop_id:
            avoid_list.append({
                "crop_id": cid,
                "name": cinfo.get(f"local_name_{language}") or cinfo["name_en"],
                "family": cinfo["family"],
                "reason": "Same-crop monoculture repeats host pathogens and depletes identical root-zone nutrients.",
                "source_url": cinfo["source_url"],
            })
            continue

        # 1. Hard filter: regional season window
        reg_rows = season_by_crop.get(cid, [])
        matching_season = [
            r for r in reg_rows
            if target_season.lower() in r["season"].lower() or "perennial" in r["season"].lower()
        ]
        if not matching_season:
            continue

        # 2. Hard filter: same-family succession sharing pathogens
        if last_family and cinfo["family"] == last_family:
            # Solanaceae shares Alternaria / Phytophthora / Ralstonia across tomato, potato, brinjal, chilli
            if cinfo["family"] == "Solanaceae":
                avoid_list.append({
                    "crop_id": cid,
                    "name": cinfo.get(f"local_name_{language}") or cinfo["name_en"],
                    "family": cinfo["family"],
                    "reason": f"Same botanical family ({cinfo['family']}) as {last_crop['name_en']} — shares blight, bacterial spot, and soil-borne wilt inoculum.",
                    "source_url": cinfo["source_url"],
                })
                continue

        # 3. Hard filter: pH or EC tolerance
        if ph is not None and (ph < cinfo["ph_min"] or ph > cinfo["ph_max"]):
            avoid_list.append({
                "crop_id": cid,
                "name": cinfo.get(f"local_name_{language}") or cinfo["name_en"],
                "family": cinfo["family"],
                "reason": f"Plot soil pH ({ph}) falls outside suitable tolerance ({cinfo['ph_min']}–{cinfo['ph_max']}).",
                "source_url": cinfo["source_url"],
            })
            continue
        if ec_dsm is not None and ec_dsm > cinfo["ec_max_dsm"]:
            avoid_list.append({
                "crop_id": cid,
                "name": cinfo.get(f"local_name_{language}") or cinfo["name_en"],
                "family": cinfo["family"],
                "reason": f"Plot soil EC ({ec_dsm} dS/m) exceeds crop salinity limit ({cinfo['ec_max_dsm']} dS/m).",
                "source_url": cinfo["source_url"],
            })
            continue

        # 4. Hard filter: water availability
        need_rank = need_rank_map.get(cinfo["water_requirement"], 2)
        if land_type == "rainfed" and need_rank == 3:
            avoid_list.append({
                "crop_id": cid,
                "name": cinfo.get(f"local_name_{language}") or cinfo["name_en"],
                "family": cinfo["family"],
                "reason": f"Requires reliable irrigation (water need: {cinfo['water_requirement']}), unsuitable for rainfed plot.",
                "source_url": cinfo["source_url"],
            })
            continue

        # Soft scoring components (0..1 each)
        why: list[str] = []
        watch_out: list[str] = []

        # A. Legume nitrogen credit
        is_legume = cinfo["legume_n_credit_pct_rdn"] > 0
        if is_legume and last_group == "cereal":
            s_legume = 1.0
            why.append(
                f"Fixes atmospheric nitrogen (~{int(cinfo['legume_n_credit_pct_rdn'])}% N credit for following cereal per SDAU/AAU Gujarat rotation trials), restoring soil N after {last_crop['name_en']}."
            )
        elif is_legume:
            s_legume = 0.85
            why.append(f"Legume crop adds biological nitrogen fixation and improves soil organic matter.")
        else:
            s_legume = 0.20 if (last_group == "cereal" and cinfo["group_type"] == "cereal") else 0.45
            if last_group == "cereal" and cinfo["group_type"] == "cereal":
                watch_out.append(
                    f"Cereal-after-cereal ({last_crop['name_en']} -> {cinfo['name_en']}) carries no legume nitrogen credit; legumes like moong or groundnut outperform cereals on N restoration."
                )

        # B. Disease break benefit
        if last_family and cinfo["family"] != last_family:
            s_disease = 0.95
            why.append(f"Breaks pest & pathogen life cycles ({last_family} -> {cinfo['family']}).")
        else:
            s_disease = 0.55
            if last_family and cinfo["family"] == last_family:
                watch_out.append(f"Shares {cinfo['family']} botanical family with previous crop — monitor foliar/root residues.")
        if disease_history:
            why.append(f"Helps mitigate recent plot disease pressure ({', '.join(disease_history[:2])}).")

        # C. Water & rainfall fit
        if annual_rainfall_mm is not None:
            in_rain = cinfo["min_rain_mm"] <= annual_rainfall_mm <= cinfo["max_rain_mm"]
            s_water = 0.95 if (in_rain or land_type == "irrigated") else 0.55
            if not in_rain and land_type == "rainfed":
                watch_out.append(f"Annual rainfall ({annual_rainfall_mm:.0f} mm) sits near crop boundary ({cinfo['min_rain_mm']}–{cinfo['max_rain_mm']} mm).")
        else:
            s_water = 0.90 if water_supply_rank >= need_rank else 0.50
        if cinfo["water_requirement"] == "low":
            why.append("Low water requirement fits semi-arid moisture conservation.")

        # D. Nutrient balance (penalize heavy after heavy, reward low N demand if soil N low)
        if last_demand == "heavy" and cinfo["nutrient_demand"] == "heavy":
            s_nutr = 0.25
            watch_out.append("Heavy feeder after heavy feeder — increase compost/manure replenishment.")
        elif n_class == "low" and is_legume:
            s_nutr = 1.0
            why.append("Soil N tested Low on Soil Health Card — N-fixing legume is strongly favoured.")
        else:
            s_nutr = 0.80

        # E. Diversification
        s_div = 0.90 if cinfo["group_type"] != last_group else 0.45

        total_score = round(
            100.0
            * (
                w["legume_n_credit"] * s_legume
                + w["disease_break"] * s_disease
                + w["water_fit"] * s_water
                + w["nutrient_balance"] * s_nutr
                + w["diversification"] * s_div
            ),
            1,
        )

        sow_win = matching_season[0]["sowing_window"]
        recommendations.append({
            "crop_id": cid,
            "name": cinfo.get(f"local_name_{language}") or cinfo["name_en"],
            "name_en": cinfo["name_en"],
            "family": cinfo["family"],
            "group_type": cinfo["group_type"],
            "score": total_score,
            "score_breakdown": {
                "legume_n_credit": s_legume,
                "disease_break": s_disease,
                "water_fit": s_water,
                "nutrient_balance": s_nutr,
                "diversification": s_div,
            },
            "sowing_window": sow_win,
            "duration_days": cinfo["duration_days"],
            "why": why,
            "watch_out": watch_out,
            "source_name": matching_season[0]["source_name"] or cinfo["source_name"],
            "source_url": cinfo["source_url"],
            "retrieved_at": cinfo["retrieved_at"],
        })

    recommendations.sort(key=lambda r: r["score"], reverse=True)
    return {
        "disclaimer": "Suggestion based on rotation rules and your data. Confirm with your agriculture officer.",
        "provenance": "computed",
        "weights": w,
        "target_season": target_season,
        "state": state,
        "previous_crop": current_or_last_crop_id,
        "top_3": recommendations[:3],
        "all_ranked": recommendations,
        "do_not_grow": avoid_list[:5],
    }
