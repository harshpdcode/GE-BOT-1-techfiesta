"""Heuristic leaf lesion-area severity estimator and image quality gate."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter


def _rgb_image(bgr: np.ndarray) -> Image.Image:
    return Image.fromarray(np.asarray(bgr[:, :, ::-1], dtype=np.uint8), mode="RGB")


def check_image_quality(bgr: np.ndarray) -> dict:
    """Assess blur (Laplacian variance), exposure, and green-leaf coverage."""
    if bgr is None or bgr.size == 0:
        return {"ok": False, "reason": "unreadable_image", "blur_score": 0.0, "brightness": 0.0, "leaf_coverage_pct": 0.0}

    gray = np.asarray(_rgb_image(bgr).convert("L"), dtype=np.float32)
    laplacian = (
        gray[1:-1, :-2] + gray[1:-1, 2:] + gray[:-2, 1:-1] + gray[2:, 1:-1]
        - 4.0 * gray[1:-1, 1:-1]
    )
    blur_score = float(laplacian.var()) if laplacian.size else 0.0
    brightness = float(gray.mean())

    hsv = np.asarray(_rgb_image(bgr).convert("HSV"), dtype=np.uint8)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    # Pillow hue is 0..255; convert the prior OpenCV hue range (0..179) proportionally.
    foliage_mask = (h >= 14) & (h <= 135) & (s >= 25) & (v >= 25)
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

    hsv = np.asarray(_rgb_image(bgr).resize((256, 256)).convert("HSV"), dtype=np.uint8)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Healthy green leaf pixels (H: 34..90 in OpenCV 0..179 scale, S>=35, V>=30)
    green_mask = (h >= 48) & (h <= 131) & (s >= 35) & (v >= 30)
    # Symptomatic lesion/chlorosis/rust/necrotic tissue on leaf:
    # yellow/orange/brown/dark-necrotic with saturation or dark value inside plant region
    yellow_brown_mask = (h >= 7) & (h < 48) & (s >= 35) & (v >= 25)
    # Dark necrotic spots inside leaf interior (morphological close fills interior holes without expanding border)
    foliage_pixels = ((green_mask | yellow_brown_mask).astype(np.uint8) * 255)
    foliage_image = Image.fromarray(foliage_pixels, mode="L")
    foliage_union = np.asarray(
        foliage_image.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.MinFilter(15))
    ) > 0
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
