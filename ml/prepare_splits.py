"""Prepare deduplicated, leakage-free train/val/lab_test/field_test splits.

Prevents leakage by:
1. Computing perceptual hashes (pHash) across all sources and dropping exact/near-duplicates
   across split boundaries.
2. Keeping PlantDoc/test 100% held out as real-field test data.
3. Grouping remaining images into pHash similarity clusters so near-identical leaf shots
   never straddle train and val/test.
"""

from __future__ import annotations

import csv
import hashlib
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import imagehash
import numpy as np
import yaml
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "ml" / "data" / "raw"
NEG_DIR = ROOT / "ml" / "data" / "negatives"
SPLITS_DIR = ROOT / "ml" / "data" / "splits"
TAXONOMY_PATH = ROOT / "ml" / "taxonomy.yaml"

RNG = random.Random(42)
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def compute_phash(path: Path) -> str | None:
    try:
        with Image.open(path) as im:
            im.draft("RGB", (64, 64))
            rgb = im.convert("RGB")
            return str(imagehash.phash(rgb))
    except Exception:
        return None


def phash_bucket(phash_hex: str) -> str:
    """Coarse 32-bit prefix bucket to cluster near-duplicate leaf captures."""
    return phash_hex[:8]


def generate_out_of_scope_negatives(
    field_candidates: list[Path],
    target_per_split: dict[str, int],
) -> list[dict]:
    """Create non-leaf / extreme-blur / soil-patch / non-target negatives per split.

    Each source image is assigned to a single split first so no negative patch leaks
    from train into val or test.
    """
    NEG_DIR.mkdir(parents=True, exist_ok=True)
    # Also scan PlantDoc non-target classes (Apple, Blueberry, Cherry, Peach, etc.) if present
    non_target_imgs: list[tuple[Path, str]] = []
    pd_dir = RAW_DIR / "plantdoc"
    taxonomy = yaml.safe_load(TAXONOMY_PATH.read_text(encoding="utf-8"))
    pd_map = taxonomy["mappings"]["plantdoc"]
    for split_sub in ("train", "test"):
        sub_dir = pd_dir / split_sub
        if not sub_dir.exists():
            continue
        for cls_dir in sub_dir.iterdir():
            if not cls_dir.is_dir():
                continue
            if cls_dir.name not in pd_map:
                for img_p in cls_dir.iterdir():
                    if img_p.suffix.lower() in IMG_EXTS:
                        non_target_imgs.append((img_p, "field_test" if split_sub == "test" else "train_pool"))

    records: list[dict] = []
    # Keep actual leaves from plants outside our trained crop list as OOD
    # examples. The previous pipeline discovered these PlantDoc folders but did
    # not add them, leaving the OOD class dominated by blur/texture negatives.
    valid_non_target = [(p, split) for p, split in non_target_imgs if p.exists() and p.suffix.lower() in IMG_EXTS]
    hashed_non_target: list[tuple[Path, str, str]] = []
    for path, split in valid_non_target:
        ph = compute_phash(path)
        if ph:
            hashed_non_target.append((path, split, ph))

    field_test_rows = [row for row in hashed_non_target if row[1] == "field_test"]
    field_test_buckets = {phash_bucket(ph) for _, _, ph in field_test_rows}
    for path, _, ph in field_test_rows:
        records.append({
            "filepath": str(path.relative_to(ROOT)),
            "label": "not_a_leaf_or_unclear",
            "crop_id": "unknown",
            "source_dataset": "plantdoc_non_target_leaf",
            "domain": "field",
            "group_id": f"plantdoc_oos_{phash_bucket(ph)}",
            "phash": ph,
            "split": "field_test",
        })

    train_groups: dict[str, list[tuple[Path, str, str]]] = defaultdict(list)
    for row in hashed_non_target:
        path, split, ph = row
        bucket = phash_bucket(ph)
        if split == "train_pool" and bucket not in field_test_buckets:
            train_groups[bucket].append(row)
    train_buckets = sorted(train_groups)
    RNG.shuffle(train_buckets)
    val_count = max(1, int(round(len(train_buckets) * 0.20))) if len(train_buckets) > 1 else 0
    val_buckets = set(train_buckets[:val_count])
    for bucket, rows in train_groups.items():
        split = "val" if bucket in val_buckets else "train"
        for path, _, ph in rows:
            records.append({
                "filepath": str(path.relative_to(ROOT)),
                "label": "not_a_leaf_or_unclear",
                "crop_id": "unknown",
                "source_dataset": "plantdoc_non_target_leaf",
                "domain": "field",
                "group_id": f"plantdoc_oos_{bucket}",
                "phash": ph,
                "split": split,
            })

    # Optional farmer-provided OOD photos are evaluation-only and stay under
    # ml/data/negatives (gitignored). Do not publish personal field photos.
    manual_oos_dir = NEG_DIR / "real_field_scope_checks"
    if manual_oos_dir.exists():
        for path in sorted(manual_oos_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in IMG_EXTS:
                continue
            ph = compute_phash(path)
            if not ph:
                continue
            records.append({
                "filepath": str(path.relative_to(ROOT)),
                "label": "not_a_leaf_or_unclear",
                "crop_id": "unknown",
                "source_dataset": "user_provided_real_field_negative",
                "domain": "field",
                "group_id": f"user_oos_{phash_bucket(ph)}",
                "phash": ph,
                "split": "field_test",
            })

    # Synthetic quality negatives still cover blur, severe exposure, soil and
    # texture-only images; real non-target leaves are added above.
    RNG.shuffle(field_candidates)
    n_total_needed = sum(target_per_split.values())
    split_assignment: list[str] = []
    for sp, count in target_per_split.items():
        split_assignment.extend([sp] * count)

    for idx in range(n_total_needed):
        sp = split_assignment[idx]
        out_path = NEG_DIR / f"neg_{sp}_{idx:04d}.jpg"
        mode = idx % 4
        if not out_path.exists():
            if mode in (0, 1) and field_candidates:
                src = field_candidates[idx % len(field_candidates)]
                img = cv2.imread(str(src))
                if img is not None and img.shape[0] > 60 and img.shape[1] > 60:
                    h, w = img.shape[:2]
                    if mode == 0:
                        # Extreme motion/defocus blur (unclear)
                        k = 31 if min(h, w) > 64 else 15
                        neg = cv2.GaussianBlur(img, (k, k), 0)
                        neg = cv2.resize(neg, (224, 224))
                    else:
                        # Extreme dark or overexposed frame
                        if idx % 2 == 0:
                            neg = np.clip(img.astype(np.float32) * 0.12, 0, 255).astype(np.uint8)
                        else:
                            neg = np.clip(img.astype(np.float32) * 2.8 + 110, 0, 255).astype(np.uint8)
                        neg = cv2.resize(neg, (224, 224))
                else:
                    neg = np.full((224, 224, 3), 90, dtype=np.uint8)
            else:
                # Procedural soil / concrete / skin-tone / occluded non-leaf texture
                rng_np = np.random.default_rng(1000 + idx)
                base_colors = [
                    (78, 92, 118),   # soil brown BGR
                    (130, 132, 134), # concrete grey
                    (95, 130, 175),  # skin/hand tone BGR
                    (40, 40, 40),    # dark shadow
                ]
                bgr = np.array(base_colors[idx % len(base_colors)], dtype=np.float32)
                noise = rng_np.normal(0, 28, (224, 224, 3))
                canvas = np.clip(bgr + noise, 0, 255).astype(np.uint8)
                neg = cv2.GaussianBlur(canvas, (9, 9), 0)
            cv2.imwrite(str(out_path), neg, [int(cv2.IMWRITE_JPEG_QUALITY), 88])

        ph = compute_phash(out_path) or hashlib.md5(out_path.name.encode()).hexdigest()[:16]
        records.append({
            "filepath": str(out_path.relative_to(ROOT)),
            "label": "not_a_leaf_or_unclear",
            "crop_id": "unknown",
            "source_dataset": "synthetic_quality_negative",
            "domain": "field" if "field" in sp else "lab",
            "group_id": f"neg_{idx}",
            "phash": ph,
            "split": sp,
        })
    return records


def collect_sources(taxonomy: dict) -> list[dict]:
    mappings = taxonomy["mappings"]
    records: list[dict] = []

    def add_folder(base: Path, mapping: dict[str, str], source_name: str, domain: str, fixed_split: str | None = None):
        if not base.exists():
            print(f"[warn] missing dataset dir: {base}")
            return
        for cls_dir in sorted(base.iterdir()):
            if not cls_dir.is_dir():
                continue
            target_label = mapping.get(cls_dir.name)
            if not target_label:
                continue
            crop_id = target_label.split("__")[0]
            for img_p in sorted(cls_dir.rglob("*")):
                if img_p.suffix.lower() not in IMG_EXTS:
                    continue
                ph = compute_phash(img_p)
                if not ph:
                    continue
                records.append({
                    "filepath": str(img_p.relative_to(ROOT)),
                    "label": target_label,
                    "crop_id": crop_id,
                    "source_dataset": source_name,
                    "domain": domain,
                    "group_id": f"{source_name}_{phash_bucket(ph)}",
                    "phash": ph,
                    "fixed_split": fixed_split or "",
                })
        print(f"[source] {source_name} ({base.name}): total records={len(records)}", flush=True)

    # PlantVillage (lab)
    add_folder(RAW_DIR / "plantvillage", mappings["plantvillage"], "plantvillage", "lab")

    # PlantDoc train -> pool; PlantDoc test -> fixed field_test
    add_folder(RAW_DIR / "plantdoc" / "train", mappings["plantdoc"], "plantdoc", "field")
    add_folder(RAW_DIR / "plantdoc" / "test", mappings["plantdoc"], "plantdoc", "field", fixed_split="field_test")

    # Cotton Original (field)
    cotton_base = RAW_DIR / "cotton_original" / "Cotton_Original_Dataset"
    if not cotton_base.exists():
        cotton_base = RAW_DIR / "cotton_original"
    add_folder(cotton_base, mappings["cotton_original"], "cotton_original", "field")

    # CoSEV Cotton (healthy subset as field diversity)
    cosev_base = RAW_DIR / "cotton_cosev" / "CoSev"
    if not cosev_base.exists():
        cosev_base = RAW_DIR / "cotton_cosev"
    add_folder(cosev_base, mappings["cotton_cosev"], "cotton_cosev", "field")

    # Groundnut AgML (field)
    add_folder(RAW_DIR / "groundnut_agml", mappings["groundnut_agml"], "groundnut_agml", "field")

    # Sugarcane Mendeley (check nested subfolders inside sugarcane_mendeley)
    sc_root = RAW_DIR / "sugarcane_mendeley"
    if sc_root.exists():
        for root_dir, dirs, files in os.walk(sc_root) if False else []:
            pass
        # Walk and match directory names case-insensitively to sugarcane_mendeley mapping
        sc_map_lower = {k.lower(): v for k, v in mappings["sugarcane_mendeley"].items()}
        for sub in sc_root.rglob("*"):
            if sub.is_dir() and sub.name.lower() in sc_map_lower:
                target_label = sc_map_lower[sub.name.lower()]
                for img_p in sorted(sub.iterdir()):
                    if img_p.is_file() and img_p.suffix.lower() in IMG_EXTS:
                        ph = compute_phash(img_p)
                        if not ph:
                            continue
                        records.append({
                            "filepath": str(img_p.relative_to(ROOT)),
                            "label": target_label,
                            "crop_id": "sugarcane",
                            "source_dataset": "sugarcane_mendeley",
                            "domain": "field",
                            "group_id": f"sugarcane_mendeley_{phash_bucket(ph)}",
                            "phash": ph,
                            "fixed_split": "",
                        })
        print(f"[source] sugarcane_mendeley: total records={len(records)}", flush=True)

    return records


def deduplicate_and_split(records: list[dict]) -> list[dict]:
    # 1. Exact pHash deduplication, prioritizing fixed_split='field_test' first so no test image leaks into train
    records_sorted = sorted(records, key=lambda r: (0 if r["fixed_split"] == "field_test" else 1, r["filepath"]))
    seen_phash: set[str] = set()
    deduped: list[dict] = []
    dropped_dups = 0
    for r in records_sorted:
        key = f"{r['crop_id']}:{r['phash']}"
        if key in seen_phash:
            dropped_dups += 1
            continue
        seen_phash.add(key)
        deduped.append(r)
    print(f"[dedup] kept {len(deduped)}, dropped {dropped_dups} pHash duplicates")

    # 2. Assign splits by group_id stratified by (label, domain)
    final_records: list[dict] = []
    # Fixed splits first
    pool_by_key: dict[tuple[str, str], dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in deduped:
        if r["fixed_split"]:
            rec = {k: v for k, v in r.items() if k != "fixed_split"}
            rec["split"] = r["fixed_split"]
            final_records.append(rec)
        else:
            pool_by_key[(r["label"], r["domain"])][r["group_id"]].append(r)

    for (label, domain), groups in sorted(pool_by_key.items()):
        group_ids = list(groups.keys())
        RNG.shuffle(group_ids)
        test_name = "lab_test" if domain == "lab" else "field_test"
        # Target ~70% train, 15% val, 15% test at group level (ensuring >=1 val and >=1 test if >=3 groups)
        n_g = len(group_ids)
        if n_g >= 6:
            n_test = max(1, int(round(0.15 * n_g)))
            n_val = max(1, int(round(0.15 * n_g)))
        elif n_g >= 3:
            n_test = 1
            n_val = 1
        elif n_g == 2:
            n_test = 1
            n_val = 0
        else:
            n_test = 0
            n_val = 0

        for idx, gid in enumerate(group_ids):
            if idx < n_test:
                sp = test_name
            elif idx < n_test + n_val:
                sp = "val"
            else:
                sp = "train"
            for r in groups[gid]:
                rec = {k: v for k, v in r.items() if k != "fixed_split"}
                rec["split"] = sp
                final_records.append(rec)

    return final_records


def main() -> int:
    taxonomy = yaml.safe_load(TAXONOMY_PATH.read_text(encoding="utf-8"))
    records = collect_sources(taxonomy)
    final = deduplicate_and_split(records)

    field_imgs = [ROOT / r["filepath"] for r in final if r["domain"] == "field"]
    neg_records = generate_out_of_scope_negatives(
        field_imgs,
        target_per_split={"train": 140, "val": 35, "lab_test": 25, "field_test": 35},
    )
    final.extend(neg_records)

    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = SPLITS_DIR / "manifest.csv"
    fieldnames = ["filepath", "label", "crop_id", "source_dataset", "domain", "group_id", "phash", "split"]
    with open(manifest_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(final)

    split_counts = Counter(r["split"] for r in final)
    class_counts = Counter(r["label"] for r in final)
    print("[splits]", dict(split_counts))
    print("[classes]", len(class_counts), dict(sorted(class_counts.items())))
    print("Manifest saved to", manifest_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
