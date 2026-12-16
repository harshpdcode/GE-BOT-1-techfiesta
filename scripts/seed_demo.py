"""Seed ~40 realistic SIMULATED DEMO DATA fields, scans, alerts, and escalations across Pune & Gujarat."""

from __future__ import annotations

import json
import random
import shutil
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.api.config import get_settings
from apps.api.database import SessionLocal
from apps.api.main import init_app_state
from apps.api.models import Alert, Escalation, Field, Scan

RNG = random.Random(2026)

CLUSTERS = [
    ("Maharashtra", "Pune", "Narayangaon", 19.120, 73.975, ["tomato", "grape", "onion", "potato"]),
    ("Maharashtra", "Pune", "Junnar", 19.205, 73.875, ["tomato", "maize", "sugarcane"]),
    ("Maharashtra", "Pune", "Baramati", 18.151, 74.577, ["sugarcane", "grape", "pomegranate"]),
    ("Maharashtra", "Nashik", "Niphad", 20.075, 74.105, ["grape", "tomato", "onion"]),
    ("Gujarat", "Anand", "Anand Block", 22.564, 72.928, ["tomato", "chilli", "wheat", "brinjal"]),
    ("Gujarat", "Banaskantha", "Deesa", 24.258, 72.190, ["potato", "cumin", "groundnut"]),
    ("Gujarat", "Rajkot", "Gondal", 21.961, 70.799, ["groundnut", "cotton", "cumin"]),
    ("Gujarat", "Surat", "Bardoli", 21.124, 73.112, ["sugarcane", "cotton", "brinjal"]),
]

THREAT_BY_CROP = {
    "tomato": ("tomato_early_blight", "Early Blight of Tomato"),
    "potato": ("potato_late_blight", "Late Blight of Potato"),
    "grape": ("grape_downy_mildew", "Downy Mildew of Grape"),
    "maize": ("maize_turcicum_leaf_blight", "Turcicum Leaf Blight of Maize"),
    "chilli": ("chilli_bacterial_leaf_spot", "Bacterial Leaf Spot of Chilli"),
    "groundnut": ("groundnut_tikka_leaf_spot", "Tikka Leaf Spot of Groundnut"),
    "cotton": ("cotton_alternaria_leaf_blight", "Alternaria Leaf Blight of Cotton"),
    "sugarcane": ("sugarcane_rust", "Sugarcane Rust"),
    "onion": ("onion_purple_blotch", "Purple Blotch of Onion"),
    "cumin": ("cumin_alternaria_blight", "Alternaria Blight of Cumin"),
    "wheat": ("wheat_leaf_rust", "Leaf Rust of Wheat"),
    "brinjal": ("brinjal_phomopsis_blight", "Phomopsis Blight of Brinjal"),
    "pomegranate": ("pomegranate_bacterial_blight", "Bacterial Blight of Pomegranate"),
}


def _pick_sample_image() -> Path | None:
    uploads = get_settings().uploads_dir
    splits_dir = ROOT / "ml" / "data" / "raw"
    for p in splits_dir.rglob("*.jpg"):
        dst = uploads / f"sim_leaf_{uuid.uuid4().hex[:8]}.jpg"
        shutil.copy2(p, dst)
        return dst
    return None


def main() -> int:
    init_app_state()
    db = SessionLocal()
    try:
        # Remove old simulated rows to keep seeding idempotent
        db.query(Alert).filter(Alert.simulated.is_(True)).delete()
        db.query(Escalation).filter(Escalation.simulated.is_(True)).delete()
        db.query(Scan).filter(Scan.simulated.is_(True)).delete()
        db.query(Field).filter(Field.simulated.is_(True)).delete()
        db.commit()

        now = datetime.now(timezone.utc)
        sample_img = _pick_sample_image()
        img_str = str(sample_img) if sample_img else None

        created_scans: list[tuple[Field, Scan]] = []
        idx = 0
        # Seed 40 fields across Pune & Gujarat clusters (with concentrated outbreak cluster in Narayangaon Tomato & Deesa Potato)
        for c_idx, (state, district, block, base_lat, base_lon, crop_pool) in enumerate(CLUSTERS):
            for k in range(5):
                idx += 1
                crop_id = "tomato" if (block == "Narayangaon" and k < 4) else ("potato" if (block == "Deesa" and k < 3) else crop_pool[k % len(crop_pool)])
                stage = ["vegetative", "flowering", "fruiting"][(idx + k) % 3]
                lat = round(base_lat + RNG.uniform(-0.025, 0.025), 4)
                lon = round(base_lon + RNG.uniform(-0.025, 0.025), 4)
                fid = f"sim_fld_{idx:03d}"
                fld = Field(
                    id=fid,
                    user_id="farmer_demo",
                    name=f"{block} Plot {k + 1} ({crop_id.title()})",
                    crop_id=crop_id,
                    stage=stage,
                    sowing_date=(now - timedelta(days=RNG.randint(25, 70))).date().isoformat(),
                    state=state,
                    district=district,
                    village_or_block=block,
                    lat=lat,
                    lon=lon,
                    simulated=True,
                )
                db.add(fld)
                db.flush()

                tid, tname = THREAT_BY_CROP.get(crop_id, ("tomato_early_blight", "Foliar Stress"))
                # Determine realistic state distribution
                if block == "Narayangaon" and crop_id == "tomato":
                    d_state = "likely"
                    level = "high"
                    sev_pct, sev_b = 26.5, "high"
                elif block == "Deesa" and crop_id == "potato":
                    d_state = "healthy_at_risk" if k == 0 else "likely"
                    level = "severe" if k == 1 else "watch"
                    sev_pct, sev_b = (2.0, "none") if d_state == "healthy_at_risk" else (34.0, "high")
                elif idx % 6 == 0:
                    d_state = "uncertain"
                    level = "watch"
                    sev_pct, sev_b = 11.0, "moderate"
                else:
                    d_state = "healthy" if idx % 3 == 0 else "likely"
                    level = "low" if d_state == "healthy" else "watch"
                    sev_pct, sev_b = (1.5, "none") if d_state == "healthy" else (14.0, "moderate")

                scan_time = now - timedelta(hours=RNG.randint(2, 120))
                sid = f"sim_scn_{idx:03d}"
                lang = "gu" if state == "Gujarat" else "mr"
                reasons = [
                    f"Simulated humid spell near {block}",
                    f"Crop is at {stage}, a sensitive growth stage",
                ]
                if block == "Narayangaon" and crop_id == "tomato":
                    reasons.append("4 confirmed/likely tomato early blight reports within 10 km in last 14 days")

                sc = Scan(
                    id=sid,
                    field_id=fid,
                    user_id="farmer_demo",
                    image_path=img_str,
                    exif_stripped=True,
                    crop_id=crop_id,
                    stage=stage,
                    language=lang,
                    tier="trained" if crop_id in ("tomato", "potato", "grape", "maize", "chilli", "groundnut", "cotton", "sugarcane") else "advisory",
                    quality_json=json.dumps({"ok": True, "reason": "ok", "leaf_coverage_pct": 78.0}),
                    predictions_json=json.dumps([{"class_id": f"{crop_id}__{d_state}", "crop_id": crop_id, "threat_id": tid, "is_healthy": d_state == "healthy", "probability": 0.87}]),
                    severity_json=json.dumps({"lesion_pct": sev_pct, "bucket": sev_b, "leaf_coverage_pct": 78.0, "note": "estimate from this photo"}),
                    risk_json=json.dumps({"image_evidence": 0.87, "weather_favourability": 0.78, "stage_susceptibility": 0.85, "season_fit": 0.85, "neighbour_signal": 0.8 if block == "Narayangaon" else 0.2, "combined_risk_score": 0.82, "reasons": reasons}),
                    decision_state=d_state,
                    top_threat_id=tid if d_state != "healthy" else None,
                    lat=lat,
                    lon=lon,
                    simulated=True,
                    created_at=scan_time,
                )
                db.add(sc)
                created_scans.append((fld, sc))

                if level in ("watch", "high", "severe"):
                    db.add(
                        Alert(
                            id=f"sim_al_{idx:03d}",
                            field_id=fid,
                            scan_id=sid,
                            threat_id=tid,
                            crop_id=crop_id,
                            level=level,
                            title=f"{tname} ({'Nearby Outbreak' if block == 'Narayangaon' and crop_id == 'tomato' else d_state.replace('_', ' ')})",
                            reasons_json=json.dumps(reasons),
                            status="active",
                            is_outbreak_alert=(block == "Narayangaon" and crop_id == "tomato" and k == 0),
                            simulated=True,
                            created_at=scan_time,
                        )
                    )

        # Seed 4 demo escalations (2 resolved with median ~3h response, 2 pending for live expert demo)
        esc_specs = [
            ("sim_esc_001", created_scans[5][1], "pending", "high", "Low model confidence on chilli leaf curl vs thrips damage", None, None, None),
            ("sim_esc_002", created_scans[11][1], "pending", "critical", "High severity potato late blight under Indo-Blightcast alert", None, None, None),
            ("sim_esc_003", created_scans[17][1], "resolved", "medium", "Advisory-tier cumin leaf browning check", "cumin_alternaria_blight", "expert_sau_anand", "પ્રારંભિક તબક્કે ઝાંખું પડવું અલ્ટરનેરિયા હોઈ શકે છે; ખેતરમાં પાણી ભરાવા ન દો અને પ્રમાણિત મેન્કોઝેબ 75% WP નો છંટકાવ તપાસો."),
            ("sim_esc_004", created_scans[2][1], "resolved", "medium", "Farmer requested confirmation on tomato spots", "tomato_early_blight", "expert_kvk_pune", "खालची रोगट पाने काढून नष्ट करा आणि संध्याकाळी वरून पाणी देणे टाळा."),
        ]
        for eid, sc, st, urg, rsn, conf_tid, exp_id, reply in esc_specs:
            ct = sc.created_at
            res_t = (ct + timedelta(hours=3, minutes=15)) if st == "resolved" else None
            db.add(
                Escalation(
                    id=eid,
                    scan_id=sc.id,
                    field_id=sc.field_id,
                    farmer_id="farmer_demo",
                    status=st,
                    urgency=urg,
                    reason=rsn,
                    confirmed_threat_id=conf_tid,
                    expert_id=exp_id,
                    expert_reply=reply,
                    reply_language="gu" if "cumin" in (conf_tid or "") else "mr",
                    farmer_consent_retrain=False,
                    simulated=True,
                    created_at=ct,
                    resolved_at=res_t,
                )
            )

        db.commit()
        print(f"Seeded {len(created_scans)} simulated demo fields & scans across Pune & Gujarat.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
