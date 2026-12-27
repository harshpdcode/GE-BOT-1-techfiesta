"""Explainable crop-disease and early-warning fusion engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
from PIL import Image
from sqlalchemy.orm import Session

from apps.api.services.classifier_service import get_classifier_service
from apps.api.services.community_service import compute_neighbour_signal
from apps.api.services.gemini_service import get_gemini_service
from apps.api.services.knowledge_service import get_knowledge_store
from apps.api.services.weather_service import evaluate_weather_risk
from ml.severity import check_image_quality, estimate_severity


def current_indian_season(month: int | None = None) -> str:
    m = month or datetime.now(timezone.utc).month
    if 6 <= m <= 10:
        return "Kharif"
    if m >= 10 or m <= 3:
        return "Rabi"
    return "Zaid"


def evaluate_stage_and_season(crop_id: str | None, stage: str, threat_id: str | None, state: str | None = None) -> dict[str, Any]:
    kb = get_knowledge_store()
    kb.ensure_loaded()
    season_now = current_indian_season()
    stage_susceptible = 0.45
    stage_reason = None
    if threat_id and threat_id in kb.threats:
        stages_str = kb.threats[threat_id].get("susceptible_stages", "")
        stages_list = [s.strip().lower() for s in stages_str.split(";") if s.strip()]
        if stage.lower() in stages_list:
            stage_susceptible = 0.85
            stage_reason = f"Crop is at {stage}, a sensitive growth stage"
        elif stages_list:
            stage_susceptible = 0.35

    season_fit = 0.5
    season_reason = None
    if crop_id:
        rows = [r for r in kb.crop_seasons if r["crop_id"] == crop_id and (not state or r["state"].lower() == state.lower())]
        if any(season_now.lower() in r["season"].lower() or "perennial" in r["season"].lower() for r in rows):
            season_fit = 0.85
            season_reason = f"{season_now} aligns with the regional {crop_id} crop calendar"

    return {
        "stage_susceptibility": stage_susceptible,
        "season_fit": season_fit,
        "season_now": season_now,
        "stage_reason": stage_reason,
        "season_reason": season_reason,
    }


def make_decision(
    db: Session,
    *,
    image_path,
    crop_id: str | None,
    stage: str,
    lat: float | None,
    lon: float | None,
    state: str | None,
    language: str,
    symptom_answers: dict[str, Any],
    weather_payload: dict[str, Any],
    ask_expert: bool = False,
    bypass_quality_gate: bool = False,
    classifier_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Single explainable fusion pipeline producing decision_state, reasons, solutions, and escalation flags."""
    kb = get_knowledge_store()
    kb.ensure_loaded()
    clf = get_classifier_service()
    gemini = get_gemini_service()

    crop_record = kb.crops.get(crop_id) if crop_id else None
    tier = crop_record["tier"] if crop_record else "trained"

    if classifier_override is not None:
        cv_res = classifier_override
    elif tier == "advisory":
        # Advisory-tier crops (for example wheat) are present in the crop
        # catalogue but do not have disease classes in the trained CNN. Do not
        # send them through the trained-crop gate: that gate can only return
        # "unsupported plant" and used to prevent the safer expert-advisory
        # path below from ever running. Apply only generic capture-quality
        # checks here; never use the CNN's nearest disease class as evidence.
        with Image.open(image_path) as image:
            bgr = np.asarray(image.convert("RGB"), dtype=np.uint8)[:, :, ::-1].copy()
        quality = check_image_quality(bgr)
        cv_res = {
            "model_loaded": clf.model_loaded,
            "status_message": "advisory crop; disease classifier not trained for this crop",
            "quality": quality,
            "predictions": [],
            "top1_prob": 0.0,
            "margin": 0.0,
            "severity": estimate_severity(bgr),
            "out_of_scope": False,
        }
    else:
        cv_res = clf.analyze_image(
            image_path, crop_id=crop_id, bypass_quality_gate=bypass_quality_gate
        )
    quality = cv_res["quality"]
    scope_verified_crop_id: str | None = None

    # Even when the pixel heuristic rejects the frame as "not a leaf", ask the
    # scope checker whether it can confidently name an unsupported plant. This
    # lets whole houseplants/tree leaves receive the right localized message.
    if (
        classifier_override is None
        and clf.model_loaded
        and not quality.get("ok", True)
        and quality.get("reason") in ("not_a_leaf", "unsupported_crop")
    ):
        pre_scope_crops = [
            {"crop_id": cid, "name": kb.crops.get(cid, {}).get("common_name_en", cid)}
            for cid in sorted(clf.classes_meta.get("crop_to_indices", {}).keys())
        ]
        pre_scope = gemini.inspect_crop_scope(image_path, pre_scope_crops, language)
        if pre_scope.get("verified_supported_crop") and pre_scope.get("crop_id"):
            verified_crop_id = str(pre_scope["crop_id"])
            if not crop_id or crop_id == verified_crop_id:
                # The global gate is conservative and can reject field photos
                # that still clearly show the selected supported crop. Confirm
                # crop identity independently, then rerun disease inference
                # with classes restricted to that crop and without treating its
                # training-domain OOD score as a crop-identity verdict.
                cv_res = clf.analyze_image(
                    image_path,
                    crop_id=verified_crop_id,
                    bypass_quality_gate=bypass_quality_gate,
                    scope_verified=True,
                )
                quality = cv_res["quality"]
                scope_verified_crop_id = verified_crop_id
            else:
                quality = {
                    **quality,
                    "ok": False,
                    "reason": "crop_mismatch",
                    "detected_plant": pre_scope.get("plant_name"),
                    "scope_confidence": pre_scope.get("confidence", "low"),
                    "tip": "The photo appears to show a different supported crop than the selected plot. Select the correct plot or retake a close photo of the selected crop.",
                }
        elif pre_scope.get("status") == "unsupported":
            quality = {
                **quality,
                "reason": "unsupported_crop",
                "detected_plant": pre_scope.get("plant_name"),
                "scope_confidence": pre_scope.get("confidence", "low"),
            }

    # Step 1: Poor image quality -> retake required
    if not quality.get("ok", True):
        return {
            "tier": tier,
            "decision_state": "retake_required",
            "quality": quality,
            "predictions": [],
            "severity": cv_res["severity"],
            "top_threat": None,
            "risk": {
                "image_evidence": 0.0,
                "weather_favourability": 0.0,
                "stage_susceptibility": 0.0,
                "season_fit": 0.0,
                "neighbour_signal": 0.0,
                "combined_risk_score": 0.0,
                "reasons": [quality.get("tip") or "Image quality check failed; retake a clear daylight leaf photo."],
                "weather": {"attribution": "Weather data by Open-Meteo.com", "validation_status": "not_evaluated"},
            },
            "interventions": [],
            "should_escalate": False,
            "escalation_reason": None,
            "gemini_second_opinion": None,
            "kcc_helpline": kb.helplines.get("kisan_call_centre", {}),
        }

    # A green/leaf-like image and a disease-model score do not prove plant
    # identity. Independently verify that the frame is one leaf from a crop the
    # deployed classifier actually covers before showing disease labels/advice.
    # Fail closed when vision scope verification is unavailable or uncertain.
    if classifier_override is None and clf.model_loaded and tier != "advisory" and not scope_verified_crop_id:
        supported_crop_ids = set(clf.classes_meta.get("crop_to_indices", {}).keys())
        supported_crops = [
            {"crop_id": cid, "name": kb.crops.get(cid, {}).get("common_name_en", cid)}
            for cid in sorted(supported_crop_ids)
        ]
        scope = gemini.inspect_crop_scope(image_path, supported_crops, language)
        selected_crop_supported = not crop_id or crop_id in supported_crop_ids
        selected_crop_matches = not crop_id or scope.get("crop_id") == crop_id
        if not scope.get("verified_supported_crop") or not selected_crop_supported or not selected_crop_matches:
            reason = (
                "crop_mismatch"
                if scope.get("verified_supported_crop") and (not selected_crop_matches or not selected_crop_supported)
                else "unsupported_crop"
                if scope.get("status") == "unsupported"
                else "scope_unverified"
            )
            quality = {
                **quality,
                "ok": False,
                "reason": reason,
                "detected_plant": scope.get("plant_name"),
                "scope_confidence": scope.get("confidence", "low"),
            }
            if reason == "unsupported_crop":
                quality["tip"] = "This photo appears to show a plant outside the crops currently supported by GE-BOT-1. Try a close photo of one leaf from a supported crop. Plant identification is not verified."
            elif reason == "crop_mismatch":
                quality["tip"] = "The crop visible in this photo does not match the selected crop. Select the correct plot or take a close photo of the selected crop's leaf."
            else:
                quality["tip"] = "We could not verify that this is one clear leaf from a crop currently supported by GE-BOT-1. Try a close, well-lit photo of one supported crop leaf."
            return {
                "tier": tier,
                "decision_state": "retake_required",
                "quality": quality,
                "predictions": [],
                "severity": {"lesion_pct": 0.0, "bucket": "unknown", "leaf_coverage_pct": quality.get("leaf_coverage_pct", 0.0), "note": "estimate from this photo"},
                "top_threat": None,
                "risk": {
                    "image_evidence": 0.0,
                    "weather_favourability": 0.0,
                    "stage_susceptibility": 0.0,
                    "season_fit": 0.0,
                    "neighbour_signal": 0.0,
                    "combined_risk_score": 0.0,
                    "reasons": [quality["tip"]],
                    "weather": {"attribution": "Weather data by Open-Meteo.com", "validation_status": "not_evaluated"},
                },
                "interventions": [],
                "should_escalate": False,
                "escalation_reason": None,
                "gemini_second_opinion": None,
                "kcc_helpline": kb.helplines.get("kisan_call_centre", {}),
            }
        # When the farmer did not select a plot/crop, use the independently
        # recognized supported crop to constrain disease classes. Otherwise a
        # different crop's disease can win simply because it is the nearest class.
        if not crop_id and scope.get("crop_id"):
            cv_res = clf.analyze_image(
                image_path,
                crop_id=scope["crop_id"],
                bypass_quality_gate=bypass_quality_gate,
                scope_verified=True,
            )
            quality = cv_res["quality"]
            if not quality.get("ok", True):
                return {
                    "tier": tier,
                    "decision_state": "retake_required",
                    "quality": quality,
                    "predictions": [],
                    "severity": cv_res["severity"],
                    "top_threat": None,
                    "risk": {"image_evidence": 0.0, "weather_favourability": 0.0, "stage_susceptibility": 0.0, "season_fit": 0.0, "neighbour_signal": 0.0, "combined_risk_score": 0.0, "reasons": [quality.get("tip", "Please retake a clear crop-leaf photo.")], "weather": {"attribution": "Weather data by Open-Meteo.com", "validation_status": "not_evaluated"}},
                    "interventions": [],
                    "should_escalate": False,
                    "escalation_reason": None,
                    "gemini_second_opinion": None,
                    "kcc_helpline": kb.helplines.get("kisan_call_centre", {}),
                }

    # Step 2: Advisory-tier crop (honest lower-confidence assistive flow)
    if tier == "advisory" and crop_id:
        # Advisory crops are outside the trained classifier's label set, so its
        # nearest known crop is not reliable evidence of crop identity. Never turn
        # the first knowledge-base row into a diagnosis without crop-specific evidence.
        second_op = dict(gemini.second_opinion_on_image(image_path, crop_id, stage, symptom_answers))
        guessed_crop = str(second_op.get("crop_guess") or "").strip().lower().replace("_", " ")
        normalized_guess = guessed_crop.replace("-", " ")
        recognized_guess = None
        if normalized_guess not in {"", "unknown", "none", "not sure", "uncertain"}:
            for known_crop_id, crop_row in kb.crops.items():
                aliases = [
                    known_crop_id.replace("_", " ").lower(),
                    crop_row.get("common_name_en", "").lower(),
                    crop_row.get("scientific_name", "").lower(),
                    crop_row.get("local_name_en", "").lower(),
                ]
                if any(alias and (normalized_guess == alias or alias in normalized_guess) for alias in aliases):
                    recognized_guess = known_crop_id
                    break
        gemini_crop_mismatch = bool(recognized_guess and recognized_guess != crop_id)
        crop_mismatch = gemini_crop_mismatch
        second_op["crop_mismatch"] = crop_mismatch
        if crop_mismatch:
            second_op["observed_crop"] = kb.get_crop_local_name(recognized_guess, language)

        # Only allow a second-opinion crop guess to surface as a mismatch signal;
        # disease names from an unverified vision response never trigger treatment.
        candidate_threat = None
        tid = None
        weather_eval = evaluate_weather_risk(weather_payload, crop_id=crop_id, threat_id=tid)
        ss = evaluate_stage_and_season(crop_id, stage, tid, state=state)
        neigh = compute_neighbour_signal(db, lat, lon, crop_id, tid)

        reasons = [
            f"{kb.get_crop_local_name(crop_id, language)} is in the advisory tier (not yet covered by the visual classifier; lower confidence, assistive only)"
        ]
        if crop_mismatch:
            observed_crop = second_op.get("observed_crop")
            reasons.insert(0, f"The photo may show {observed_crop}, but the selected crop is {kb.get_crop_local_name(crop_id, language)}. Confirm the crop and scan again; no disease-specific advice was issued.")
        for r in (weather_eval.get("reason"), ss.get("stage_reason"), neigh.get("reason")):
            if r:
                reasons.append(r)

        combined = round(0.45 * weather_eval["weather_favourability"] + 0.30 * ss["stage_susceptibility"] + 0.25 * neigh["score"], 3)
        cautious_steps = []

        return {
            "tier": "advisory",
            "tier_notice": "Lower confidence, assistive guidance only (advisory tier crop).",
            "decision_state": "uncertain" if crop_mismatch else "advisory_only",
            "quality": quality,
            "predictions": [],
            "severity": cv_res["severity"],
            "top_threat": candidate_threat,
            "risk": {
                "image_evidence": 0.0,
                "weather_favourability": weather_eval["weather_favourability"],
                "stage_susceptibility": ss["stage_susceptibility"],
                "season_fit": ss["season_fit"],
                "neighbour_signal": neigh["score"],
                "combined_risk_score": combined,
                "reasons": reasons,
                "weather": weather_eval,
                "neighbour": neigh,
            },
            "interventions": cautious_steps[:3],
            "should_escalate": True,
            "escalation_reason": (
                "Selected crop may not match the photographed leaf. Confirm the crop and scan again."
                if crop_mismatch
                else "Advisory-tier crop — expert verification recommended before chemical sprays."
            ),
            "gemini_second_opinion": second_op,
            "kcc_helpline": kb.helplines.get("kisan_call_centre", {}),
        }

    # Step 3: Trained-tier classifier + calibration + threshold decision states
    preds = cv_res.get("predictions", [])
    top1 = preds[0] if preds else None
    top1_prob = float(cv_res.get("top1_prob", 0.0))
    margin = float(cv_res.get("margin", 0.0))
    th = cv_res.get("thresholds", clf.thresholds)
    likely_conf = float(th.get("likely_conf", 0.80))
    likely_margin = float(th.get("likely_margin", 0.15))
    possible_conf = float(th.get("possible_conf", 0.55))
    possible_margin = float(th.get("possible_margin", 0.08))

    inferred_crop = crop_id or (top1["crop_id"] if top1 else None)
    top_threat_id = top1["threat_id"] if top1 else None
    threat_rec = kb.threats.get(top_threat_id) if top_threat_id else None

    weather_eval = evaluate_weather_risk(weather_payload, crop_id=inferred_crop, threat_id=top_threat_id)
    ss = evaluate_stage_and_season(inferred_crop, stage, top_threat_id, state=state)
    neigh = compute_neighbour_signal(db, lat, lon, inferred_crop, top_threat_id)

    # Combined risk score (transparent linear weights summing to 1.0)
    disease_img_ev = 0.0 if (not top1 or top1["is_healthy"] or cv_res.get("out_of_scope")) else top1_prob
    combined_risk = round(
        0.50 * disease_img_ev
        + 0.25 * weather_eval["weather_favourability"]
        + 0.15 * ss["stage_susceptibility"]
        + 0.10 * max(neigh["score"], 0.2 * ss["season_fit"]),
        3,
    )

    if not cv_res.get("model_loaded", False):
        decision_state = "uncertain"
        reasons = ["Classifier model not trained yet; escalating for expert inspection."]
    elif cv_res.get("out_of_scope") or top1 is None:
        decision_state = "uncertain"
        reasons = ["Photo looks out of scope or unclear (`not_a_leaf_or_unclear`). Retake close to the leaf in daylight."]
    elif top1_prob >= likely_conf and margin >= likely_margin:
        if top1["is_healthy"]:
            if weather_eval["weather_favourability"] >= 0.55 or neigh["outbreak_triggered"]:
                decision_state = "healthy_at_risk"
            else:
                decision_state = "healthy"
        else:
            decision_state = "likely"
        reasons = []
    elif top1_prob >= possible_conf and margin >= possible_margin and not top1["is_healthy"]:
        decision_state = "possible"
        reasons = [f"Moderate visual confidence ({int(top1_prob*100)}%) — verify symptoms before chemical spraying."]
    else:
        decision_state = "uncertain"
        reasons = [f"Low confidence ({int(top1_prob*100)}%) or close top-2 match (margin {margin:.2f})."]

    if top1 and not cv_res.get("out_of_scope"):
        reasons.append(f"Visual leaf evidence: {top1['class_id']} ({int(top1_prob*100)}%)")
    for r in (weather_eval.get("reason"), ss.get("stage_reason"), ss.get("season_reason"), neigh.get("reason")):
        if r:
            reasons.append(r)

    # Escalation triggers (Section 5.2 rule 6)
    is_quarantine = bool(threat_rec and threat_rec.get("is_quarantine_or_notifiable"))
    sev_bucket = cv_res["severity"].get("bucket", "unknown")
    conflicting_top2 = (not top1 or margin < possible_margin) and not (top1 and top1["is_healthy"])
    should_escalate = bool(
        ask_expert
        or decision_state == "uncertain"
        or is_quarantine
        or sev_bucket in ("high", "severe")
        or conflicting_top2
    )
    esc_reason = None
    if is_quarantine:
        esc_reason = f"Quarantine/notifiable threat flagged ({threat_rec['name_en']})."
    elif ask_expert:
        esc_reason = "Farmer requested agricultural expert review."
    elif sev_bucket in ("high", "severe"):
        esc_reason = f"Estimated lesion severity is {sev_bucket} ({cv_res['severity'].get('lesion_pct')}%)."
    elif decision_state == "uncertain":
        esc_reason = "Model uncertainty or unclear image — escalated for human confirmation."

    # Interventions & chemical gating: NO chemical dose until 'likely' (confirmed visual)
    allow_chem = decision_state == "likely"
    interventions: list[dict[str, Any]] = []
    if top_threat_id and decision_state in ("likely", "possible"):
        raw_ivs = kb.get_verified_interventions(top_threat_id, crop_id=inferred_crop, allow_chemical=allow_chem)
        for iv in raw_ivs[:4]:
            iv_copy = dict(iv)
            iv_copy["localized_summary"] = gemini.simplify_recommendation(iv_copy, language)
            interventions.append(iv_copy)
    elif decision_state == "healthy_at_risk" and inferred_crop:
        # Preventive cultural monitoring from top crop threat
        crop_threats = kb.get_crop_threats(inferred_crop)
        if crop_threats:
            preventive_tid = crop_threats[0]["threat_id"]
            raw_ivs = kb.get_verified_interventions(preventive_tid, crop_id=inferred_crop, allow_chemical=False)
            for iv in raw_ivs[:2]:
                iv_copy = dict(iv)
                iv_copy["localized_summary"] = gemini.simplify_recommendation(iv_copy, language)
                interventions.append(iv_copy)

    # Optional Gemini second opinion when uncertain/possible
    second_op = None
    if decision_state in ("uncertain", "possible"):
        second_op = gemini.second_opinion_on_image(image_path, inferred_crop, stage, symptom_answers)

    return {
        "tier": tier,
        "decision_state": decision_state,
        "quality": quality,
        "predictions": preds,
        "severity": cv_res["severity"],
        "top_threat": threat_rec,
        "risk": {
            "image_evidence": round(top1_prob, 4),
            "weather_favourability": weather_eval["weather_favourability"],
            "stage_susceptibility": ss["stage_susceptibility"],
            "season_fit": ss["season_fit"],
            "neighbour_signal": neigh["score"],
            "combined_risk_score": combined_risk,
            "reasons": reasons,
            "weather": weather_eval,
            "neighbour": neigh,
        },
        "interventions": interventions,
        "should_escalate": should_escalate,
        "escalation_reason": esc_reason,
        "gemini_second_opinion": second_op,
        "kcc_helpline": kb.helplines.get("kisan_call_centre", {}),
    }
