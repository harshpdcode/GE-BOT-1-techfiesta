"""Two-stage crop disease classifier training, calibration, and ONNX export.

Supports CPU execution for fast hackathon iteration and GPU execution in Colab/Kaggle.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import random
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import timm
import torch
import torch.nn as nn
import torch.nn.functional as F
from onnxruntime.quantization import QuantType, quantize_dynamic
from PIL import Image, ImageFilter
from scipy.optimize import minimize_scalar
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import transforms

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "ml" / "data" / "splits" / "manifest.csv"
MODELS_DIR = ROOT / "ml" / "models"
REPORTS_DIR = ROOT / "ml" / "reports"

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def set_seed(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


class FieldAugment:
    """Apply realistic field artifacts: JPEG compression, mild blur, shadow/background perturbation."""

    def __init__(self, is_lab: bool = False) -> None:
        self.is_lab = is_lab

    def __call__(self, img: Image.Image) -> Image.Image:
        # Random background border/vignette perturbation especially for uniform lab images
        if self.is_lab and random.random() < 0.65:
            arr = np.array(img, dtype=np.float32)
            h, w = arr.shape[:2]
            bg_tint = np.array(
                [random.randint(45, 140), random.randint(55, 145), random.randint(40, 120)],
                dtype=np.float32,
            )
            # Replace near-uniform light/grey background border pixels
            gray_diff = np.max(arr, axis=2) - np.min(arr, axis=2)
            lum = arr.mean(axis=2)
            bg_mask = (gray_diff < 18) & (lum > 110) & (lum < 235)
            # Keep centre core protected slightly less aggressively
            noise = np.random.normal(0, 18, (h, w, 3)).astype(np.float32)
            arr[bg_mask] = np.clip(bg_tint + noise[bg_mask], 0, 255)
            img = Image.fromarray(arr.astype(np.uint8))

        if random.random() < 0.25:
            img = img.filter(ImageFilter.GaussianBlur(radius=random.uniform(0.4, 1.3)))

        if random.random() < 0.35:
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=random.randint(45, 85))
            buf.seek(0)
            img = Image.open(buf).convert("RGB")
        return img


class LeafDataset(Dataset):
    def __init__(self, rows: list[dict], class_to_idx: dict[str, int], transform, augment_field: bool = False) -> None:
        self.rows = rows
        self.class_to_idx = class_to_idx
        self.transform = transform
        self.augment_field = augment_field

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int):
        r = self.rows[idx]
        p = ROOT / r["filepath"]
        with Image.open(p) as im:
            im.draft("RGB", (320, 320))
            img = im.convert("RGB")
        if max(img.size) > 320:
            img.thumbnail((320, 320), Image.Resampling.BILINEAR)
        if self.augment_field:
            img = FieldAugment(is_lab=(r["domain"] == "lab"))(img)
        x = self.transform(img)
        y = self.class_to_idx[r["label"]]
        return x, y


def compute_ece(probs: np.ndarray, labels: np.ndarray, n_bins: int = 15) -> float:
    confidences = probs.max(axis=1)
    predictions = probs.argmax(axis=1)
    accuracies = (predictions == labels).astype(np.float64)
    bin_boundaries = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        lo, hi = bin_boundaries[i], bin_boundaries[i + 1]
        in_bin = (confidences > lo) & (confidences <= hi) if i > 0 else (confidences >= lo) & (confidences <= hi)
        prop = in_bin.mean()
        if prop > 0:
            ece += abs(accuracies[in_bin].mean() - confidences[in_bin].mean()) * prop
    return float(ece)


def fit_temperature(val_logits: np.ndarray, val_labels: np.ndarray) -> tuple[float, float, float]:
    logits_t = torch.tensor(val_logits, dtype=torch.float32)
    labels_t = torch.tensor(val_labels, dtype=torch.long)

    probs_before = F.softmax(logits_t, dim=1).numpy()
    ece_before = compute_ece(probs_before, val_labels)

    def nll_loss(temp: float) -> float:
        scaled = logits_t / max(temp, 1e-3)
        return float(F.cross_entropy(scaled, labels_t).item())

    res = minimize_scalar(nll_loss, bounds=(0.25, 5.0), method="bounded")
    best_t = float(res.x)
    probs_after = F.softmax(logits_t / best_t, dim=1).numpy()
    ece_after = compute_ece(probs_after, val_labels)
    return best_t, ece_before, ece_after


def choose_uncertainty_thresholds(probs: np.ndarray, labels: np.ndarray, class_names: list[str]) -> dict:
    """Select calibrated confidence and top1-top2 margin thresholds on validation set."""
    top2 = np.sort(probs, axis=1)[:, -2:]
    max_p = top2[:, 1]
    margin = top2[:, 1] - top2[:, 0]
    preds = probs.argmax(axis=1)
    oos_idx = class_names.index("not_a_leaf_or_unclear") if "not_a_leaf_or_unclear" in class_names else -1

    best_cfg = {"likely_conf": 0.70, "likely_margin": 0.25, "possible_conf": 0.45, "possible_margin": 0.10}
    best_score = -1.0
    for lc in (0.60, 0.65, 0.70, 0.75, 0.80):
        for lm in (0.15, 0.20, 0.25, 0.30):
            accepted = (max_p >= lc) & (margin >= lm) & (preds != oos_idx)
            cov = float(accepted.mean())
            if cov < 0.35:
                continue
            acc = float((preds[accepted] == labels[accepted]).mean())
            # Reward high accepted accuracy with solid coverage
            score = acc + 0.15 * cov
            if score > best_score:
                best_score = score
                best_cfg = {
                    "likely_conf": lc,
                    "likely_margin": lm,
                    "possible_conf": round(max(0.35, lc - 0.25), 2),
                    "possible_margin": round(max(0.08, lm - 0.12), 2),
                    "val_accepted_accuracy": round(acc, 4),
                    "val_accepted_coverage": round(cov, 4),
                }
    return best_cfg


def choose_ood_probability_threshold(probs: np.ndarray, labels: np.ndarray, class_names: list[str]) -> float:
    """Choose OOD threshold that maximizes OOD recall with <=2% val false rejects."""
    if "not_a_leaf_or_unclear" not in class_names:
        return 0.45
    oos_idx = class_names.index("not_a_leaf_or_unclear")
    scores = probs[:, oos_idx]
    is_ood = labels == oos_idx
    candidates = np.unique(np.concatenate(([0.0], scores, [1.0])))
    best_threshold = 0.45
    best_recall = -1.0
    for threshold in candidates:
        rejected = scores >= threshold
        false_reject_rate = float(rejected[~is_ood].mean()) if (~is_ood).any() else 0.0
        recall = float(rejected[is_ood].mean()) if is_ood.any() else 0.0
        if false_reject_rate <= 0.02 and recall > best_recall:
            best_threshold = float(threshold)
            best_recall = recall
    return round(best_threshold, 4)


def run_epoch(model, loader, optimizer, criterion, device, train: bool = True) -> tuple[float, float]:
    model.train(train)
    total_loss = 0.0
    correct = 0
    total = 0
    for b_idx, (x, y) in enumerate(loader, 1):
        x, y = x.to(device), y.to(device)
        if train:
            optimizer.zero_grad()
        with torch.set_grad_enabled(train):
            out = model(x)
            loss = criterion(out, y)
            if train:
                loss.backward()
                optimizer.step()
        total_loss += float(loss.item()) * x.size(0)
        correct += int((out.argmax(dim=1) == y).sum().item())
        total += x.size(0)
        if b_idx % 25 == 0:
            mode = "train" if train else "val"
            print(f"  [{mode} batch {b_idx}/{len(loader)}] loss={total_loss/total:.4f} acc={correct/total:.4f}", flush=True)
    return total_loss / max(1, total), correct / max(1, total)


def collect_logits(model, loader, device) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    logits_list = []
    labels_list = []
    with torch.no_grad():
        for x, y in loader:
            out = model(x.to(device))
            logits_list.append(out.cpu().numpy())
            labels_list.append(y.numpy())
    return np.concatenate(logits_list, axis=0), np.concatenate(labels_list, axis=0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arch", default="mobilenetv3_large_100")
    parser.add_argument("--head-epochs", type=int, default=2)
    parser.add_argument("--finetune-epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--max-train-per-class", type=int, default=180)
    args = parser.parse_args()

    set_seed(42)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    with open(MANIFEST_PATH, newline="", encoding="utf-8") as f:
        all_rows = list(csv.DictReader(f))

    train_rows_raw = [r for r in all_rows if r["split"] == "train"]
    val_rows = [r for r in all_rows if r["split"] == "val"]

    # Cap per-class training rows if specified (keeps CPU training balanced & fast while preserving field images)
    by_cls: dict[str, list[dict]] = {}
    for r in train_rows_raw:
        by_cls.setdefault(r["label"], []).append(r)
    train_rows: list[dict] = []
    for cls, items in sorted(by_cls.items()):
        # Prioritize field images first, then random lab images
        field_items = [it for it in items if it["domain"] == "field"]
        lab_items = [it for it in items if it["domain"] != "field"]
        random.shuffle(field_items)
        random.shuffle(lab_items)
        combined = (field_items + lab_items)[: args.max_train_per_class]
        train_rows.extend(combined)

    class_names = sorted({r["label"] for r in all_rows})
    class_to_idx = {c: i for i, c in enumerate(class_names)}

    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(224, scale=(0.65, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(p=0.25),
        transforms.RandomRotation(25),
        transforms.ColorJitter(brightness=0.28, contrast=0.28, saturation=0.25, hue=0.05),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])
    val_tf = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])

    train_ds = LeafDataset(train_rows, class_to_idx, train_tf, augment_field=True)
    val_ds = LeafDataset(val_rows, class_to_idx, val_tf, augment_field=False)

    # Class-balanced sampling
    cls_counts = Counter(r["label"] for r in train_rows)
    sample_weights = [1.0 / cls_counts[r["label"]] for r in train_rows]
    sampler = WeightedRandomSampler(sample_weights, num_samples=len(train_rows), replacement=True)

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, sampler=sampler, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[train] device={device}, arch={args.arch}, classes={len(class_names)}, train={len(train_rows)}, val={len(val_rows)}")

    model = timm.create_model(args.arch, pretrained=True, num_classes=len(class_names)).to(device)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)

    # Stage 1: Head only
    for name, param in model.named_parameters():
        param.requires_grad = ("classifier" in name or "fc" in name or "head" in name)
    opt1 = torch.optim.AdamW(filter(lambda p: p.requires_grad, model.parameters()), lr=args.lr, weight_decay=1e-4)
    best_val_acc = 0.0
    best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    t0 = time.time()
    for ep in range(1, args.head_epochs + 1):
        tr_loss, tr_acc = run_epoch(model, train_loader, opt1, criterion, device, train=True)
        va_loss, va_acc = run_epoch(model, val_loader, opt1, criterion, device, train=False)
        print(f"[stage1 ep {ep}/{args.head_epochs}] train_loss={tr_loss:.4f} train_acc={tr_acc:.4f} val_acc={va_acc:.4f}")
        if va_acc >= best_val_acc:
            best_val_acc = va_acc
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    # Stage 2: Fine-tune full network with differential learning rate
    for param in model.parameters():
        param.requires_grad = True
    head_params = []
    backbone_params = []
    for name, param in model.named_parameters():
        if "classifier" in name or "fc" in name or "head" in name:
            head_params.append(param)
        else:
            backbone_params.append(param)
    opt2 = torch.optim.AdamW(
        [{"params": backbone_params, "lr": args.lr * 0.2}, {"params": head_params, "lr": args.lr * 0.6}],
        weight_decay=1e-4,
    )
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt2, T_max=max(1, args.finetune_epochs))
    for ep in range(1, args.finetune_epochs + 1):
        tr_loss, tr_acc = run_epoch(model, train_loader, opt2, criterion, device, train=True)
        va_loss, va_acc = run_epoch(model, val_loader, opt2, criterion, device, train=False)
        sched.step()
        print(f"[stage2 ep {ep}/{args.finetune_epochs}] train_loss={tr_loss:.4f} train_acc={tr_acc:.4f} val_acc={va_acc:.4f}")
        if va_acc >= best_val_acc:
            best_val_acc = va_acc
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    print(f"[train] finished in {time.time() - t0:.1f}s | best_val_acc={best_val_acc:.4f}")
    model.load_state_dict(best_state)
    model.eval()

    # Calibration & thresholds on val
    val_logits, val_labels = collect_logits(model, val_loader, device)
    temperature, ece_before, ece_after = fit_temperature(val_logits, val_labels)
    cal_val_probs = F.softmax(torch.tensor(val_logits) / temperature, dim=1).numpy()
    thresholds = choose_uncertainty_thresholds(cal_val_probs, val_labels, class_names)
    thresholds["temperature"] = round(temperature, 4)
    thresholds["out_of_scope_probability"] = choose_ood_probability_threshold(
        cal_val_probs, val_labels, class_names
    )
    thresholds["ece_before"] = round(ece_before, 4)
    thresholds["ece_after"] = round(ece_after, 4)
    print(f"[calibration] T={temperature:.3f}, ECE: {ece_before:.4f} -> {ece_after:.4f}")
    print("[thresholds]", thresholds)

    # Save classes.json and thresholds.json
    crop_to_indices: dict[str, list[int]] = {}
    for idx, cname in enumerate(class_names):
        if cname == "not_a_leaf_or_unclear":
            continue
        crop = cname.split("__")[0]
        crop_to_indices.setdefault(crop, []).append(idx)

    classes_meta = {
        "arch": args.arch,
        "input_size": 224,
        "mean": IMAGENET_MEAN,
        "std": IMAGENET_STD,
        "temperature": round(temperature, 4),
        "classes": class_names,
        "crop_to_indices": crop_to_indices,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "train_samples": len(train_rows),
        "val_samples": len(val_rows),
        "best_val_acc": round(best_val_acc, 4),
    }
    (MODELS_DIR / "classes.json").write_text(json.dumps(classes_meta, indent=2), encoding="utf-8")
    (REPORTS_DIR / "thresholds.json").write_text(json.dumps(thresholds, indent=2), encoding="utf-8")

    # Export ONNX (FP32) + INT8 quantized ONNX
    model_cpu = model.to("cpu").eval()
    dummy = torch.randn(1, 3, 224, 224)
    onnx_path = MODELS_DIR / "classifier.onnx"
    int8_path = MODELS_DIR / "classifier_int8.onnx"
    torch.onnx.export(
        model_cpu,
        dummy,
        str(onnx_path),
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
        dynamo=False,
    )
    onnx.checker.check_model(str(onnx_path))
    quantize_dynamic(str(onnx_path), str(int8_path), weight_type=QuantType.QUInt8)

    # Sanity verify ONNX Runtime inference
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    out_ort = sess.run(["logits"], {"input": dummy.numpy()})[0]
    assert out_ort.shape == (1, len(class_names))
    print(f"[export] saved {onnx_path.name} ({onnx_path.stat().st_size / 1e6:.2f} MB) & {int8_path.name} ({int8_path.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
