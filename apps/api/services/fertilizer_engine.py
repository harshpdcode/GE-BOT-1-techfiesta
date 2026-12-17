"""Scientific Organic & Integrated Nutrient Calculator with rate caps, availability factors, bag rounding, and warnings."""

from __future__ import annotations

import csv
import json
import math
from typing import Any

from scipy.optimize import linprog

from apps.api.config import get_settings

SQM_PER_HA = 10000.0
SQM_PER_ACRE = 4046.8564224
SQM_PER_GUNTHA = 101.17141


def format_inr(amount: float) -> str:
    """Format currency with Indian lakh/crore grouping (e.g. ₹5,91,106)."""
    val = int(round(amount))
    sign = "-" if val < 0 else ""
    s = str(abs(val))
    if len(s) <= 3:
        return f"{sign}₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.insert(0, rest)
    return f"{sign}₹{','.join(groups)},{last3}"


def load_crop_nutrient_targets() -> dict[str, dict[str, Any]]:
    path = get_settings().knowledge_dir / "crop_nutrient_targets.csv"
    out: dict[str, dict[str, Any]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["crop_id"]] = {
                **r,
                "n_kg_ha": float(r["n_kg_ha"]),
                "p2o5_kg_ha": float(r["p2o5_kg_ha"]),
                "k2o_kg_ha": float(r["k2o_kg_ha"]),
                "basal_n_pct": float(r["basal_n_pct"]),
                "basal_p_pct": float(r["basal_p_pct"]),
                "basal_k_pct": float(r["basal_k_pct"]),
                "veg_n_pct": float(r["veg_n_pct"]),
                "veg_k_pct": float(r["veg_k_pct"]),
                "flower_n_pct": float(r["flower_n_pct"]),
                "flower_k_pct": float(r["flower_k_pct"]),
            }
    return out


def load_fertilizer_constants() -> dict[str, Any]:
    path = get_settings().knowledge_dir / "fertilizer_constants.json"
    return json.loads(path.read_text(encoding="utf-8"))


def compute_fertilizer_plan(
    *,
    crop_id: str,
    area_m2: float,
    source_type: str,  # animal_waste | crop_waste
    stage: str = "basal",  # basal | vegetative | flowering | fruiting
    organic_share_pct: int = 100,  # 25 | 50 | 75 | 100
    products: list[dict[str, Any]],
    soil_classes: dict[str, str] | None = None,
    ph: float | None = None,
    ec_dsm: float | None = None,
    moisture_state: str = "ok",
    soil_test_age_days: int | None = None,
    rain_next_48h_mm: float = 0.0,
) -> dict[str, Any]:
    targets_map = load_crop_nutrient_targets()
    consts = load_fertilizer_constants()
    if crop_id not in targets_map:
        raise ValueError(f"Crop '{crop_id}' lacks verified nutrient target data in crop_nutrient_targets.csv.")

    base = targets_map[crop_id]
    ha = max(0.001, area_m2 / SQM_PER_HA)
    acres = area_m2 / SQM_PER_ACRE
    share = max(0.1, min(1.0, organic_share_pct / 100.0))

    # 1. Stage split share (remaining portion for chosen stage)
    stage_key = stage.lower()
    if stage_key in ("basal", "before_sowing"):
        n_stage = base["basal_n_pct"] / 100.0
        p_stage = base["basal_p_pct"] / 100.0
        k_stage = base["basal_k_pct"] / 100.0
    elif stage_key == "vegetative":
        n_stage = max(0.15, base["veg_n_pct"] / 100.0)
        p_stage = 0.0 if base["basal_p_pct"] >= 100 else 0.25
        k_stage = max(0.10, base["veg_k_pct"] / 100.0) if base["veg_k_pct"] > 0 else 0.0
    elif stage_key in ("flowering", "fruiting"):
        n_stage = max(0.10, base["flower_n_pct"] / 100.0)
        p_stage = 0.0
        k_stage = max(0.10, base["flower_k_pct"] / 100.0)
    else:
        n_stage, p_stage, k_stage = 1.0, 1.0, 1.0

    # 2. Soil Test Adjustment (cited +/-25% factor marked ASSUMPTION)
    adj_cfg = consts["soil_test_adjustment"]
    s_cls = soil_classes or {}
    def _factor(key: str) -> float:
        c = s_cls.get(key, "medium")
        if c == "low":
            return float(adj_cfg["low_factor"])
        if c == "high":
            return float(adj_cfg["high_factor"])
        return float(adj_cfg["medium_factor"])

    n_factor, p_factor, k_factor = _factor("n_kg_ha"), _factor("p_kg_ha"), _factor("k_kg_ha")
    target_n_ha = round(base["n_kg_ha"] * n_factor * n_stage * share, 2)
    target_p_ha = round(base["p2o5_kg_ha"] * p_factor * p_stage * share, 2)
    target_k_ha = round(base["k2o_kg_ha"] * k_factor * k_stage * share, 2)

    # 3. Filter active products matching selected organic source_type
    avail_cfg = consts["first_season_availability"]["factors_by_source_type"].get(source_type, {"n": 0.45, "p": 0.50, "k": 0.75})
    matching = [p for p in products if p.get("active", True) and p.get("source_type") == source_type]
    if not matching:
        raise ValueError(f"No active organic products configured for source type '{source_type}'.")

    warnings: list[dict[str, str]] = []
    warn_cfg = consts["warnings"]

    # Pre-check agronomic / environmental warnings
    if rain_next_48h_mm >= warn_cfg["heavy_rain_48h_mm"]:
        warnings.append({
            "severity": "high",
            "code": "heavy_rain_48h",
            "message": f"Heavy rain forecast ({rain_next_48h_mm:.1f} mm in next 48h). Delay surface organic application to prevent nutrient runoff.",
            "provenance": warn_cfg["heavy_rain_provenance"],
        })
    if moisture_state in ("wet_severe", "dry_severe"):
        warnings.append({
            "severity": "medium",
            "code": "moisture_stress",
            "message": f"Plot soil moisture is {moisture_state.replace('_', ' ')} — bring soil to moist field capacity before incorporating organics.",
            "provenance": "measured_by_robot",
        })
    if soil_test_age_days is not None and soil_test_age_days > warn_cfg["soil_test_stale_days"]:
        warnings.append({
            "severity": "medium",
            "code": "stale_soil_test",
            "message": f"Soil test is {soil_test_age_days} days old (> 2 years). Re-test soil via Soil Health Card.",
            "provenance": "entered_by_user",
        })
    if any(p.get("status") != "verified" for p in matching):
        warnings.append({
            "severity": "medium",
            "code": "unverified_product_coa",
            "message": "One or more selected products are marked 'team_provided_unverified' pending Certificate of Analysis & price verification.",
            "provenance": "team_provided_unverified",
        })

    # Filter out wood ash when pH > 8.0 or high EC
    blocked_ids = set()
    for p in matching:
        is_ash = "ash" in p["name"].lower() or p["c_n_ratio"] >= 40
        if is_ash and ((ph is not None and ph >= warn_cfg["wood_ash_high_ph"]) or (ec_dsm is not None and ec_dsm >= warn_cfg["wood_ash_high_ec"])):
            blocked_ids.add(p["id"])
            warnings.append({
                "severity": "high",
                "code": "wood_ash_alkaline_saline",
                "message": f"Excluded '{p['name']}': soil pH ({ph}) or EC ({ec_dsm} dS/m) is too high for alkaline wood ash.",
                "provenance": "knowledge_base",
            })

    usable = [p for p in matching if p["id"] not in blocked_ids]
    if not usable:
        usable = matching  # Fallback if all blocked, keep warning visible

    # 4. Bounded LP Optimization minimizing cost + penalized unmet nutrient slack (respecting practical max kg/ha!)
    # Decision vars: [x_0, ..., x_{m-1} (kg/ha per product), slack_n, slack_p, slack_k]
    m = len(usable)
    c_cost = []
    bounds = []
    for p in usable:
        price_per_kg = float(p["price_per_bag"]) / max(1.0, float(p["bag_kg"]))
        c_cost.append(price_per_kg)
        cap_ha = float(p.get("max_practical_kg_ha", 5000.0))
        bounds.append((0.0, cap_ha))

    # Huge slack penalty so LP maximizes nutrient coverage within practical caps at minimum cost
    slack_penalty = 500.0
    c_cost.extend([slack_penalty, slack_penalty, slack_penalty])
    bounds.extend([(0.0, None), (0.0, None), (0.0, None)])

    # Inequality -A_ub @ var <= -target  <=> sum(x_i * avail_nutr_i) + slack >= target
    a_ub = []
    b_ub = [-target_n_ha, -target_p_ha, -target_k_ha]
    for nut_idx, (pct_key, avail_key) in enumerate([("n_pct", "n"), ("p_pct", "p"), ("k_pct", "k")]):
        row = []
        af = float(avail_cfg[avail_key])
        for p in usable:
            eff = (float(p[pct_key]) / 100.0) * af
            row.append(-eff)
        slack_vec = [0.0, 0.0, 0.0]
        slack_vec[nut_idx] = -1.0
        row.extend(slack_vec)
        a_ub.append(row)

    res = linprog(c=c_cost, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method="highs")
    rates_ha = list(res.x[:m]) if res.success else [min(float(p["max_practical_kg_ha"]), 2500.0) for p in usable]

    # 5. Round up to whole bags for the plot's actual area & enforce high C:N warning
    lines = []
    sup_n_ha = sup_p_ha = sup_k_ha = 0.0
    total_bags = 0
    total_kg_plot = 0.0
    total_cost_inr = 0.0

    for p, rate_kg_ha in zip(usable, rates_ha):
        if rate_kg_ha < 5.0:
            continue
        cap_ha = float(p.get("max_practical_kg_ha", 5000.0))
        rate_kg_ha = min(rate_kg_ha, cap_ha)
        raw_kg_plot = rate_kg_ha * ha
        bag_kg = float(p.get("bag_kg", 50.0))
        bags = max(1, int(math.ceil(raw_kg_plot / bag_kg)))
        actual_kg_plot = round(bags * bag_kg, 1)
        actual_rate_ha = actual_kg_plot / ha

        # Check practical cap after rounding
        if actual_rate_ha > cap_ha * 1.15:
            warnings.append({
                "severity": "medium",
                "code": "rate_near_cap",
                "message": f"Whole-bag rounding pushes {p['name']} slightly above {cap_ha:.0f} kg/ha practical limit.",
                "provenance": "knowledge_base",
            })

        if float(p.get("c_n_ratio", 18.0)) > warn_cfg["high_cn_ratio"]:
            warnings.append({
                "severity": "medium",
                "code": "high_cn_ratio",
                "message": f"{p['name']} has high C:N ({p['c_n_ratio']}:1 > 30:1), which can temporarily immobilize soil N in early weeks.",
                "provenance": "knowledge_base",
            })

        cost = round(bags * float(p["price_per_bag"]), 2)
        eff_n = actual_rate_ha * (float(p["n_pct"]) / 100.0) * float(avail_cfg["n"])
        eff_p = actual_rate_ha * (float(p["p_pct"]) / 100.0) * float(avail_cfg["p"])
        eff_k = actual_rate_ha * (float(p["k_pct"]) / 100.0) * float(avail_cfg["k"])

        sup_n_ha += eff_n
        sup_p_ha += eff_p
        sup_k_ha += eff_k
        total_bags += bags
        total_kg_plot += actual_kg_plot
        total_cost_inr += cost

        lines.append({
            "product_id": p["id"],
            "name": p["name"],
            "status": p["status"],
            "npk_label": f"{p['n_pct']}-{p['p_pct']}-{p['k_pct']}%",
            "c_n_ratio": p["c_n_ratio"],
            "rate_kg_ha": round(actual_rate_ha, 1),
            "max_practical_kg_ha": cap_ha,
            "kg_for_plot": actual_kg_plot,
            "bag_kg": bag_kg,
            "bags": bags,
            "price_per_bag_inr": p["price_per_bag"],
            "price_updated_at": p["price_updated_at"],
            "cost_inr": cost,
            "cost_formatted": format_inr(cost),
        })

    # If pure 100% organic hit rate caps with a remaining nutrient gap, warn transparently
    gap_n = round(target_n_ha - sup_n_ha, 1)
    gap_p = round(target_p_ha - sup_p_ha, 1)
    gap_k = round(target_k_ha - sup_k_ha, 1)
    if max(gap_n, gap_p, gap_k) > 10.0:
        warnings.append({
            "severity": "info",
            "code": "organic_rate_cap_gap",
            "message": f"Remaining nutrient gap exists ({gap_n:+.1f} N, {gap_p:+.1f} P2O5, {gap_k:+.1f} K2O kg/ha) because ICAR practical application caps prevent excessive manure dumping. Consider Integrated Nutrient Management (25-75% organic share) or supplemental biofertilizers/green manuring.",
            "provenance": "knowledge_base",
        })

    balance = {
        "N": {
            "target_kg_ha": target_n_ha,
            "supplied_kg_ha": round(sup_n_ha, 1),
            "gap_or_surplus_kg_ha": round(sup_n_ha - target_n_ha, 1),
            "target_plot_kg": round(target_n_ha * ha, 1),
            "supplied_plot_kg": round(sup_n_ha * ha, 1),
        },
        "P2O5": {
            "target_kg_ha": target_p_ha,
            "supplied_kg_ha": round(sup_p_ha, 1),
            "gap_or_surplus_kg_ha": round(sup_p_ha - target_p_ha, 1),
            "target_plot_kg": round(target_p_ha * ha, 1),
            "supplied_plot_kg": round(sup_p_ha * ha, 1),
        },
        "K2O": {
            "target_kg_ha": target_k_ha,
            "supplied_kg_ha": round(sup_k_ha, 1),
            "gap_or_surplus_kg_ha": round(sup_k_ha - target_k_ha, 1),
            "target_plot_kg": round(target_k_ha * ha, 1),
            "supplied_plot_kg": round(sup_k_ha * ha, 1),
        },
    }

    return {
        "provenance": "computed",
        "crop_id": crop_id,
        "source_type": source_type,
        "stage": stage,
        "organic_share_pct": organic_share_pct,
        "area": {"area_m2": round(area_m2, 2), "hectares": round(ha, 4), "acres": round(acres, 3)},
        "products": lines,
        "totals": {
            "bags": total_bags,
            "kg": round(total_kg_plot, 1),
            "cost_inr": round(total_cost_inr, 2),
            "cost_formatted": format_inr(total_cost_inr),
        },
        "nutrient_balance": balance,
        "warnings": warnings,
        "how_we_calculated": {
            "crop_target_source_name": base["source_name"],
            "crop_target_source_url": base["source_url"],
            "soil_adjustment": adj_cfg,
            "first_season_availability": consts["first_season_availability"],
            "rate_caps": consts["practical_rate_caps_kg_ha"],
            "stage_split_pct": {"N": round(n_stage * 100), "P2O5": round(p_stage * 100), "K2O": round(k_stage * 100)},
        },
        "safety_and_application_notes": (
            "Incorporate solid manures evenly into moist soil 7-15 days before sowing or around active root drip zone. "
            "Avoid mixing biofertilizers directly with ash or chemical sprays. Store bags dry away from children."
        ),
    }
