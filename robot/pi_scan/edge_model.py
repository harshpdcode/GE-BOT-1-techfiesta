"""Offline inference using the GE-BOT-1 ONNX assets and preprocessing metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort
import cv2
from PIL import Image


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exp = np.exp(shifted)
    return exp / np.sum(exp)


class EdgeLeafModel:
    def __init__(self, model_dir: Path) -> None:
        self.model_dir = model_dir
        self.class_meta = json.loads((model_dir / "classes.json").read_text(encoding="utf-8"))
        self.gate_meta = json.loads((model_dir / "crop_gate.json").read_text(encoding="utf-8"))
        self.thresholds = json.loads((model_dir / "thresholds.json").read_text(encoding="utf-8"))
        advice_path = model_dir / "scan_advice.json"
        self.advice = json.loads(advice_path.read_text(encoding="utf-8")) if advice_path.is_file() else {"classes": {}, "crops": {}}
        disease_path = model_dir / "classifier.onnx"
        gate_path = model_dir / "crop_gate.onnx"
        if not disease_path.is_file() or not gate_path.is_file():
            raise FileNotFoundError("Model files missing. See README.md section 'Model files'.")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.disease = ort.InferenceSession(str(disease_path), sess_options=options, providers=["CPUExecutionProvider"])
        self.crop_gate = ort.InferenceSession(str(gate_path), sess_options=options, providers=["CPUExecutionProvider"])

    @staticmethod
    def _quality(image_path: Path) -> dict[str, Any]:
        bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if bgr is None or bgr.size == 0:
            return {"ok": False, "reason": "unreadable_image", "message": "Camera image could not be read."}
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(gray.mean())
        hsv = cv2.cvtColor(cv2.resize(bgr, (256, 256)), cv2.COLOR_BGR2HSV)
        h, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        skin = (h >= 3) & (h <= 35) & (sat >= 25) & (sat <= 190) & (val >= 55)
        plant = (
            ((h >= 36) & (h <= 158) & (sat >= 32) & (val >= 28))
            | ((h >= 22) & (h < 36) & (sat >= 140) & (val >= 45))
        ) & (~skin)
        leaf_pct = float(plant.mean() * 100.0)
        center_pct = float(plant[51:204, 51:204].mean() * 100.0)
        skin_pct = float(skin.mean() * 100.0)
        base = {"blur_score": round(blur, 2), "brightness": round(brightness, 2), "leaf_coverage_pct": round(leaf_pct, 2), "center_leaf_coverage_pct": round(center_pct, 2)}
        if leaf_pct < 12.0 or center_pct < 10.0 or (skin_pct > 24.0 and center_pct < 40.0):
            return {"ok": False, "reason": "not_a_leaf", **base, "message": "No clear crop leaf was confirmed in the center; frame one supported leaf closely."}
        if blur < 35.0:
            return {"ok": False, "reason": "too_blurry", **base, "message": "The image is too blurry; steady the camera and retake."}
        if brightness < 35.0 or brightness > 235.0:
            return {"ok": False, "reason": "poor_exposure", **base, "message": "The image is too dark or overexposed; retake in even daylight."}
        return {"ok": True, "reason": "ok", **base}

    @staticmethod
    def _tensor(image: Image.Image, size: int, mean: list[float], std: list[float], center_crop: bool) -> np.ndarray:
        rgb = image.convert("RGB")
        if center_crop:
            width, height = rgb.size
            scale = 256.0 / min(width, height)
            resized = rgb.resize((int(round(width * scale)), int(round(height * scale))), Image.Resampling.BILINEAR)
            left = (resized.width - size) // 2
            top = (resized.height - size) // 2
            rgb = resized.crop((left, top, left + size, top + size))
        else:
            rgb = rgb.resize((size, size), Image.Resampling.BILINEAR)
        arr = np.asarray(rgb, dtype=np.float32) / 255.0
        arr = (arr - np.asarray(mean, dtype=np.float32)) / np.asarray(std, dtype=np.float32)
        return np.transpose(arr, (2, 0, 1))[None].astype(np.float32)

    def predict(self, image_path: Path, expected_crop_id: str | None = None) -> dict[str, Any]:
        quality = self._quality(image_path)
        if not quality["ok"]:
            return {"status": "capture_rejected", "crop_id": None, "quality": quality, "message": quality["message"]}
        with Image.open(image_path) as image:
            image.verify()
        with Image.open(image_path) as image:
            gate_input = self._tensor(
                image,
                int(self.gate_meta.get("input_size", 224)),
                self.gate_meta["mean"],
                self.gate_meta["std"],
                center_crop=False,
            )
            disease_input = self._tensor(
                image,
                int(self.class_meta.get("input_size", 224)),
                self.class_meta["mean"],
                self.class_meta["std"],
                center_crop=True,
            )

        gate_classes = self.gate_meta["classes"]
        gate_logits = self.crop_gate.run(["logits"], {"input": gate_input})[0][0]
        gate_probs = _softmax(gate_logits)
        gate_idx = int(np.argmax(gate_probs))
        gate_crop = str(gate_classes[gate_idx])
        gate_conf = float(gate_probs[gate_idx])
        gate_cutoff = float(self.gate_meta.get("confidence_threshold", 0.68))
        supported = set(self.gate_meta.get("supported_crop_ids", []))

        if expected_crop_id and expected_crop_id not in supported:
            return {"status": "unsupported_crop_configuration", "crop_id": None, "message": f"No on-device disease model is configured for '{expected_crop_id}'."}

        if gate_crop == self.gate_meta.get("unsupported_label", "unsupported_plant") or gate_conf < gate_cutoff:
            # Retain the crop selected by GPS/plot as context, but never use it
            # to override a failed image crop gate or produce a forced disease.
            crop_context = self.advice.get("crops", {}).get(expected_crop_id, {}).get("name") if expected_crop_id else None
            return {
                "status": "crop_unverified",
                "crop_id": None,
                "selected_plot_crop_context": crop_context,
                "crop_gate_label": gate_crop,
                "crop_gate_confidence": round(gate_conf, 4),
                "crop_gate_threshold": gate_cutoff,
                "message": "The on-device crop check could not verify a supported crop; no disease label was produced.",
            }

        if expected_crop_id and gate_crop != expected_crop_id:
            return {
                "status": "crop_mismatch",
                "crop_id": gate_crop,
                "expected_crop_id": expected_crop_id,
                "crop_gate_confidence": round(gate_conf, 4),
                "message": f"The crop check says {gate_crop}, but this stop is configured for {expected_crop_id}.",
            }

        crop_id = expected_crop_id or gate_crop
        classes = self.class_meta["classes"]
        crop_indices = self.class_meta.get("crop_to_indices", {}).get(crop_id)
        if not crop_indices:
            return {"status": "unsupported_crop_configuration", "crop_id": crop_id, "message": "The on-device disease model has no disease labels for this crop."}

        logits = self.disease.run(["logits"], {"input": disease_input})[0][0]
        temperature = float(self.class_meta.get("temperature", self.thresholds.get("temperature", 1.0)))
        probs = _softmax(logits / max(temperature, 1e-3))
        oos_label = "not_a_leaf_or_unclear"
        oos_probability = float(probs[classes.index(oos_label)]) if oos_label in classes else 0.0
        oos_cutoff = float(self.thresholds.get("out_of_scope_probability", 0.15))
        if oos_probability >= oos_cutoff:
            crop_name = self.advice.get("crops", {}).get(crop_id, {}).get("name", crop_id.title())
            return {
                "status": "crop_unverified",
                "crop_id": None,
                "selected_plot_crop_context": crop_name,
                "crop_gate_label": gate_crop,
                "crop_gate_confidence": round(gate_conf, 4),
                "out_of_scope_probability": round(oos_probability, 4),
                "message": "The disease model's out-of-scope signal was high; no disease label was produced.",
            }
        allowed = set(int(i) for i in crop_indices)
        masked = np.full_like(probs, -1e9)
        for idx in allowed:
            masked[idx] = probs[idx]
        conditioned = _softmax(masked)
        order = np.argsort(conditioned)[::-1]
        first = int(order[0])
        second = int(order[1]) if len(order) > 1 else first
        confidence = float(conditioned[first])
        margin = confidence - float(conditioned[second])
        likely_conf = float(self.thresholds.get("likely_conf", 0.80))
        likely_margin = float(self.thresholds.get("likely_margin", 0.15))
        possible_conf = float(self.thresholds.get("possible_conf", 0.55))
        possible_margin = float(self.thresholds.get("possible_margin", 0.08))
        if confidence >= likely_conf and margin >= likely_margin:
            status = "likely"
        elif confidence >= possible_conf and margin >= possible_margin:
            status = "possible"
        else:
            status = "uncertain"
        class_advice = self.advice.get("classes", {}).get(str(classes[first]), {})
        crop_info = self.advice.get("crops", {}).get(crop_id, {})
        actions = class_advice.get("actions", [])
        # Only show condition-specific intervention content when the calibrated
        # classifier clears its stricter likely threshold and margin. A possible
        # or uncertain result must not drive chemical or disease-specific action.
        recommendations = actions if status == "likely" else []
        return {
            "status": status,
            "crop_id": crop_id,
            "crop_name": crop_info.get("name", crop_id.title()),
            "quality": quality,
            "class_id": str(classes[first]),
            "condition_name": class_advice.get("condition_name", str(classes[first]).split("__", 1)[-1].replace("_", " ").title()),
            "symptoms_reference": class_advice.get("symptoms"),
            "confidence": round(confidence, 4),
            "margin": round(margin, 4),
            "crop_gate_confidence": round(gate_conf, 4),
            "top_predictions": [
                {
                    "class_id": str(classes[int(i)]),
                    "condition_name": self.advice.get("classes", {}).get(str(classes[int(i)]), {}).get("condition_name", str(classes[int(i)]).split("__", 1)[-1].replace("_", " ").title()),
                    "confidence": round(float(conditioned[int(i)]), 4),
                }
                for i in order[:3]
            ],
            "recommendations": recommendations,
            "guidance_source": class_advice.get("source_url") if recommendations else None,
            "message": (
                "Likely visual match. Follow the listed source guidance and confirm chemical product labels with a local agricultural expert."
                if status == "likely" and recommendations
                else "The model is not confident enough for disease-specific treatment advice. Retake a close leaf photo or ask an agricultural expert."
                if status != "likely"
                else "The leaf appears healthy. Continue routine crop scouting; the model can miss symptoms not visible in this photo."
                if str(classes[first]).endswith("__healthy")
                else "The model found a likely visual match, but this condition has no verified treatment entry in the bundled guide. Ask an agricultural expert before treatment."
            ),
        }
