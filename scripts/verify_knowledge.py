"""Verify every knowledge-base source_url over HTTP and generate verification_report.md.

For each row in knowledge/interventions.csv:
- UNVERIFIED rows are reported separately and excluded from farmer UI.
- Verified rows must return HTTP 200 and mention both the crop and threat in the
  extracted HTML or PDF text, and must not contain CIB&RC banned pesticides.
"""

from __future__ import annotations

import csv
import io
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

import requests
from PyPDF2 import PdfReader

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_DIR = ROOT / "knowledge"
REPORT_PATH = KNOWLEDGE_DIR / "verification_report.md"

HEADERS = {"User-Agent": "KhetRaksha-KnowledgeVerifier/1.0"}

CROP_ALIASES: dict[str, list[str]] = {
    "tomato": ["tomato"],
    "potato": ["potato"],
    "grape": ["grape", "grapes", "vitis"],
    "maize": ["maize", "corn", "zea mays"],
    "chilli": ["chilli", "chillies", "chili", "capsicum"],
    "groundnut": ["groundnut", "ground nut", "peanut", "arachis"],
    "cotton": ["cotton", "gossypium"],
    "brinjal": ["brinjal", "eggplant", "solanum melongena"],
    "wheat": ["wheat", "triticum"],
    "pomegranate": ["pomegranate", "punica"],
    "soybean": ["soybean", "soyabean", "soya bean", "glycine max"],
    "sugarcane": ["sugarcane", "sugar cane", "saccharum"],
    "onion": ["onion", "allium"],
    "castor": ["castor", "ricinus"],
    "cumin": ["cumin", "cuminum"],
}

# Threat keyword variants to check in official HTML / CIB&RC PDFs
THREAT_ALIASES: dict[str, list[str]] = {
    "tomato_early_blight": ["early blight", "alternaria solani"],
    "tomato_late_blight": ["late blight", "phytophthora infestans"],
    "tomato_septoria_leaf_spot": ["septoria", "septoria lycopersici"],
    "tomato_bacterial_spot": ["bacterial leaf spot", "bacterial spot", "xanthomonas"],
    "tomato_yellow_leaf_curl": ["whitefly", "white fly", "bemisia", "leaf curl"],
    "tomato_fruit_borer": ["fruit borer", "helicoverpa armigera"],
    "potato_late_blight": ["late blight", "phytophthora", "phytopthora"],
    "potato_early_blight": ["early blight", "alternaria solani"],
    "potato_brown_rot_bacterial_wilt": ["brown rot", "bangle blight", "ralstonia", "bacterial wilt"],
    "grape_downy_mildew": ["downy mildew", "downey mildew", "plasmopara viticola"],
    "grape_powdery_mildew": ["powdery mildew", "erysiphe necator", "uncinula necator"],
    "grape_anthracnose": ["anthracnose", "bird", "elsinoe", "gloeosporium"],
    "maize_turcicum_leaf_blight": ["turcicum", "leaf blight", "exserohilum"],
    "maize_common_rust": ["common rust", "rust", "puccinia sorghi"],
    "maize_fall_armyworm": ["fall armyworm", "fall army worm", "spodoptera frugiperda"],
    "chilli_anthracnose": ["anthracnose", "fruit rot", "die back", "die-back", "colletotrichum"],
    "chilli_powdery_mildew": ["powdery mildew", "leveillula taurica"],
    "chilli_bacterial_leaf_spot": ["bacterial leaf spot", "xanthomonas"],
    "chilli_leaf_curl_thrips": ["thrips", "scirtothrips", "leaf curl"],
    "groundnut_tikka_leaf_spot": ["tikka", "late leaf spot", "early leaf spot", "leaf spot", "cercospora"],
    "groundnut_rust": ["rust", "puccinia arachidis"],
    "cotton_alternaria_leaf_blight": ["alternaria", "leaf blight", "leaf spot"],
    "cotton_bacterial_blight": ["bacterial blight", "bacterial leaf blight", "angular leaf spot", "blackarm", "xanthomonas"],
    "cotton_grey_mildew": ["grey mildew", "areolate mildew", "ramularia"],
    "cotton_pink_bollworm": ["pink bollworm", "pink boll worm", "pectinophora", "bollworm"],
    "brinjal_alternaria_leaf_spot": ["alternaria", "leaf spot"],
    "brinjal_cercospora_leaf_spot": ["cercospora", "leaf spot"],
    "brinjal_shoot_fruit_borer": ["shoot and fruit borer", "fruit & shoot borer", "shoot & fruit borer", "leucinodes"],
    "wheat_leaf_rust": ["leaf rust", "brown rust", "puccinia recondita", "rust"],
    "wheat_yellow_rust": ["yellow rust", "stripe rust", "puccinia striiformis"],
    "wheat_powdery_mildew": ["powdery mildew", "blumeria", "erysiphe"],
    "pomegranate_bacterial_blight": ["bacterial blight", "bacterial leaf", "pomegranate"],
    "pomegranate_cercospora_fruit_spot": ["cercospora", "fruit spot", "leaf spot"],
    "pomegranate_leaf_spot_blight": ["leaf spot", "fruit spot", "anthracnose", "blight"],
    "soybean_anthracnose_pod_blight": ["anthracnose", "pod blight", "colletotrichum"],
    "soybean_bacterial_blight": ["bacterial blight", "pseudomonas"],
    "soybean_frog_eye_leaf_spot": ["frog eye", "frog-eye", "cercospora"],
    "sugarcane_red_rot": ["red rot", "glomerella", "colletotrichum"],
    "sugarcane_rust": ["rust", "puccinia"],
    "onion_purple_blotch": ["purple blotch", "alternaria porri"],
    "onion_downy_mildew": ["downy mildew", "peronospora"],
    "onion_thrips": ["thrips", "thrips tabaci"],
    "castor_alternaria_blight": ["alternaria", "blight"],
    "castor_wilt": ["wilt", "fusarium"],
    "cumin_alternaria_blight": ["blight", "alternaria"],
    "cumin_powdery_mildew": ["powdery mildew", "erysiphe"],
}

# Banned pesticides in India per PPQS CIB&RC list (Updated 31.03.2024)
BANNED_ACTIVE_INGREDIENTS = {
    "alachlor", "aldicarb", "aldrin", "benzene hexachloride", "bhc", "benomyl",
    "calcium cyanide", "carbaryl", "chlorbenzilate", "chlordane", "chlorofenvinphos",
    "copper acetoarsenite", "diazinon", "dbcp", "dibromochloropropane", "dichlorvos",
    "dichlorovos", "dicofol", "dieldrin", "dinocap", "endosulfan", "endosulfron",
    "endrin", "ethyl mercury chloride", "ethyl parathion", "edb", "ethylene dibromide",
    "fenarimol", "fenthion", "heptachlor", "lindane", "linuron", "maleic hydrazide",
    "menazon", "methomyl", "methyl parathion", "metoxuron", "nitrofen",
    "paraquat dimethyl sulphate", "pcnb", "pentachlorophenol", "phenyl mercury acetate",
    "phorate", "phosphamidon", "sodium cyanide", "tetradifon", "toxaphene",
    "triazophos", "tridemorph", "trichlorfon", "monocrotophos",
}

CROP_RESTRICTED_BANS = {
    "malathion": {"soybean", "castor", "brinjal", "tomato", "grape"},
    "mancozeb": {"guava", "jowar", "tapioca"},
    "oxyfluorfen": {"potato", "groundnut"},
    "quinalphos": {"jute", "cardamom", "sorghum"},
    "chlorpyriphos": {"ber", "citrus", "tobacco"},
    "chlorpyrifos": {"ber", "citrus", "tobacco"},
}


class HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.skip = False
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "noscript"):
            self.skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript"):
            self.skip = False
        if tag in ("p", "br", "tr", "li", "div", "td", "h1", "h2", "h3", "h4"):
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)

    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self.parts)).strip().lower()


def fetch_source_text(url: str, cache: dict[str, dict]) -> dict:
    if url in cache:
        return cache[url]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        status = resp.status_code
        ct = resp.headers.get("Content-Type", "").lower()
        if status != 200:
            res = {"ok": False, "status": status, "ct": ct, "text": "", "error": f"HTTP {status}"}
        elif "pdf" in ct or url.lower().endswith(".pdf"):
            reader = PdfReader(io.BytesIO(resp.content))
            raw_text = " ".join((page.extract_text() or "") for page in reader.pages)
            norm_text = re.sub(r"\s+", " ", raw_text).strip().lower()
            res = {"ok": True, "status": status, "ct": ct, "text": norm_text, "error": ""}
        else:
            parser = HTMLTextExtractor()
            parser.feed(resp.text)
            res = {"ok": True, "status": status, "ct": ct, "text": parser.text(), "error": ""}
    except Exception as exc:
        res = {"ok": False, "status": 0, "ct": "", "text": "", "error": str(exc)}
    cache[url] = res
    return res


def check_banned(active_ingredient: str, crop_id: str) -> str | None:
    low = active_ingredient.lower()
    for banned in BANNED_ACTIVE_INGREDIENTS:
        if re.search(rf"\b{re.escape(banned)}\b", low):
            return f"Contains CIB&RC banned pesticide: {banned}"
    for restricted, crops in CROP_RESTRICTED_BANS.items():
        if re.search(rf"\b{re.escape(restricted)}\b", low) and crop_id in crops:
            return f"{restricted} is restricted/banned for {crop_id}"
    return None


def main() -> int:
    with open(KNOWLEDGE_DIR / "threats.csv", newline="", encoding="utf-8") as f:
        threats = {row["threat_id"]: row for row in csv.DictReader(f)}

    with open(KNOWLEDGE_DIR / "interventions.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    url_cache: dict[str, dict] = {}
    passed: list[dict] = []
    failed: list[dict] = []
    unverified: list[dict] = []
    per_crop_verified: Counter[str] = Counter()

    for idx, row in enumerate(rows, start=2):
        crop_id = row["crop_id"].strip()
        threat_id = row["threat_id"].strip()
        status_val = row["status"].strip().upper()
        url = row["source_url"].strip()

        if status_val == "UNVERIFIED" or not url or url.upper() in ("UNVERIFIED", "N/A"):
            unverified.append({"line": idx, **row, "reason": "Marked UNVERIFIED / no verified URL"})
            continue

        banned_reason = check_banned(row["active_ingredient_or_practice"], crop_id)
        if banned_reason:
            failed.append({"line": idx, **row, "reason": banned_reason})
            continue

        fetched = fetch_source_text(url, url_cache)
        if not fetched["ok"]:
            failed.append({"line": idx, **row, "reason": f"Fetch failed: {fetched['error']}"})
            continue

        page_text = fetched["text"]
        crop_terms = CROP_ALIASES.get(crop_id, [crop_id])
        crop_hit = any(term in page_text for term in crop_terms)

        threat_row = threats.get(threat_id, {})
        threat_terms = list(THREAT_ALIASES.get(threat_id, []))
        if threat_row.get("name_en"):
            threat_terms.append(threat_row["name_en"].lower())
        if threat_row.get("scientific_name"):
            threat_terms.append(threat_row["scientific_name"].lower().split("(")[0].strip())
        threat_hit = any(term in page_text for term in threat_terms if term)

        if not crop_hit or not threat_hit:
            missing = []
            if not crop_hit:
                missing.append(f"crop({crop_id})")
            if not threat_hit:
                missing.append(f"threat({threat_id})")
            failed.append({"line": idx, **row, "reason": f"Missing mention in source text: {', '.join(missing)}"})
            continue

        passed.append({"line": idx, **row})
        per_crop_verified[crop_id] += 1

    # Write verification_report.md
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = [
        "# Knowledge Base Verification Report",
        "",
        f"- **Generated at:** {now_str}",
        f"- **Source file:** `knowledge/interventions.csv`",
        f"- **Total rows:** {len(rows)}",
        f"- **Passed (verified & HTTP 200 + text match):** {len(passed)}",
        f"- **Failed:** {len(failed)}",
        f"- **UNVERIFIED (excluded from farmer UI):** {len(unverified)}",
        "",
        "## Verified Interventions per Crop",
        "",
        "| Crop ID | Verified Rows |",
        "| --- | ---: |",
    ]
    for crop_id in sorted(CROP_ALIASES.keys()):
        lines.append(f"| `{crop_id}` | {per_crop_verified[crop_id]} |")

    lines.extend([
        "",
        "## Source URL Fetch Summary",
        "",
        "| URL | HTTP Status | Extracted Chars | Result |",
        "| --- | ---: | ---: | --- |",
    ])
    for u, info in sorted(url_cache.items()):
        res_label = "OK" if info["ok"] else f"FAIL ({info['error']})"
        lines.append(f"| {u} | {info['status']} | {len(info['text'])} | {res_label} |")

    lines.extend(["", "## Failed Rows", ""])
    if not failed:
        lines.append("None — 0 failed rows.")
    else:
        lines.append("| CSV Line | Crop | Threat | Practice / Active Ingredient | Reason |")
        lines.append("| ---: | --- | --- | --- | --- |")
        for item in failed:
            lines.append(
                f"| {item['line']} | `{item['crop_id']}` | `{item['threat_id']}` | {item['active_ingredient_or_practice']} | {item['reason']} |"
            )

    lines.extend(["", "## UNVERIFIED Items (Never Shown to Farmers)", ""])
    if not unverified:
        lines.append("None.")
    else:
        lines.append("| CSV Line | Crop | Threat | Tier | Practice / Active Ingredient | Reason |")
        lines.append("| ---: | --- | --- | --- | --- | --- |")
        for item in unverified:
            lines.append(
                f"| {item['line']} | `{item['crop_id']}` | `{item['threat_id']}` | {item['evidence_tier']} | {item['active_ingredient_or_practice']} | {item['reason']} |"
            )

    lines.extend(["", "## Passed Rows Summary", ""])
    lines.append("| CSV Line | Crop | Threat | Type | Practice / Active Ingredient | Source |")
    lines.append("| ---: | --- | --- | --- | --- | --- |")
    for item in passed:
        lines.append(
            f"| {item['line']} | `{item['crop_id']}` | `{item['threat_id']}` | {item['type']} | {item['active_ingredient_or_practice']} | {item['source_name']} |"
        )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Verification complete: passed={len(passed)}, failed={len(failed)}, unverified={len(unverified)}")
    print(f"Report written to {REPORT_PATH}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
