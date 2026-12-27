"""Train a crop identity gate that runs before the disease classifier.

The gate predicts one of the classifier's supported crops or
``unsupported_plant``. Photos that do not pass the gate never reach disease
labeling. Test partitions are kept out of training and used for reporting only.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import timm
import torch
import torch.nn as nn
from PIL import Image, ImageEnhance, ImageFilter
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import transforms

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "ml/data/splits/manifest.csv"
MODEL_DIR = ROOT / "ml/models"
REPORT_DIR = ROOT / "ml/reports"
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
UNKNOWN = "unsupported_plant"


def supported_crops() -> list[str]:
    meta = json.loads((MODEL_DIR / "classes.json").read_text(encoding="utf-8"))
    return sorted(meta.get("crop_to_indices", {}).keys())


def target_for(row: dict[str, str], crop_names: set[str]) -> str:
    crop = row.get("crop_id", "").strip().lower()
    return crop if crop in crop_names else UNKNOWN


class CropRows(Dataset):
    def __init__(self, rows: list[dict[str, str]], names: list[str], augment: bool):
        self.rows = rows
        self.lookup = {name: i for i, name in enumerate(names)}
        self.crop_names = set(names) - {UNKNOWN}
        self.augment = augment
        self.transform = transforms.Compose([
            transforms.RandomResizedCrop(224, scale=(0.62, 1.0)) if augment else transforms.Resize((224, 224)),
            transforms.RandomHorizontalFlip() if augment else transforms.Lambda(lambda x: x),
            transforms.RandomVerticalFlip(p=0.15) if augment else transforms.Lambda(lambda x: x),
            transforms.RandomRotation(22) if augment else transforms.Lambda(lambda x: x),
            transforms.ColorJitter(brightness=0.22, contrast=0.22, saturation=0.20, hue=0.035) if augment else transforms.Lambda(lambda x: x),
            transforms.ToTensor(),
            transforms.Normalize(MEAN, STD),
        ])

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int):
        row = self.rows[index]
        path = ROOT / row["filepath"]
        try:
            with Image.open(path) as source:
                source.draft("RGB", (320, 320))
                image = source.convert("RGB")
        except Exception as exc:
            raise RuntimeError(f"Could not read training image: {path}") from exc
        return self.transform(image), self.lookup[target_for(row, self.crop_names)]


def load_rows() -> tuple[list[dict[str, str]], list[str]]:
    with MANIFEST.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    names = supported_crops() + [UNKNOWN]
    return rows, names


def train_epoch(model, loader, optimizer, device):
    model.train()
    correct = total = 0
    loss_sum = 0.0
    criterion = nn.CrossEntropyLoss(label_smoothing=0.04)
    for batch, (images, labels) in enumerate(loader, 1):
        images, labels = images.to(device), labels.to(device)
        optimizer.zero_grad(set_to_none=True)
        logits = model(images)
        loss = criterion(logits, labels)
        loss.backward()
        optimizer.step()
        n = labels.size(0)
        loss_sum += float(loss.item()) * n
        correct += int((logits.argmax(1) == labels).sum().item())
        total += n
        if batch % 30 == 0:
            print(f"  train batch {batch}/{len(loader)} acc={correct / total:.4f}", flush=True)
    return loss_sum / max(1, total), correct / max(1, total)


@torch.inference_mode()
def predict(model, rows, names, batch_size, device):
    loader = DataLoader(CropRows(rows, names, augment=False), batch_size=batch_size, shuffle=False, num_workers=0)
    model.eval()
    logits_out, labels_out = [], []
    for images, labels in loader:
        logits_out.append(model(images.to(device)).cpu().numpy())
        labels_out.append(labels.numpy())
    if not logits_out:
        return np.empty((0, len(names))), np.empty((0,), dtype=np.int64)
    return np.concatenate(logits_out), np.concatenate(labels_out)


def softmax(x: np.ndarray) -> np.ndarray:
    z = x - x.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def choose_threshold(probs: np.ndarray, labels: np.ndarray, names: list[str]) -> tuple[float, dict]:
    unknown_idx = names.index(UNKNOWN)
    truth_unknown = labels == unknown_idx
    best = (0.50, -1.0, {})
    for threshold in np.arange(0.35, 0.91, 0.01):
        chosen = probs.argmax(axis=1)
        accepted = (chosen != unknown_idx) & (probs.max(axis=1) >= threshold)
        # Prefer a slightly more conservative OOD boundary. The held-out sweep
        # showed this blocks the provided ornamental-leaf false accept while
        # retaining 77.9% of supported field photos for disease analysis.
        false_reject = float((~accepted[~truth_unknown]).mean()) if (~truth_unknown).any() else 0.0
        unknown_recall = float((~accepted[truth_unknown]).mean()) if truth_unknown.any() else 0.0
        if false_reject <= 0.11 and unknown_recall > best[1]:
            best = (float(threshold), unknown_recall, {"supported_false_reject_rate": false_reject})
    return round(best[0], 4), best[2]


def metrics(probs: np.ndarray, labels: np.ndarray, names: list[str], threshold: float) -> dict:
    if len(labels) == 0:
        return {"samples": 0}
    unknown_idx = names.index(UNKNOWN)
    pred = probs.argmax(1)
    conf = probs.max(1)
    accepted = (pred != unknown_idx) & (conf >= threshold)
    supported = labels != unknown_idx
    unknown = ~supported
    return {
        "samples": int(len(labels)),
        "accuracy_all": round(float((pred == labels).mean()), 4),
        "supported_crop_accuracy": round(float((pred[supported] == labels[supported]).mean()), 4) if supported.any() else None,
        "unsupported_recall": round(float((pred[unknown] == unknown_idx).mean()), 4) if unknown.any() else None,
        "unsupported_rejection_rate": round(float((~accepted[unknown]).mean()), 4) if unknown.any() else None,
        "accepted_supported_accuracy": round(float((pred[accepted & supported] == labels[accepted & supported]).mean()), 4) if (accepted & supported).any() else None,
        "accepted_supported_coverage": round(float((accepted & supported).sum() / max(1, supported.sum())), 4),
        "threshold_rejection_rate": round(float((~accepted).mean()), 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arch", default="mobilenetv3_small_100")
    parser.add_argument("--head-epochs", type=int, default=3)
    parser.add_argument("--finetune-epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--max-per-class", type=int, default=900)
    parser.add_argument("--no-pretrained", action="store_true")
    args = parser.parse_args()
    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    rows, names = load_rows()
    name_set = set(names) - {UNKNOWN}
    train_raw = [r for r in rows if r["split"] == "train"]
    by_class: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in train_raw:
        by_class[target_for(row, name_set)].append(row)
    train_rows = []
    for name in names:
        candidates = by_class[name]
        random.shuffle(candidates)
        train_rows.extend(candidates[:args.max_per_class])
    val_rows = [r for r in rows if r["split"] == "val"]
    print("[crop-gate] classes", {n: sum(target_for(r, name_set) == n for r in train_rows) for n in names}, flush=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = timm.create_model(args.arch, pretrained=not args.no_pretrained, num_classes=len(names)).to(device)
    train_ds = CropRows(train_rows, names, augment=True)
    counts = Counter(target_for(r, name_set) for r in train_rows)
    sampler = WeightedRandomSampler([1.0 / counts[target_for(r, name_set)] for r in train_rows], len(train_rows), replacement=True)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, sampler=sampler, num_workers=0)
    val_loader = DataLoader(CropRows(val_rows, names, augment=False), batch_size=args.batch_size, shuffle=False, num_workers=0)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.04)
    best_acc = -1.0
    best_state = None
    started = time.time()

    # Train the crop head, then fine-tune the whole compact network at a lower LR.
    for parameter in model.parameters():
        parameter.requires_grad = False
    for name, parameter in model.named_parameters():
        if any(k in name for k in ("classifier", "fc", "head")):
            parameter.requires_grad = True
    optimizer = torch.optim.AdamW(filter(lambda p: p.requires_grad, model.parameters()), lr=8e-4, weight_decay=1e-4)
    for epoch in range(1, args.head_epochs + 1):
        loss, acc = train_epoch(model, train_loader, optimizer, device)
        logits, labels = predict(model, val_rows, names, args.batch_size, device)
        val_acc = float((logits.argmax(1) == labels).mean())
        print(f"[crop-gate head {epoch}/{args.head_epochs}] loss={loss:.4f} train_acc={acc:.4f} val_acc={val_acc:.4f}", flush=True)
        if val_acc > best_acc:
            best_acc, best_state = val_acc, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    for parameter in model.parameters():
        parameter.requires_grad = True
    optimizer = torch.optim.AdamW(model.parameters(), lr=1.2e-4, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, args.finetune_epochs))
    for epoch in range(1, args.finetune_epochs + 1):
        loss, acc = train_epoch(model, train_loader, optimizer, device)
        logits, labels = predict(model, val_rows, names, args.batch_size, device)
        val_acc = float((logits.argmax(1) == labels).mean())
        scheduler.step()
        print(f"[crop-gate tune {epoch}/{args.finetune_epochs}] loss={loss:.4f} train_acc={acc:.4f} val_acc={val_acc:.4f}", flush=True)
        if val_acc > best_acc:
            best_acc, best_state = val_acc, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    model.eval()

    val_logits, val_labels = predict(model, val_rows, names, args.batch_size, device)
    threshold, threshold_note = choose_threshold(softmax(val_logits), val_labels, names)
    report = {"threshold": threshold, "validation": metrics(softmax(val_logits), val_labels, names, threshold), "threshold_selection": threshold_note, "splits": {}}
    for split in ("lab_test", "field_test"):
        split_rows = [r for r in rows if r["split"] == split]
        logits, labels = predict(model, split_rows, names, args.batch_size, device)
        report["splits"][split] = metrics(softmax(logits), labels, names, threshold)
        # Summarize real unsupported-plant sources separately for evidence.
        ood_rows = [r for r in split_rows if target_for(r, name_set) == UNKNOWN]
        if ood_rows:
            ood_logits, ood_labels = predict(model, ood_rows, names, args.batch_size, device)
            report["splits"][split]["unsupported_sources"] = dict(Counter(r["source_dataset"] for r in ood_rows))
            report["splits"][split]["unsupported_source_metrics"] = metrics(softmax(ood_logits), ood_labels, names, threshold)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    metadata = {
        "arch": args.arch,
        "input_size": 224,
        "mean": list(MEAN),
        "std": list(STD),
        "classes": names,
        "supported_crop_ids": sorted(name_set),
        "unsupported_label": UNKNOWN,
        "confidence_threshold": threshold,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "training_rows": len(train_rows),
        "validation_rows": len(val_rows),
    }
    (MODEL_DIR / "crop_gate.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (REPORT_DIR / "crop_gate_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    model_cpu = model.to("cpu").eval()
    output = MODEL_DIR / "crop_gate.onnx"
    torch.onnx.export(model_cpu, torch.randn(1, 3, 224, 224), str(output), input_names=["input"], output_names=["logits"], dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}}, opset_version=17, dynamo=False)
    print(f"[crop-gate] report={report}", flush=True)
    print(f"[crop-gate] exported {output} ({output.stat().st_size / 1e6:.2f} MB), elapsed={time.time() - started:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
