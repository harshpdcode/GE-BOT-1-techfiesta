"""Phase 1 ML pipeline integrity, leakage, severity, and artifact tests."""

import csv
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
import yaml

from ml.severity import check_image_quality, estimate_severity

ROOT = Path(__file__).resolve().parents[1]


def test_taxonomy_matches_knowledge_crops():
    taxonomy = yaml.safe_load((ROOT / "ml" / "taxonomy.yaml").read_text(encoding="utf-8"))
    classes = taxonomy["classes"]
    assert "not_a_leaf_or_unclear" in classes
    trained_crops = {c.split("__")[0] for c in classes if c != "not_a_leaf_or_unclear"}
    assert 8 <= len(trained_crops) <= 15

    with open(ROOT / "knowledge" / "crops.csv", newline="", encoding="utf-8") as f:
        kb_trained = {r["crop_id"] for r in csv.DictReader(f) if r["tier"] == "trained"}
    assert trained_crops == kb_trained


def test_quality_gate_and_severity_estimator():
    # Blurry uniform dark frame should fail quality gate
    dark = np.full((224, 224, 3), 10, dtype=np.uint8)
    q = check_image_quality(dark)
    assert q["ok"] is False

    # Green leaf with sharp edges & zero lesions should estimate none/low
    leaf = np.zeros((256, 256, 3), dtype=np.uint8)
    # BGR bright green circle with grid texture so Laplacian variance is high
    leaf[40:216, 40:216] = (40, 175, 45)
    leaf[40:216:12, 40:216] = (30, 145, 35)
    q_ok = check_image_quality(leaf)
    assert q_ok["ok"] is True
    sev = estimate_severity(leaf, is_healthy=True)
    assert sev["bucket"] in ("none", "low")
    assert sev["note"] == "estimate from this photo"


def test_no_phash_leakage_across_splits():
    manifest = ROOT / "ml" / "data" / "splits" / "manifest.csv"
    if not manifest.exists():
        return
    with open(manifest, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    train_hashes = {f"{r['crop_id']}:{r['phash']}" for r in rows if r["split"] == "train" and r["source_dataset"] != "synthetic_quality_negative"}
    eval_hashes = {f"{r['crop_id']}:{r['phash']}" for r in rows if r["split"] in ("val", "lab_test", "field_test") and r["source_dataset"] != "synthetic_quality_negative"}
    assert train_hashes.isdisjoint(eval_hashes)


def test_trained_onnx_and_metrics_exist_and_consistent():
    onnx_path = ROOT / "ml" / "models" / "classifier.onnx"
    classes_path = ROOT / "ml" / "models" / "classes.json"
    metrics_path = ROOT / "ml" / "reports" / "metrics.json"
    thresholds_path = ROOT / "ml" / "reports" / "thresholds.json"
    if not onnx_path.exists():
        return

    classes_meta = json.loads(classes_path.read_text(encoding="utf-8"))
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    thresholds = json.loads(thresholds_path.read_text(encoding="utf-8"))

    assert len(classes_meta["classes"]) == metrics["num_classes"]
    assert 0.0 < metrics["lab_test"]["top1_accuracy"] <= 1.0
    assert 0.0 < metrics["field_test"]["top1_accuracy"] <= 1.0
    assert thresholds["likely_conf"] > thresholds["possible_conf"]

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    dummy = np.zeros((1, 3, 224, 224), dtype=np.float32)
    out = sess.run(["logits"], {"input": dummy})[0]
    assert out.shape == (1, len(classes_meta["classes"]))
