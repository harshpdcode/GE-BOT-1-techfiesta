"""Re-evaluate the exported crop gate on manifest holdout partitions."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "ml/models"
MANIFEST = ROOT / "ml/data/splits/manifest.csv"
REPORT = ROOT / "ml/reports/crop_gate_report.json"


def metrics(probs: np.ndarray, labels: np.ndarray, classes: list[str], threshold: float) -> dict:
    if not len(labels):
        return {"samples": 0}
    unknown_idx = classes.index("unsupported_plant")
    pred, confidence = probs.argmax(1), probs.max(1)
    accepted = (pred != unknown_idx) & (confidence >= threshold)
    supported, unknown = labels != unknown_idx, labels == unknown_idx
    accepted_supported = accepted & supported
    return {
        "samples": int(len(labels)),
        "accuracy_all": round(float((pred == labels).mean()), 4),
        "supported_crop_accuracy": round(float((pred[supported] == labels[supported]).mean()), 4) if supported.any() else None,
        "unsupported_recall": round(float((pred[unknown] == unknown_idx).mean()), 4) if unknown.any() else None,
        "unsupported_rejection_rate": round(float((~accepted[unknown]).mean()), 4) if unknown.any() else None,
        "accepted_supported_accuracy": round(float((pred[accepted_supported] == labels[accepted_supported]).mean()), 4) if accepted_supported.any() else None,
        "accepted_supported_coverage": round(float(accepted_supported.sum() / max(1, supported.sum())), 4),
        "threshold_rejection_rate": round(float((~accepted).mean()), 4),
    }


def main() -> int:
    meta = json.loads((MODEL_DIR / "crop_gate.json").read_text(encoding="utf-8"))
    classes = meta["classes"]
    crop_set = set(meta["supported_crop_ids"])
    threshold = float(meta["confidence_threshold"])
    with MANIFEST.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    session = ort.InferenceSession(str(MODEL_DIR / "crop_gate.onnx"), providers=["CPUExecutionProvider"])
    mean = np.asarray(meta["mean"], dtype=np.float32)
    std = np.asarray(meta["std"], dtype=np.float32)
    output: dict[str, dict] = {}
    for split in ("val", "lab_test", "field_test"):
        subset = [r for r in rows if r["split"] == split]
        inputs: list[np.ndarray] = []
        targets: list[str] = []
        sources: list[str] = []
        for row in subset:
            crop_id = row.get("crop_id", "").strip().lower()
            targets.append(crop_id if crop_id in crop_set else "unsupported_plant")
            sources.append(row["source_dataset"])
            with Image.open(ROOT / row["filepath"]) as im:
                image = np.asarray(im.convert("RGB").resize((224, 224), Image.BILINEAR), dtype=np.float32) / 255.0
            inputs.append(np.transpose((image - mean) / std, (2, 0, 1)))
        logits = []
        for start in range(0, len(inputs), 32):
            logits.append(session.run(["logits"], {"input": np.asarray(inputs[start : start + 32], dtype=np.float32)})[0])
        values = np.concatenate(logits, axis=0)
        values -= values.max(axis=1, keepdims=True)
        probs = np.exp(values)
        probs /= probs.sum(axis=1, keepdims=True)
        labels = np.asarray([classes.index(v) for v in targets], dtype=np.int64)
        output[split] = metrics(probs, labels, classes, threshold)
        output[split]["source_counts"] = dict(Counter(sources))
        output[split]["source_metrics"] = {}
        for source in sorted(set(sources)):
            mask = np.asarray(sources) == source
            output[split]["source_metrics"][source] = metrics(probs[mask], labels[mask], classes, threshold)

    output["threshold"] = threshold
    REPORT.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
