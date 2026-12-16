# KhetRaksha Build Progress

## Phase 0 — Research and Verified Knowledge Base (2026-12-16)
- **Status:** Complete (awaiting CHECKPOINT 0 approval)
- **Regions:** Mapped all 15 Planning Commission agro-climatic zones (`knowledge/agro_climatic_zones.csv`) and 16 demo districts across Maharashtra (Zone 9 Western Plateau & Hills + Zone 12 West Coast Plains & Ghat) and Gujarat (Zone 13 Gujarat Plains & Hills) in `knowledge/regions.csv`.
- **Crops & Seasons:** Finalized 15 regional crops (`knowledge/crops.csv`, `knowledge/crop_region_season.csv`):
  - **Trained Tier (12 crops):** `tomato`, `potato`, `grape`, `maize`, `chilli`, `groundnut`, `cotton`, `brinjal`, `wheat`, `pomegranate`, `soybean`, `sugarcane`.
  - **Advisory Tier (3 crops):** `onion`, `castor`, `cumin`.
- **Threats & Interventions:** Compiled 45 crop threats (`knowledge/threats.csv`, `knowledge/threat_crop.csv`) including quarantine/notifiable flagging for `potato_brown_rot_bacterial_wilt` (*Ralstonia solanacearum*), and 119 intervention rows (`knowledge/interventions.csv`) using official **CIB&RC Major Uses of Pesticides (as on 30.09.2026)** PDFs and **TNAU Agritech Portal** crop protection factsheets, excluding all CIB&RC banned/crop-restricted molecules.
- **Weather Rules & Helplines:** Implemented **INDO-BLIGHTCAST** (ICAR-CPRI, DOI `10.1080/09670874.2016.1210839`), 6 published indicative TNAU criteria, and a clearly labelled `"generic, not validated"` fallback in `knowledge/weather_rules.json`; verified Kisan Call Centre (`1800-180-1551` / `1551`) in `knowledge/helplines.json`.
- **Verification & Tests:**
  - `python scripts\verify_knowledge.py`: **116 passed, 0 failed, 3 UNVERIFIED** (`knowledge/verification_report.md`).
  - `.venv\Scripts\pytest.exe -v tests/test_knowledge.py`: **6 passed in 0.18s**.
