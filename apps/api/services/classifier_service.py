"""ONNX Runtime leaf disease classifier, calibration, quality gate, and severity wrapper."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
import yaml
from PIL import Image

from apps.api.config import get_settings
from ml.severity import check_image_quality, estimate_severity


def _softmax(logits: np.ndarray) -> np.ndarray:
    e = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


class ClassifierService:
    def __init__(self, ml_dir: Path | None = None) -> None:
        settings = get_settings()
        self.ml_dir = ml_dir or settings.ml_dir
        self.model_loaded = False
        self.status_message = "model not trained yet"
        self.session: ort.InferenceSession | None = None
        self.classes_meta: dict[str, Any] = {}
        self.thresholds: dict[str, Any] = {
            "likely_conf": 0.80,
            "likely_margin": 0.15,
            "possible_conf": 0.55,
            "possible_margin": 0.08,
            "temperature": 1.0,
        }
        self.class_to_threat: dict[str, str | None] = {}
        self._load()

    def _load(self) -> None:
        onnx_path = self.ml_dir / "models" / "classifier.onnx"
        classes_path = self.ml_dir / "models" / "classes.json"
        thresholds_path = self.ml_dir / "reports" / "thresholds.json"
        taxonomy_path = self.ml_dir / "taxonomy.yaml"

        if taxonomy_path.exists():
            tax = yaml.safe_load(taxonomy_path.read_text(encoding="utf-8"))
            self.class_to_threat = tax.get("class_to_threat_id", {})

        if not (onnx_path.exists() and classes_path.exists()):
            self.model_loaded = False
            self.status_message = "model not trained yet"
            return

        self.classes_meta = json.loads(classes_path.read_text(encoding="utf-8"))
        if thresholds_path.exists():
            self.thresholds = json.loads(thresholds_path.read_text(encoding="utf-8"))

        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.model_loaded = True
        self.status_message = f"ready ({self.classes_meta.get('arch', 'onnx')}, {len(self.classes_meta.get('classes', []))} classes)"

    def _preprocess(self, image_path: Path) -> tuple[np.ndarray, np.ndarray]:
        with Image.open(image_path) as im:
            rgb = im.convert("RGB")
            bgr = np.asarray(rgb, dtype=np.uint8)[:, :, ::-1].copy()
            w, h = rgb.size
            size = int(self.classes_meta.get("input_size", 224))
            scale = 256.0 / min(w, h)
            nw, nh = int(round(w * scale)), int(round(h * scale))
            img_r = rgb.resize((nw, nh), Image.BILINEAR)
            left = (nw - size) // 2
            top = (nh - size) // 2
            img_c = img_r.crop((left, top, left + size, top + size))
            mean = np.array(self.classes_meta.get("mean", [0.485, 0.456, 0.406]), dtype=np.float32)
            std = np.array(self.classes_meta.get("std", [0.229, 0.224, 0.225]), dtype=np.float32)
            arr = (np.asarray(img_c, dtype=np.float32) / 255.0 - mean) / std
            tensor = np.transpose(arr, (2, 0, 1))[None, ...].astype(np.float32)
        return tensor, bgr

    def analyze_image(self, image_path: Path, crop_id: str | None = None, bypass_quality_gate: bool = False) -> dict[str, Any]:
        with Image.open(image_path) as im:
            bgr = np.asarray(im.convert("RGB"), dtype=np.uint8)[:, :, ::-1].copy()
        quality = check_image_quality(bgr)
        if not quality["ok"] and (not bypass_quality_gate or quality.get("reason") == "not_a_leaf"):
            return {
                "model_loaded": self.model_loaded,
                "status_message": self.status_message,
                "quality": quality,
                "predictions": [],
                "top1_prob": 0.0,
                "margin": 0.0,
                "severity": {"lesion_pct": 0.0, "bucket": "unknown", "leaf_coverage_pct": quality["leaf_coverage_pct"], "note": "estimate from this photo"},
                "out_of_scope": False,
            }

        if not self.model_loaded or self.session is None:
            sev = estimate_severity(bgr, is_healthy=False)
            return {
                "model_loaded": False,
                "status_message": "model not trained yet",
                "quality": quality,
                "predictions": [],
                "top1_prob": 0.0,
                "margin": 0.0,
                "severity": sev,
                "out_of_scope": True,
            }

        tensor, bgr = self._preprocess(image_path)
        logits = self.session.run(["logits"], {"input": tensor})[0][0]
        temp = float(self.classes_meta.get("temperature", self.thresholds.get("temperature", 1.0)))
        scaled_logits = logits / max(temp, 1e-3)

        classes: list[str] = self.classes_meta["classes"]
        crop_to_indices: dict[str, list[int]] = self.classes_meta.get("crop_to_indices", {})

        # First compute unconstrained probabilities to detect explicit out-of-scope 'not_a_leaf_or_unclear'
        full_probs = _softmax(scaled_logits)
        oos_idx = classes.index("not_a_leaf_or_unclear") if "not_a_leaf_or_unclear" in classes else -1
        oos_prob = float(full_probs[oos_idx]) if oos_idx >= 0 else 0.0

        # Crop-aware masking when farmer selects a trained crop
        masked_logits = scaled_logits.copy()
        if crop_id and crop_id in crop_to_indices:
            allowed = set(crop_to_indices[crop_id])
            if oos_idx >= 0:
                allowed.add(oos_idx)
            for idx in range(len(classes)):
                if idx not in allowed:
                    masked_logits[idx] = -1e9

        probs = _softmax(masked_logits)
        order = np.argsort(probs)[::-1]
        top3 = []
        for idx in order[:3]:
            cname = classes[int(idx)]
            inferred_crop = cname.split("__")[0] if "__" in cname else None
            is_healthy = cname.endswith("__healthy")
            threat_id = self.class_to_threat.get(cname)
            top3.append({
                "class_id": cname,
                "crop_id": inferred_crop,
                "threat_id": threat_id,
                "is_healthy": is_healthy,
                "probability": round(float(probs[int(idx)]), 4),
            })

        top1_prob = float(probs[order[0]])
        top2_prob = float(probs[order[1]]) if len(order) > 1 else 0.0
        margin = round(top1_prob - top2_prob, 4)
        top1_is_healthy = bool(top3[0]["is_healthy"]) if top3 else False
        # This threshold is calibrated on the held-out validation split and is
        # stored beside the model. A softer OOD probability gate catches more
        # unsupported plant leaves than argmax alone, while validation keeps
        # the supported-crop false-reject rate bounded.
        oos_threshold = float(self.thresholds.get("out_of_scope_probability", 0.20))
        is_oos = (top3[0]["class_id"] == "not_a_leaf_or_unclear") or (oos_prob >= oos_threshold)

        # An OOD output must never be rendered as a crop disease candidate.
        # Treat it as a capture rejection so downstream guidance and severity
        # are withheld instead of showing the nearest disease class.
        if is_oos:
            quality = {
                **quality,
                "ok": False,
                "reason": "not_a_leaf",
                "tip": "We could not confirm a clear leaf in this photo. Frame one crop leaf closely in daylight, then try again.",
            }
            return {
                "model_loaded": True,
                "status_message": self.status_message,
                "quality": quality,
                "predictions": [],
                "top1_prob": 0.0,
                "margin": 0.0,
                "severity": {"lesion_pct": 0.0, "bucket": "unknown", "leaf_coverage_pct": quality["leaf_coverage_pct"], "note": "estimate from this photo"},
                "out_of_scope": True,
                "thresholds": self.thresholds,
            }

        severity = estimate_severity(bgr, is_healthy=top1_is_healthy)
        return {
            "model_loaded": True,
            "status_message": self.status_message,
            "quality": quality,
            "predictions": top3,
            "top1_prob": round(top1_prob, 4),
            "margin": margin,
            "severity": severity,
            "out_of_scope": is_oos,
            "thresholds": self.thresholds,
        }


_classifier: ClassifierService | None = None


def get_classifier_service() -> ClassifierService:
    global _classifier
    if _classifier is None:
        _classifier = ClassifierService()
    return _classifier
