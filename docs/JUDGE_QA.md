# KhetRaksha Judge Q&A Preparation

### 1. Why do lab-trained crop disease models fail in real fields, and what did you do?
- **Problem:** PlantVillage photos are shot on plain grey/black studio backgrounds, causing CNNs to overfit to studio lighting and drop sharply on outdoor leaves.
- **What we did:** (a) Mixed lab data with real-field datasets (`PlantDoc`, `Cotton Original/CoSEV`, `Project-AgML Groundnut`, `Mendeley Sugarcane`); (b) applied random background replacement, blur, shadow jitter, and JPEG artifacts during training (`ml/train.py`); (c) strictly held out `PlantDoc/test/` and split all datasets by `phash` perceptual-hash cluster (`ml/prepare_splits.py`, dropping 305 near-duplicates); and (d) evaluated Lab (`746` images) and External Field (`926` images) separately in `ml/reports/metrics.json` — reporting an honest **9.2% Top-1 lab-vs-field gap** (`87.5%` lab vs `78.3%` field).

### 2. How does your uncertainty & abstention logic work?
- After validation-set temperature scaling (`T = 0.906`, reducing validation ECE from `0.0331` to `0.0182`), `ml/train.py` optimizes both confidence and Top-1 vs Top-2 margin thresholds on validation data (`likely_conf = 0.80`, `likely_margin = 0.15`, `possible_conf = 0.55`, `possible_margin = 0.08`) plus a dedicated `not_a_leaf_or_unclear` class.
- On the external field test set, abstaining on uncertain cases (`34.3%`) raises **accepted accuracy to 94.7%** — matching lab accuracy while safely routing ambiguous cases to KVK experts.

### 3. How do you prevent Gemini / LLMs from inventing pesticide doses?
- **Strict Separation:** Gemini is never asked to invent a treatment. All chemical recommendations come exclusively from verified **CIB&RC label claims (as of 30.09.2026)** and **TNAU Agritech Portal** rows in `knowledge/interventions.csv` with `status == "verified"`.
- **Mandatory Numeric Guard (`check_numeric_consistency`):** Whenever Gemini simplifies verified KB JSON into grade-5 Hindi/Marathi/Gujarati, every number extracted from Gemini's output (including Indic numerals) is checked against numbers in the verified KB record (`dose`, `water_volume`, `waiting_period_days`). Any mismatch discards the LLM text and falls back to a pre-written template.
- **No chemical sprays on uncertainty:** When state is `possible`, `advisory_only`, or `uncertain`, the API physically strips all chemical interventions (`allow_chemical=False`).

### 4. How did you verify data licences and exclude unsafe sources?
- **Knowledge Layer:** Official Indian sources (`ppqs.gov.in` CIB&RC MUP PDFs, TNAU Agritech, ICAR-CPRI Indo-Blightcast, Planning Commission 15 Agro-Climatic Zones, `dackkms.gov.in` KCC helpline). Explicit `verification_report.md` verifies all 116 active URLs (`0` failed, `3` marked `UNVERIFIED` and blocked from farmer UI). All banned/restricted molecules on CIB&RC's list were excluded.
- **Vision Datasets:** Audited in `ml/DATASETS.md`. Only `CC0 1.0` and `CC BY 4.0` datasets were trained on; **IP102** (academic/non-commercial-only licence) and tiny root-folder archives (`Real-Farm Pomegranate`) were intentionally excluded.

### 5. How do you protect smallholder farmer privacy and consent?
- EXIF GPS metadata and camera info are stripped automatically on upload via Pillow re-encoding unless `exif_consent=true` is explicitly toggled. No sensitive personal IDs are collected, and Gemini keys live strictly server-side in `.env`. Expert-confirmed labels feed `ml/feedback/confirmed_labels.csv` only with farmer consent.

### 6. How does KhetRaksha scale to new crops, languages, and states?
- **Zero-code data expansion:** New states/districts add rows to `knowledge/regions.csv` and `crop_region_season.csv`. New languages drop a JSON file in `apps/web/src/locales/` plus `local_name_<lang>` columns in CSVs.
- **Tiered Honesty:** Newly added crops start immediately in the **Advisory Tier** (weather + symptom triage + expert escalation) until sufficient field images allow graduating them into the ONNX **Trained Tier** (via the included GPU notebook `ml/notebooks/train_khetraksha.ipynb`).

### 7. What is the operating cost for an FPO or KVK?
- Inference runs on CPU using a `4.45 MB` INT8 or `16.95 MB` FP32 ONNX model (~15.7 ms/image), requiring zero GPU servers in production. Weather uses Open-Meteo (free under 10,000 non-commercial calls/day with 1h caching; commercial deployments require an Open-Meteo licence). SQLite runs standalone, scaling cleanly to PostgreSQL via `DATABASE_URL`.

### 8. What would you do next with more time?
- Collect the 300+ local Pune/Anand smartphone photos into `ml/data/own_field/` (`scripts/collect_field_data.md`) for true district-level evaluation; train the 4 deferred Colab GPU crops (`brinjal`, `wheat`, `pomegranate`, `soybean`); add Punabi/Tamil/Telugu/Bengali/Kannada translations signed off by KVK agronomists; and connect telemetry streams from the **GE-Bot-1** field robot as automated scan inputs.
