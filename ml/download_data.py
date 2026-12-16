"""Download and extract verified CC-licensed open datasets into ml/data/raw/."""

from __future__ import annotations

import os
import subprocess
import sys
import zipfile
from pathlib import Path

import requests
import yaml
from datasets import load_dataset

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "ml" / "data" / "raw"
TAXONOMY_PATH = ROOT / "ml" / "taxonomy.yaml"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; KhetRaksha-ML/1.0)"}


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 10_000:
        print(f"[skip] {dest.name} already exists ({dest.stat().st_size / 1e6:.1f} MB)")
        return
    print(f"[download] {url} -> {dest}")
    with requests.get(url, headers=HEADERS, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
    print(f"[done] {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")


def download_plantdoc() -> None:
    out_dir = RAW_DIR / "plantdoc"
    if (out_dir / "train").exists() and (out_dir / "test").exists() and any((out_dir / "test").rglob("*.jpg")):
        print("[skip] plantdoc already extracted", flush=True)
        return
    print("[hf] Exporting agyaatcoder/PlantDoc (IIT Gandhinagar CC BY 4.0) train & test splits...", flush=True)
    for split in ("train", "test"):
        ds = load_dataset("agyaatcoder/PlantDoc", split=split)
        saved = 0
        for idx, row in enumerate(ds):
            cats = row.get("objects", {}).get("category", [])
            if not cats:
                continue
            # Use dominant/first category per leaf image
            cat = cats[0].replace("/", "_")
            cls_dir = out_dir / split / cat
            cls_dir.mkdir(parents=True, exist_ok=True)
            img = row["image"].convert("RGB")
            img_id = row.get("image_id", idx)
            img.save(cls_dir / f"{img_id}_{idx}.jpg", quality=92)
            saved += 1
        print(f"[done] plantdoc/{split}: {saved} images saved", flush=True)


def download_sugarcane() -> None:
    out_dir = RAW_DIR / "sugarcane_mendeley"
    if out_dir.exists() and any(out_dir.rglob("*.jpg")):
        print("[skip] sugarcane_mendeley already extracted")
        return
    rf = requests.get(
        "https://data.mendeley.com/public-api/datasets/7fbnxcbnhp/files?folder_id=root&version=2",
        headers=HEADERS,
        timeout=30,
    )
    rf.raise_for_status()
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in rf.json():
        fname = f.get("filename", "")
        if fname in ("Diseases.zip", "Healthy Leaves.zip"):
            arc = RAW_DIR / f"sugarcane_{fname.replace(' ', '_')}"
            download_file(f["content_details"]["download_url"], arc)
            with zipfile.ZipFile(arc, "r") as zf:
                zf.extractall(out_dir)
    print("[done] sugarcane_mendeley extracted")


def export_hf_dataset(repo: str, out_dir: Path, mapping: dict[str, str], max_per_class: int = 350) -> None:
    if out_dir.exists() and any(out_dir.rglob("*.jpg")):
        print(f"[skip] {out_dir.name} already exported")
        return
    print(f"[hf] Loading {repo} (streaming/filtered, max {max_per_class}/class)...")
    ds = load_dataset(repo, split="train", streaming=True)
    label_names = ds.features["label"].names
    target_indices = {
        idx: name for idx, name in enumerate(label_names) if name in mapping
    }
    counts: dict[str, int] = {name: 0 for name in target_indices.values()}
    out_dir.mkdir(parents=True, exist_ok=True)
    for idx, row in enumerate(ds):
        lbl_idx = row["label"]
        if lbl_idx not in target_indices:
            continue
        raw_cls = target_indices[lbl_idx]
        if counts[raw_cls] >= max_per_class:
            if all(c >= max_per_class for c in counts.values()):
                break
            continue
        cls_dir = out_dir / raw_cls
        cls_dir.mkdir(parents=True, exist_ok=True)
        img = row["image"].convert("RGB")
        img.save(cls_dir / f"{idx:06d}.jpg", quality=92)
        counts[raw_cls] += 1
    print(f"[done] {repo} exported:", counts)


def main() -> int:
    taxonomy = yaml.safe_load(TAXONOMY_PATH.read_text(encoding="utf-8"))
    mappings = taxonomy["mappings"]

    # 1. PlantDoc (CC BY 4.0)
    download_plantdoc()

    # 2. PlantVillage filtered target classes (CC0 1.0 mirror)
    export_hf_dataset(
        "BrandonFors/Plant-Diseases-PlantVillage-Dataset",
        RAW_DIR / "plantvillage",
        mappings["plantvillage"],
        max_per_class=260,
    )

    # 3. Groundnut (Project-AgML CC BY 4.0)
    export_hf_dataset(
        "Project-AgML/groundnut_leaf_disease_classification",
        RAW_DIR / "groundnut_agml",
        mappings["groundnut_agml"],
        max_per_class=300,
    )

    # 4. Sugarcane (Mendeley CC BY 4.0)
    download_sugarcane()
    return 0


if __name__ == "__main__":
    sys.exit(main())
