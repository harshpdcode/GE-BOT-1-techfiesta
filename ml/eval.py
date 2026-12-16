"""Evaluate trained ONNX classifier on held-out lab, external field, and own-field sets.

Generates:
- ml/reports/metrics.json (single source of truth for UI and docs)
- ml/reports/report.md (Checkpoint 1 evaluation artifact)
- ml/reports/confusion_matrix_lab.png, confusion_matrix_field.png
- ml/reports/reliability_diagram.png
- ml/reports/selective_prediction.png
- ml/reports/severity_audit.json
- ml/reports/sample_predictions.json
"""

from __future__ import annotations

import csv
import json
import random
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import onnxruntime as ort
from PIL import Image
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.severity import estimate_severity

MANIFEST_PATH = ROOT / "ml" / "data" / "splits" / "manifest.csv"
OWN_FIELD_DIR = ROOT / "ml" / "data" / "own_field"
MODELS_DIR = ROOT / "ml" / "models"
REPORTS_DIR = ROOT / "ml" / "reports"

AGRONOMIC_PAIR_NOTES = {
    ("tomato__early_blight", "tomato__septoria_leaf_spot"): "Both cause brown necrotic spots on lower tomato leaves; early blight has concentric bull's-eye rings while Septoria shows smaller grey-centred spots.",
    ("tomato__early_blight", "tomato__late_blight"): "Lesions overlap during humid transition periods; late blight expands rapidly with water-soaked margins and white underside sporulation.",
    ("potato__early_blight", "potato__late_blight"): "Co-occurring foliar blights; field lighting/shadows can obscure concentric rings vs water-soaked borders.",
    ("maize__northern_leaf_blight", "maize__gray_leaf_spot"): "Both produce elongated tan-grey leaf lesions between veins; width and margin straightness separate them.",
    ("grape__black_rot", "grape__leaf_blight"): "Necrotic brown leaf spots on grapevine foliage share colour/texture in field shots.",
    ("cotton__alternaria_leaf_spot", "cotton__bacterial_blight"): "Older angular bacterial lesions turn brown and mimic Alternaria necrotic spots.",
}


def preprocess_pil(img: Image.Image, mean: list[float], std: list[float], size: int = 224) -> np.ndarray:
    # Resize shortest side to 256, center crop 224
    w, h = img.size
    scale = 256.0 / min(w, h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    img_r = img.resize((nw, nh), Image.BILINEAR)
    left = (nw - size) // 2
    top = (nh - size) // 2
    img_c = img_r.crop((left, top, left + size, top + size))
    arr = np.asarray(img_c, dtype=np.float32) / 255.0
    arr = (arr - np.array(mean, dtype=np.float32)) / np.array(std, dtype=np.float32)
    arr = np.transpose(arr, (2, 0, 1))[None, ...]
    return arr.astype(np.float32)


def softmax(logits: np.ndarray) -> np.ndarray:
    e = np.exp(logits - logits.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def compute_ece(probs: np.ndarray, labels: np.ndarray, n_bins: int = 15) -> tuple[float, list[dict]]:
    conf = probs.max(axis=1)
    pred = probs.argmax(axis=1)
    acc = (pred == labels).astype(np.float64)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bin_stats = []
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (conf > lo) & (conf <= hi) if i > 0 else (conf >= lo) & (conf <= hi)
        prop = float(mask.mean())
        if prop > 0:
            bin_acc = float(acc[mask].mean())
            bin_conf = float(conf[mask].mean())
            ece += abs(bin_acc - bin_conf) * prop
            bin_stats.append({"bin_mid": round((lo + hi) / 2, 3), "acc": round(bin_acc, 4), "conf": round(bin_conf, 4), "count": int(mask.sum())})
    return float(ece), bin_stats


def eval_split(
    sess: ort.InferenceSession,
    rows: list[dict],
    classes_meta: dict,
    thresholds: dict,
) -> dict:
    class_names: list[str] = classes_meta["classes"]
    class_to_idx = {c: i for i, c in enumerate(class_names)}
    crop_to_indices: dict[str, list[int]] = classes_meta["crop_to_indices"]
    mean = classes_meta["mean"]
    std = classes_meta["std"]
    temp = float(classes_meta["temperature"])
    oos_idx = class_to_idx.get("not_a_leaf_or_unclear", -1)

    logits_list = []
    labels_list = []
    crop_aware_preds = []
    valid_rows = []

    for r in rows:
        p = ROOT / r["filepath"]
        if not p.exists() or r["label"] not in class_to_idx:
            continue
        with Image.open(p) as im:
            x = preprocess_pil(im.convert("RGB"), mean, std, classes_meta["input_size"])
        out = sess.run(["logits"], {"input": x})[0][0]
        logits_list.append(out)
        labels_list.append(class_to_idx[r["label"]])
        valid_rows.append(r)

        # Crop-aware restricted argmax
        crop_id = r["crop_id"]
        if crop_id in crop_to_indices:
            allowed = list(crop_to_indices[crop_id])
            if oos_idx >= 0:
                allowed.append(oos_idx)
            sub_logits = np.full_like(out, -1e9)
            sub_logits[allowed] = out[allowed]
            crop_aware_preds.append(int(sub_logits.argmax()))
        else:
            crop_aware_preds.append(int(out.argmax()))

    if not logits_list:
        return {"n_samples": 0}

    logits = np.stack(logits_list, axis=0)
    labels = np.array(labels_list, dtype=np.int64)
    raw_probs = softmax(logits)
    cal_probs = softmax(logits / temp)

    preds = cal_probs.argmax(axis=1)
    top1 = float(accuracy_score(labels, preds))
    top3_idx = np.argsort(cal_probs, axis=1)[:, -3:]
    top3 = float(np.mean([labels[i] in top3_idx[i] for i in range(len(labels))]))
    crop_aware_top1 = float(accuracy_score(labels, np.array(crop_aware_preds)))

    present_labels = sorted(set(labels.tolist()) | set(preds.tolist()))
    prec_m, rec_m, f1_m, _ = precision_recall_fscore_support(
        labels, preds, labels=present_labels, average="macro", zero_division=0
    )
    _, _, per_cls_f1, per_cls_sup = precision_recall_fscore_support(
        labels, preds, labels=list(range(len(class_names))), average=None, zero_division=0
    )
    per_class = {
        class_names[i]: {"f1": round(float(per_cls_f1[i]), 4), "support": int(per_cls_sup[i])}
        for i in range(len(class_names))
        if per_cls_sup[i] > 0
    }

    ece_before, _ = compute_ece(raw_probs, labels)
    ece_after, rel_bins = compute_ece(cal_probs, labels)

    # Selective prediction analysis
    sorted_p = np.sort(cal_probs, axis=1)
    max_p = sorted_p[:, -1]
    margin = sorted_p[:, -1] - sorted_p[:, -2]

    lc = float(thresholds.get("likely_conf", 0.7))
    lm = float(thresholds.get("likely_margin", 0.25))
    accepted_mask = (max_p >= lc) & (margin >= lm) & (preds != oos_idx)
    abstain_rate = float(1.0 - accepted_mask.mean())
    accepted_acc = float((preds[accepted_mask] == labels[accepted_mask]).mean()) if accepted_mask.any() else None

    selective_curve = []
    for tau in np.linspace(0.30, 0.95, 14):
        m = (max_p >= tau) & (preds != oos_idx)
        if m.sum() >= 5:
            selective_curve.append({
                "threshold": round(float(tau), 2),
                "coverage": round(float(m.mean()), 4),
                "accuracy": round(float((preds[m] == labels[m]).mean()), 4),
            })

    # Top confused pairs
    cm = confusion_matrix(labels, preds, labels=list(range(len(class_names))))
    confused_pairs = []
    for i in range(len(class_names)):
        for j in range(len(class_names)):
            if i != j and cm[i, j] > 0:
                true_c = class_names[i]
                pred_c = class_names[j]
                note = AGRONOMIC_PAIR_NOTES.get(
                    (true_c, pred_c),
                    AGRONOMIC_PAIR_NOTES.get((pred_c, true_c), "Visual lesion colour/background overlap in field conditions."),
                )
                confused_pairs.append({"true": true_c, "pred": pred_c, "count": int(cm[i, j]), "explanation": note})
    confused_pairs.sort(key=lambda x: -x["count"])

    # Failure examples
    failures = []
    for i in range(len(valid_rows)):
        if preds[i] != labels[i]:
            failures.append({
                "filepath": valid_rows[i]["filepath"],
                "true": class_names[labels[i]],
                "pred": class_names[preds[i]],
                "confidence": round(float(max_p[i]), 4),
                "source": valid_rows[i]["source_dataset"],
            })

    return {
        "n_samples": len(valid_rows),
        "top1_accuracy": round(top1, 4),
        "top3_accuracy": round(top3, 4),
        "crop_aware_top1_accuracy": round(crop_aware_top1, 4),
        "macro_precision": round(float(prec_m), 4),
        "macro_recall": round(float(rec_m), 4),
        "macro_f1": round(float(f1_m), 4),
        "ece_before_temp": round(ece_before, 4),
        "ece_after_temp": round(ece_after, 4),
        "reliability_bins": rel_bins,
        "abstain_threshold": {"likely_conf": lc, "likely_margin": lm},
        "selective_accepted_accuracy": round(accepted_acc, 4) if accepted_acc is not None else None,
        "abstain_to_expert_rate": round(abstain_rate, 4),
        "selective_curve": selective_curve,
        "per_class": per_class,
        "top_confused_pairs": confused_pairs[:10],
        "sample_failures": failures[:10],
        "_cm": cm,
        "_cal_probs": cal_probs,
        "_preds": preds,
        "_labels": labels,
        "_rows": valid_rows,
    }


def save_confusion_matrix_plot(cm: np.ndarray, class_names: list[str], title: str, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(12, 10))
    im = ax.imshow(cm, interpolation="nearest", cmap=plt.cm.Greens)
    ax.figure.colorbar(im, ax=ax)
    ax.set_title(title)
    ticks = np.arange(len(class_names))
    ax.set_xticks(ticks)
    ax.set_yticks(ticks)
    ax.set_xticklabels(class_names, rotation=90, fontsize=7)
    ax.set_yticklabels(class_names, fontsize=7)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def save_reliability_diagram(bins: list[dict], ece_before: float, ece_after: float, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.plot([0, 1], [0, 1], "k--", label="Perfect calibration")
    if bins:
        xs = [b["conf"] for b in bins]
        ys = [b["acc"] for b in bins]
        ax.bar(xs, ys, width=0.055, alpha=0.65, color="#2F7D5B", edgecolor="#1F5A41", label=f"Calibrated (ECE {ece_after:.3f})")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Confidence")
    ax.set_ylabel("Accuracy")
    ax.set_title(f"Reliability Diagram (ECE {ece_before:.3f} -> {ece_after:.3f})")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def save_selective_curve(lab_curve: list[dict], field_curve: list[dict], out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    if lab_curve:
        ax.plot([p["coverage"] for p in lab_curve], [p["accuracy"] for p in lab_curve], "o-", color="#2F7D5B", label="Lab-style test")
    if field_curve:
        ax.plot([p["coverage"] for p in field_curve], [p["accuracy"] for p in field_curve], "s-", color="#D98E04", label="External field test")
    ax.set_xlim(0, 1.05)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("Coverage (1 - Abstain Rate)")
    ax.set_ylabel("Selective Accuracy")
    ax.set_title("Selective Prediction: Accuracy vs Coverage")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def measure_latency(model_path: Path, n_runs: int = 40) -> dict:
    sess = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    dummy = np.random.randn(1, 3, 224, 224).astype(np.float32)
    for _ in range(5):
        sess.run(["logits"], {"input": dummy})
    times = []
    for _ in range(n_runs):
        t0 = time.perf_counter()
        sess.run(["logits"], {"input": dummy})
        times.append((time.perf_counter() - t0) * 1000.0)
    return {
        "model": model_path.name,
        "size_mb": round(model_path.stat().st_size / 1e6, 2),
        "mean_ms": round(float(np.mean(times)), 2),
        "p50_ms": round(float(np.median(times)), 2),
        "p95_ms": round(float(np.percentile(times, 95)), 2),
    }


def audit_severity_estimator(rows: list[dict], n_images: int = 36) -> dict:
    """Evaluate lesion-area severity proxy on >=30 balanced healthy vs diseased test images."""
    healthy = [r for r in rows if r["label"].endswith("__healthy")]
    diseased = [r for r in rows if "__" in r["label"] and not r["label"].endswith("__healthy")]
    rng = random.Random(42)
    rng.shuffle(healthy)
    rng.shuffle(diseased)
    sample = healthy[: n_images // 2] + diseased[: n_images // 2]

    records = []
    correct_direction = 0
    for r in sample:
        bgr = cv2.imread(str(ROOT / r["filepath"]))
        is_h = r["label"].endswith("__healthy")
        sev = estimate_severity(bgr, is_healthy=is_h)
        # Agreement check: healthy leaves should estimate none/low (<10%), diseased leaves should detect >=5% or non-none
        agreed = (sev["bucket"] in ("none", "low")) if is_h else (sev["lesion_pct"] >= 3.0 or sev["bucket"] != "none")
        if agreed:
            correct_direction += 1
        records.append({
            "filepath": r["filepath"],
            "label": r["label"],
            "expected_healthy": is_h,
            "lesion_pct": sev["lesion_pct"],
            "bucket": sev["bucket"],
            "agreed": agreed,
        })
    agreement = round(correct_direction / max(1, len(records)), 4)
    return {"evaluated_images": len(records), "healthy_vs_lesion_agreement": agreement, "samples": records}


def check_own_field_set() -> list[dict]:
    labels_csv = OWN_FIELD_DIR / "labels.csv"
    if not labels_csv.exists():
        return []
    rows = []
    with open(labels_csv, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            fn = (r.get("filename") or "").strip()
            if not fn or fn.startswith("#"):
                continue
            img_path = OWN_FIELD_DIR / "images" / fn
            if img_path.exists():
                rows.append({
                    "filepath": str(img_path.relative_to(ROOT)),
                    "label": r["taxonomy_label"].strip(),
                    "crop_id": r["crop_id"].strip(),
                    "source_dataset": "own_field",
                    "domain": "field",
                })
    return rows


def main() -> int:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    classes_meta = json.loads((MODELS_DIR / "classes.json").read_text(encoding="utf-8"))
    thresholds = json.loads((REPORTS_DIR / "thresholds.json").read_text(encoding="utf-8"))
    onnx_path = MODELS_DIR / "classifier.onnx"
    int8_path = MODELS_DIR / "classifier_int8.onnx"

    with open(MANIFEST_PATH, newline="", encoding="utf-8") as f:
        manifest = list(csv.DictReader(f))

    lab_rows = [r for r in manifest if r["split"] == "lab_test"]
    field_rows = [r for r in manifest if r["split"] == "field_test"]
    own_field_rows = check_own_field_set()

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    lab_res = eval_split(sess, lab_rows, classes_meta, thresholds)
    field_res = eval_split(sess, field_rows, classes_meta, thresholds)
    own_res = eval_split(sess, own_field_rows, classes_meta, thresholds) if own_field_rows else {
        "status": "pending_team_collection",
        "n_samples": 0,
        "note": "No team-collected farm photos placed in ml/data/own_field/labels.csv yet. See scripts/collect_field_data.md.",
    }

    # Plots
    class_names = classes_meta["classes"]
    if lab_res.get("n_samples", 0) > 0:
        save_confusion_matrix_plot(lab_res["_cm"], class_names, "Confusion Matrix — Lab-Style Held-Out Test", REPORTS_DIR / "confusion_matrix_lab.png")
    if field_res.get("n_samples", 0) > 0:
        save_confusion_matrix_plot(field_res["_cm"], class_names, "Confusion Matrix — External Field Test", REPORTS_DIR / "confusion_matrix_field.png")
        save_reliability_diagram(field_res["reliability_bins"], field_res["ece_before_temp"], field_res["ece_after_temp"], REPORTS_DIR / "reliability_diagram.png")
    save_selective_curve(lab_res.get("selective_curve", []), field_res.get("selective_curve", []), REPORTS_DIR / "selective_prediction.png")

    # Sample 20 predictions (10 field + 10 lab where available)
    sample_preds = []
    for split_name, res in [("field_test", field_res), ("lab_test", lab_res)]:
        rows_sp = res.get("_rows", [])
        probs_sp = res.get("_cal_probs")
        preds_sp = res.get("_preds")
        labels_sp = res.get("_labels")
        if rows_sp and probs_sp is not None:
            idxs = list(range(len(rows_sp)))
            random.Random(42).shuffle(idxs)
            for i in idxs[:10]:
                top3 = np.argsort(probs_sp[i])[-3:][::-1]
                sample_preds.append({
                    "split": split_name,
                    "filepath": rows_sp[i]["filepath"],
                    "source_dataset": rows_sp[i]["source_dataset"],
                    "true_label": class_names[labels_sp[i]],
                    "pred_label": class_names[preds_sp[i]],
                    "confidence": round(float(probs_sp[i, preds_sp[i]]), 4),
                    "correct": bool(preds_sp[i] == labels_sp[i]),
                    "top3": [{"label": class_names[k], "prob": round(float(probs_sp[i, k]), 4)} for k in top3],
                })
    (REPORTS_DIR / "sample_predictions.json").write_text(json.dumps(sample_preds, indent=2), encoding="utf-8")

    # Severity audit on >=30 images
    sev_audit = audit_severity_estimator(field_rows + lab_rows, n_images=36)
    (REPORTS_DIR / "severity_audit.json").write_text(json.dumps(sev_audit, indent=2), encoding="utf-8")

    # Latency
    lat_fp32 = measure_latency(onnx_path)
    lat_int8 = measure_latency(int8_path) if int8_path.exists() else {}

    def strip_internal(d: dict) -> dict:
        return {k: v for k, v in d.items() if not k.startswith("_")}

    lab_clean = strip_internal(lab_res)
    field_clean = strip_internal(field_res)
    own_clean = strip_internal(own_res)

    lab_field_gap = None
    if lab_clean.get("top1_accuracy") is not None and field_clean.get("top1_accuracy") is not None:
        lab_field_gap = round(lab_clean["top1_accuracy"] - field_clean["top1_accuracy"], 4)

    metrics = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model_arch": classes_meta["arch"],
        "num_classes": len(class_names),
        "trained_crops": sorted(classes_meta["crop_to_indices"].keys()),
        "temperature": classes_meta["temperature"],
        "thresholds": thresholds,
        "lab_test": lab_clean,
        "field_test": field_clean,
        "own_field_test": own_clean,
        "lab_vs_field_top1_gap": lab_field_gap,
        "latency_cpu": {"fp32": lat_fp32, "int8": lat_int8},
        "severity_audit": {
            "evaluated_images": sev_audit["evaluated_images"],
            "healthy_vs_lesion_agreement": sev_audit["healthy_vs_lesion_agreement"],
        },
        "expert_confirmed_cases": 0,
    }
    (REPORTS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    # Build report.md
    md = [
        "# KhetRaksha Phase 1 Model Evaluation Report",
        "",
        f"- **Generated:** {metrics['generated_at']}",
        f"- **Architecture:** `{metrics['model_arch']}` ({metrics['num_classes']} classes across {len(metrics['trained_crops'])} trained crops + `not_a_leaf_or_unclear`)",
        f"- **Trained crops:** {', '.join(f'`{c}`' for c in metrics['trained_crops'])}",
        f"- **Temperature Scaling:** `T = {metrics['temperature']}`",
        "",
        "## 1. Lab-Style vs External Field Accuracy (Honest Domain Gap)",
        "",
        "| Split | Samples | Top-1 Acc | Crop-Aware Top-1 | Top-3 Acc | Macro F1 | ECE (Before -> After) | Accepted Acc @ Threshold | Abstain Rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |",
    ]
    for label, s in [("Lab-style test (PlantVillage held-out)", lab_clean), ("External field test (PlantDoc test + Cotton/Groundnut/Sugarcane field)", field_clean)]:
        if s.get("n_samples", 0) > 0:
            md.append(
                f"| {label} | {s['n_samples']} | {s['top1_accuracy']:.1%} | {s['crop_aware_top1_accuracy']:.1%} | "
                f"{s['top3_accuracy']:.1%} | {s['macro_f1']:.4f} | {s['ece_before_temp']:.4f} -> {s['ece_after_temp']:.4f} | "
                f"{(s['selective_accepted_accuracy'] or 0):.1%} | {s['abstain_to_expert_rate']:.1%} |"
            )
    md.extend([
        "",
        f"- **Lab-vs-Field Top-1 Gap:** `{lab_field_gap:.1%}`" if lab_field_gap is not None else "- **Lab-vs-Field Top-1 Gap:** N/A",
        f"- **Own Field Phone Set (`ml/data/own_field/`):** `{own_clean.get('status', 'evaluated')}` ({own_clean.get('n_samples', 0)} images). Follow `scripts/collect_field_data.md` to drop 200–300+ local Maharashtra/Gujarat farm photos and re-run `python ml/eval.py`.",
        "",
        "## 2. CPU Inference Latency & Model Size",
        "",
        f"- **FP32 ONNX (`classifier.onnx`):** {lat_fp32['size_mb']} MB | mean {lat_fp32['mean_ms']} ms | p50 {lat_fp32['p50_ms']} ms | p95 {lat_fp32['p95_ms']} ms",
        f"- **INT8 ONNX (`classifier_int8.onnx`):** {lat_int8.get('size_mb')} MB | mean {lat_int8.get('mean_ms')} ms | p50 {lat_int8.get('p50_ms')} ms | p95 {lat_int8.get('p95_ms')} ms",
        "",
        "## 3. Severity Lesion-Area Proxy Audit",
        "",
        f"- Evaluated on **{sev_audit['evaluated_images']}** held-out images: healthy-vs-lesion directional agreement = **{sev_audit['healthy_vs_lesion_agreement']:.1%}** (see `ml/reports/severity_audit.json`). Labelled in UI as *\"estimate from this photo\"*.",
        "",
        "## 4. Most Confused Pairs (External Field Test)",
        "",
        "| True Class | Predicted Class | Count | Agronomic Explanation |",
        "| --- | --- | ---: | --- |",
    ])
    for pair in field_clean.get("top_confused_pairs", []):
        md.append(f"| `{pair['true']}` | `{pair['pred']}` | {pair['count']} | {pair['explanation']} |")

    md.extend([
        "",
        "## 5. Known Failure Cases (Field Test Sample)",
        "",
        "| Image | True | Predicted | Confidence | Source |",
        "| --- | --- | --- | ---: | --- |",
    ])
    for fail in field_clean.get("sample_failures", []):
        md.append(f"| `{fail['filepath']}` | `{fail['true']}` | `{fail['pred']}` | {fail['confidence']:.3f} | {fail['source']} |")

    md.extend([
        "",
        "## 6. 20-Image Sample Predictions",
        "",
        "| Split | Image | True | Predicted | Conf | Correct |",
        "| --- | --- | --- | --- | ---: | :---: |",
    ])
    for sp in sample_preds:
        mark = "YES" if sp["correct"] else "NO"
        md.append(f"| {sp['split']} | `{sp['filepath']}` | `{sp['true_label']}` | `{sp['pred_label']}` | {sp['confidence']:.3f} | {mark} |")

    md.extend([
        "",
        "## 7. Artifacts Generated",
        "- `ml/reports/metrics.json`",
        "- `ml/reports/thresholds.json`",
        "- `ml/reports/confusion_matrix_lab.png`",
        "- `ml/reports/confusion_matrix_field.png`",
        "- `ml/reports/reliability_diagram.png`",
        "- `ml/reports/selective_prediction.png`",
        "- `ml/reports/severity_audit.json`",
        "- `ml/reports/sample_predictions.json`",
    ])
    (REPORTS_DIR / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("[eval] wrote metrics.json and report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
