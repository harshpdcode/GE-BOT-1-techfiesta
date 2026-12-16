"""Heuristic leaf lesion-area severity estimator and image quality gate."""

from __future__ import annotations

import cv2
import numpy as np


def check_image_quality(bgr: np.ndarray) -> dict:
    """Assess blur (Laplacian variance), exposure, and green-leaf coverage."""
    if bgr is None or bgr.size == 0:
        return {"ok": False, "reason": "unreadable_image", "blur_score": 0.0, "brightness": 0.0, "leaf_coverage_pct": 0.0}

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    # Plant tissue mask (green + yellow/brown foliage hues excluding dark/sky background)
    h, s, v = cv2.split(hsv)
    foliage_mask = (h >= 10) & (h <= 95) & (s >= 25) & (v >= 25)
    leaf_coverage_pct = float(foliage_mask.mean() * 100.0)

    if blur_score < 35.0:
        return {
            "ok": False,
            "reason": "too_blurry",
            "tip": "Hold the phone steady and tap to focus on the leaf.",
            "blur_score": round(blur_score, 2),
            "brightness": round(brightness, 2),
            "leaf_coverage_pct": round(leaf_coverage_pct, 2),
        }
    if brightness < 35.0:
        return {
            "ok": False,
            "reason": "too_dark",
            "tip": "Move to brighter daylight or turn away from heavy shadow.",
            "blur_score": round(blur_score, 2),
            "brightness": round(brightness, 2),
            "leaf_coverage_pct": round(leaf_coverage_pct, 2),
        }
    if brightness > 235.0:
        return {
            "ok": False,
            "reason": "overexposed",
            "tip": "Avoid direct harsh glare on the leaf surface.",
            "blur_score": round(blur_score, 2),
            "brightness": round(brightness, 2),
            "leaf_coverage_pct": round(leaf_coverage_pct, 2),
        }
    if leaf_coverage_pct < 8.0:
        return {
            "ok": False,
            "reason": "low_leaf_coverage",
            "tip": "Move closer so the leaf fills most of the frame.",
            "blur_score": round(blur_score, 2),
            "brightness": round(brightness, 2),
            "leaf_coverage_pct": round(leaf_coverage_pct, 2),
        }

    return {
        "ok": True,
        "reason": "ok",
        "tip": "",
        "blur_score": round(blur_score, 2),
        "brightness": round(brightness, 2),
        "leaf_coverage_pct": round(leaf_coverage_pct, 2),
    }


def estimate_severity(bgr: np.ndarray, is_healthy: bool = False) -> dict:
    """Estimate percentage of visible leaf area affected by lesions/chlorosis.

    Returns buckets: Low (<10%), Moderate (10-25%), High (25-50%), Severe (>50%).
    Always labelled 'estimate from this photo'.
    """
    if bgr is None or bgr.size == 0:
        return {"lesion_pct": 0.0, "bucket": "unknown", "leaf_coverage_pct": 0.0, "note": "estimate from this photo"}

    resized = cv2.resize(bgr, (256, 256))
    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)

    # Healthy green leaf pixels (H: 34..90 in OpenCV 0..179 scale, S>=35, V>=30)
    green_mask = (h >= 34) & (h <= 92) & (s >= 35) & (v >= 30)
    # Symptomatic lesion/chlorosis/rust/necrotic tissue on leaf:
    # yellow/orange/brown/dark-necrotic with saturation or dark value inside plant region
    yellow_brown_mask = (h >= 5) & (h < 34) & (s >= 35) & (v >= 25)
    # Dark necrotic spots inside leaf interior (morphological close fills interior holes without expanding border)
    foliage_union = (
        cv2.morphologyEx(
            (green_mask | yellow_brown_mask).astype(np.uint8),
            cv2.MORPH_CLOSE,
            np.ones((15, 15), np.uint8),
        )
        > 0
    )
    dark_necrotic = foliage_union & (v < 70) & (s < 160) & (~green_mask) & (~yellow_brown_mask)

    lesion_mask = yellow_brown_mask | dark_necrotic
    leaf_mask = green_mask | lesion_mask

    leaf_pixels = int(leaf_mask.sum())
    if leaf_pixels < 200:
        return {
            "lesion_pct": 0.0,
            "bucket": "unknown",
            "leaf_coverage_pct": round(float(leaf_mask.mean() * 100.0), 1),
            "note": "estimate from this photo",
        }

    lesion_pct = float(lesion_mask.sum()) / float(leaf_pixels) * 100.0
    if is_healthy and lesion_pct < 8.0:
        bucket = "none"
    elif lesion_pct < 10.0:
        bucket = "low"
    elif lesion_pct < 25.0:
        bucket = "moderate"
    elif lesion_pct <= 50.0:
        bucket = "high"
    else:
        bucket = "severe"

    return {
        "lesion_pct": round(lesion_pct, 1),
        "bucket": bucket,
        "leaf_coverage_pct": round(float(leaf_mask.mean() * 100.0), 1),
        "note": "estimate from this photo",
    }
