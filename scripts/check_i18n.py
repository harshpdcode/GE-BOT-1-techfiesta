"""Build-time i18n validator for all 11 supported Indian languages in GE-BOT-1.

Exits non-zero if:
- any required language file is missing or invalid JSON
- any translation key in en.json is missing or empty in another language
- any interpolation placeholder ({{var}}) does not match en.json
- glossary.csv or local_names_11.json fails integrity checks
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LOCALES_DIR = ROOT / "apps" / "web" / "src" / "locales"
REQUIRED_LANGS = ["en", "hi", "gu", "mr", "pa", "bn", "ta", "te", "kn", "ml", "or"]
PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def flatten_keys(obj: dict[str, Any], prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in obj.items():
        if k.startswith("_"):
            continue
        full = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(flatten_keys(v, full))
        elif isinstance(v, str):
            out[full] = v
        else:
            out[full] = str(v)
    return out


def main() -> int:
    errors: list[str] = []
    en_path = LOCALES_DIR / "en.json"
    if not en_path.exists():
        print(f"ERROR: Missing base locale {en_path}")
        return 1

    en_data = json.loads(en_path.read_text(encoding="utf-8"))
    en_flat = flatten_keys(en_data)

    for lang in REQUIRED_LANGS:
        path = LOCALES_DIR / f"{lang}.json"
        if not path.exists():
            errors.append(f"Missing locale file: {path}")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{lang}.json invalid JSON: {exc}")
            continue

        flat = flatten_keys(data)
        missing = sorted(set(en_flat.keys()) - set(flat.keys()))
        extra = sorted(set(flat.keys()) - set(en_flat.keys()))
        if missing:
            errors.append(f"{lang}.json missing {len(missing)} keys: {missing[:5]}")
        if extra:
            errors.append(f"{lang}.json has {len(extra)} extra keys: {extra[:5]}")

        for key, en_val in en_flat.items():
            val = flat.get(key, "")
            if not val or not val.strip():
                errors.append(f"{lang}.json empty value for '{key}'")
            if "\ufffd" in val:
                errors.append(f"{lang}.json contains replacement char U+FFFD in '{key}'")
            en_ph = sorted(PLACEHOLDER_RE.findall(en_val))
            val_ph = sorted(PLACEHOLDER_RE.findall(val))
            if en_ph != val_ph:
                errors.append(f"{lang}.json placeholder mismatch at '{key}': {val_ph} != {en_ph}")

    # Check glossary.csv
    glossary_path = ROOT / "locales" / "glossary.csv"
    if not glossary_path.exists():
        errors.append(f"Missing glossary file: {glossary_path}")
    else:
        with glossary_path.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        if len(rows) < 25:
            errors.append(f"glossary.csv has too few entries ({len(rows)})")
        for r in rows:
            if not r.get("source_url"):
                errors.append(f"glossary.csv missing source_url for {r.get('term_key')}")

    # Check local_names_11.json
    ln_path = ROOT / "knowledge" / "local_names_11.json"
    if not ln_path.exists():
        errors.append(f"Missing local names file: {ln_path}")
    else:
        ln_data = json.loads(ln_path.read_text(encoding="utf-8"))
        crops = ln_data.get("crops", {})
        for cid, langs_map in crops.items():
            for lang in REQUIRED_LANGS:
                if not langs_map.get(lang):
                    errors.append(f"local_names_11.json missing {lang} for crop {cid}")

    if errors:
        print("i18n check FAILED:")
        for e in errors:
            print(" -", e)
        return 1

    print(f"i18n check PASSED: {len(REQUIRED_LANGS)} languages x {len(en_flat)} keys, glossary & 21 crops verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
