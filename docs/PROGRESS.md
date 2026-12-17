# GE-BOT-1 Build Progress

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

## Phase 1 — Datasets, Real Training & Honest Evaluation (2026-12-16)
- **Status:** Complete (Checkpoint 1 artifacts generated; continuing to Phases 2 & 3 per user approval)
- **Scope & Datasets (`ml/DATASETS.md`, `ml/taxonomy.yaml`):**
  - **Trained Tier (8 crops, 30 classes incl. `not_a_leaf_or_unclear`):** `tomato`, `potato`, `grape`, `maize`, `chilli`, `cotton`, `groundnut`, `sugarcane` across PlantVillage (CC0 mirror), PlantDoc (CC BY 4.0), Cotton Original & CoSEV (CC BY 4.0), Project-AgML Groundnut (CC BY 4.0), and Mendeley Sugarcane (CC BY 4.0). `brinjal`, `wheat`, `pomegranate`, and `soybean` were moved to Advisory Tier locally (`pomegranate_farm` too small; heavy multi-GB zips deferred to `ml/notebooks/train_ge_bot_1.ipynb`).
  - **Deduplication & Splits (`ml/prepare_splits.py`):** Kept 9,984 unique images (dropped 305 pHash duplicates) + 235 out-of-scope negatives (`train`: 7,033, `val`: 1,514, `lab_test`: 746, `field_test`: 926 with PlantDoc `test/` 100% held out). Zero pHash overlap across split boundaries.
- **Model, Calibration & Export (`ml/train.py`, `ml/severity.py`):**
  - Two-stage CPU training of `mobilenetv3_large_100` (2 head epochs + 4 fine-tune epochs, class-balanced sampling, lab background-replacement field augmentation, `best_val_acc=0.8639`).
  - Validation temperature scaling (`T=0.906`, validation ECE `0.0331 -> 0.0182`) and threshold selection (`likely_conf=0.80, likely_margin=0.15, possible_conf=0.55, possible_margin=0.08`).
  - Exported `ml/models/classifier.onnx` (`16.95 MB`, CPU mean `15.73 ms`) and INT8 quantized `ml/models/classifier_int8.onnx` (`4.45 MB`, CPU mean `80.04 ms`).
- **Evaluation (`ml/eval.py` -> `ml/reports/metrics.json`, `ml/reports/report.md`):**
  - Lab-style test (`n=746`): Top-1 `87.5%`, Crop-aware Top-1 `88.7%`, Top-3 `97.2%`, Accepted Acc @ Threshold `94.5%` (`29.6%` abstain).
  - External field test (`n=926`): Top-1 `78.3%`, Crop-aware Top-1 `83.4%`, Top-3 `92.9%`, Accepted Acc @ Threshold `94.7%` (`34.3%` abstain).
  - Honest lab-vs-field Top-1 gap: `9.2%`. Own-field phone set: `pending_team_collection` (`scripts/collect_field_data.md`).
  - Severity lesion-area estimator (`ml/severity.py`): `86.1%` agreement on 36 held-out leaf images.
- **Tests:** `.venv\Scripts\pytest.exe -v tests/` — **10 passed** (Phase 0 + Phase 1).

## Phase 2 — FastAPI Backend, Explainable Fusion & Gemini Guardrails (2026-12-16)
- **Status:** Complete
- **Database & Models (`apps/api/database.py`, `apps/api/models.py`):** SQLAlchemy schema for `users`, `fields`, `scans`, `alerts`, `escalations`, `weather_cache`, knowledge tables (`kb_crops`, `kb_regions`, `kb_threats`, `kb_interventions`), and `audit_log` (SQLite locally, `DATABASE_URL` configurable for PostgreSQL).
- **Explainable Pipeline (`apps/api/services/decision_engine.py`):** Combines `image_evidence`, `weather_favourability` (Open-Meteo 7d observed + 5d forecast with 1h DB cache, **INDO-BLIGHTCAST** P-days/night-RH model, published TNAU rules, and generic fallback), `stage_susceptibility`, `season_fit`, and haversine `neighbour_signal` into `retake_required`, `likely`, `possible` (no chemical doses), `uncertain`, `healthy`, `healthy_at_risk`, and `advisory_only` states, plus automatic escalation triggers.
- **Gemini Guardrails (`apps/api/services/gemini_service.py`):** Server-side `google-genai` boot model-list verification (`GEMINI_MODEL` -> `GEMINI_FALLBACK_MODEL`), structured JSON second opinion labelled *"AI second opinion, not verified"*, mandatory numeric consistency check discarding hallucinated numbers in simplified text, grounded Ask Khet-Mitra retrieval chat citing verified URLs, and clean offline/template fallbacks.
- **Safety & Privacy (`apps/api/services/knowledge_service.py`, `apps/api/utils/`):** Strictly blocks `status != 'verified'` interventions, strips EXIF location metadata on upload unless farmer consents, enforces `farmer|expert|admin` roles and rate limiting.
- **Tests:** `.venv\Scripts\pytest.exe -v tests/` — **16 passed** (`test_knowledge.py`, `test_ml.py`, `test_api.py`).

## Phase 3 — Farmer-First PWA, i18n, Voice & Offline Queue (2026-12-16)
- **Status:** Complete
- **Frontend Stack (`apps/web/`):** React 18 + Vite + TypeScript + Tailwind CSS + Framer Motion + react-i18next (`gu`, `mr`, `hi`, `en` with self-hosted `@fontsource/noto-sans`, `noto-sans-devanagari`, and `noto-sans-gujarati`).
- **Farmer UX & Accessibility:** Warm paper canvas (`#F7F6F2`), sparing `#2F7D5B` accent green, >= 48px touch targets, 18px base font (plus Large Text, Very Simple Mode, Dark Theme, and `prefers-reduced-motion` support), `/design` component showcase, guided live camera frame (`CameraGuide.tsx` blur/exposure check), voice readout (`speechSynthesis` + `/api/tts` fallback) & voice input (`SpeechRecognition`), and IndexedDB offline scan queue (`idb`) + PWA service worker (`public/sw.js`).
- **Build:** `npm run build` (`tsc -b && vite build`) passed cleanly (`dist/index.html`, JS + font bundles).

## Phase 4 — Expert Console, Field Dashboard & Simulated Data (2026-12-16)
- **Status:** Complete
- **Expert Console (`/expert`):** Demo KVK Pune & SAU Anand extension accounts inspect escalated cases, top-3 calibrated predictions, lesion severity, confirm KB diagnosis, reply in any language, and record consented labels to `ml/feedback/confirmed_labels.csv`.
- **Field Alert Dashboard (`/dashboard`):** Interactive Leaflet map with risk markers across Pune & Gujarat, 4-card KPI strip, crop/block/severity filters, CSV export, one-page print/PDF layout, and persistent `SIMULATED DEMO DATA` ribbon + toggle (`scripts/seed_demo.py` seeding 40 fields, outbreak cluster, and escalations).

## Phase 5 — Evidence Page, Documentation & Final Verification (2026-12-16)
- **Status:** Complete
- **Public Evidence Screen (`/evidence`):** Dynamically renders model card & Recharts Lab-vs-Field bar chart from `/api/metrics`, dataset licence table from `ml/DATASETS.md`, knowledge-base verification summary (`116 passed, 0 failed, 3 UNVERIFIED`), weather rules validation table, assumptions, limitations, and intended users.
- **Docs:** `docs/ARCHITECTURE.md`, `docs/SECURITY_PRIVACY.md`, `docs/DEMO_SCRIPT.md`, `docs/JUDGE_QA.md`, `docs/TRANSLATION_REVIEW.md`, and `README.md`.
- **Tests:** `.venv\Scripts\pytest.exe -v tests/` — **17 passed**.

## Upgrade Phase 0 — Repository Audit, Upgrade Plan & Header Auth Removal (2026-12-17)
- **Status:** Complete (awaiting Phase 0 CHECKPOINT approval)
- **Upgrade Blueprint (`docs/UPGRADE_PLAN.md`):** Documented all 9 audit gaps (`A1`–`A9`), additive SQLite/PostgreSQL + Alembic migration plan preserving existing rows (`simulated = true`), and exact per-phase file inventories across Phases 0–9.
- **Header Auth Removed (`apps/api/utils/auth.py`, `apps/api/main.py`, `apps/web/src/lib/api.ts`, `apps/web/src/pages/ExpertConsolePage.tsx`):**
  - Deleted `X-Role` and `X-User-Id` header parsing and default `farmer_demo` fallback; enforced `VALID_ROLES = {"farmer", "admin"}` and signed `HttpOnly` cookie session verification (`gebot_access`).
  - Removed client-side header spoofing arguments and enabled `credentials: "include"`.
  - Updated escalation resolution route to require `admin` role (`require_roles("admin")`).
- **Verification & Tests:**
  - Confirmed zero remaining `X-Role` / `X-User-Id` references outside negative spoof tests.
  - Added `test_header_auth_is_rejected_and_removed` proving unauthenticated and spoofed `X-Role: admin` / `X-Role: expert` requests fail with `401`.
  - `apps/web`: `tsc -b && vite build` passed cleanly; `.venv\Scripts\pytest.exe -v tests/`: **18 passed**.

## Upgrade Phases 1–6 — Auth, Onboarding, GIS Map Backend, Robot Telemetry, Rule-Based Agronomy & Admin Reports (2026-12-17)
- **Status:** Complete (all 24 backend & integration tests passing; Alembic migration verified)
- **Auth & RBAC (`apps/api/services/auth_service.py`, `apps/api/routers/auth.py`, `apps/api/routers/onboarding.py`, `apps/api/cli.py`, `knowledge/lgd_locations.json`):**
  - Argon2id password hashing, 10-digit Indian mobile / email login, 5-attempt lockout, rotating `HttpOnly` JWT access/refresh cookies, CSRF double-submit protection (`X-CSRF-Token`), `scoped_query` / `require_owned` IDOR enforcement, CLI-only `create-admin`, and 6-step resumable LGD-backed onboarding.
- **Database & Alembic (`alembic/`, `apps/api/models.py`):**
  - Additive schema migration `0001_upgrade_schema` creating `refresh_tokens`, `farms`, `plots`, `plot_cells`, `cell_status`, `robots`, `patrol_sessions`, `robot_telemetry`, `sensor_readings`, `soil_tests`, `organic_products`, `fertilizer_plans`, `crop_suggestions`, `service_requests`, `reports`, `translations_review`, `app_settings`, and preserving legacy tables.
- **GIS, Robot API & Zone Engine (`apps/api/services/geo_service.py`, `mission_planner.py`, `zone_engine.py`, `apps/api/routers/farms.py`, `robot.py`, `scripts/simulate_robot.py`, `knowledge/zone_rules.json`):**
  - Server-side `pyproj.Geod` area & `shapely` containment/overlap checks, polygon grid/line split, 5–25 m health cells (unknown=`grey`, low-confidence=`yellow`, never `green`), 3m-inset mission planner, device bearer-token `/api/robot/*` API with idempotency, geofence, range validation, and public-API simulator.
- **Soil Health Card, Weather, Rotation & Organic Fertilizer Engines (`apps/api/routers/soil.py`, `agronomy.py`, `apps/api/services/weather_service.py`, `rotation_engine.py`, `fertilizer_engine.py`, `knowledge/soil_ratings.json`, `rotation_crops.csv`, `crop_nutrient_targets.csv`, `fertilizer_constants.json`):**
  - Verified ICAR-IISS / TNAU Soil Health Card ratings, Open-Meteo wind speed/gust/direction & historical rainfall normals, transparent rule-based Next-Crop engine (wheat -> bajra vs moong/groundnut N-credit comparison), and LP-bounded Organic Fertilizer calculator (animal vs crop waste filter, availability `ASSUMPTION` tags, whole-bag rounding, INR grouping, pH/EC wood-ash & heavy-rain guardrails).
- **Admin Control Center & Report Generation (`apps/api/routers/admin.py`, `apps/api/services/report_service.py`):**
  - Playwright Chromium PDF farm reports with embedded Noto fonts, `.xlsx` multi-user workbook export, user/robot/product/KB/translation/audit-log management, and audited admin access.
- **Verification:**
  - `.venv\Scripts\alembic.exe upgrade head` succeeded on SQLite schema.
  - `.venv\Scripts\pytest.exe -v tests/`: **24 passed** (`test_auth_and_idor.py`, `test_geometry_robot_agronomy.py`, `test_api.py`, `test_knowledge.py`, `test_ml.py`).

## Upgrade Phases 7–9 — 11-Language UI, Interactive GIS & Agronomy Frontend, Visual QA & Test Users (2026-12-17)
- **Status:** Complete (Visual QA 0 console errors & 0 overflow at 360/768/1440px; `check_i18n.py` passed; pytest verified)
- **11-Language i18n & Noto Fonts (`apps/web/src/i18n.ts`, `apps/web/src/locales/*.json`, `locales/glossary.csv`, `knowledge/local_names_11.json`, `scripts/check_i18n.py`):**
  - Bundled self-hosted `@fontsource/noto-sans-*` packs across 11 Indian languages (`en, gu, mr, hi` reviewed; `pa, bn, ta, te, kn, ml, or` flagged with review banner).
  - Build-time `scripts/check_i18n.py` validates 232 keys × 11 languages, placeholders, glossary sources, and 21 crop names.
- **Full Multi-User Frontend (`apps/web/src/pages/` & `apps/web/src/components/map/FarmMapEditor.tsx`):**
  - `LoginPage`, `RegisterPage` (DPDPA 2023 consent), 6-step resumable `OnboardingPage` (LGD cascading picker + voice read-out + map draw).
  - `FarmMapEditor`: Esri Satellite HD / OSM toggle, Leaflet-Geoman rectangle & polygon tools, plot grid splitting, geodesic area readout (`acres`, `hectares`, `guntha`), 5–25 m zone health grid with date slider and side cell inspection drawer.
  - Upgraded `HomePage` 12-col farmer dashboard (farm/plot switcher, hero map, robot status, patrol summary, Open-Meteo wind direction compass + 5-day forecast, soil snapshot, needs attention, crop calendar, next-crop & organic fertilizer shortcuts, nearby outbreak alerts, SVG empty states, provenance badges).
  - Built `SoilCardPage`, `NextCropPage`, `FertilizerPage`, and 9-tab `AdminPage` (`/admin`) Control Center + XLSX/PDF downloads.
- **Visual QA & Test Accounts (`scripts/visual_qa.py`, `scripts/setup_test_users.py`, `docs/`):**
  - Updated `README.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY_PRIVACY.md`, `docs/DEMO_SCRIPT.md`, `docs/JUDGE_QA.md`, and `docs/SLIDES_CONTENT.md` (`mobilenetv3_large_100` alignment).
  - Playwright Visual QA passed with **0 JS console errors** and **0 horizontal overflow** across `360px`, `768px`, and `1440px` screenshots in `docs/screenshots/`.
  - Local `ge-bot-1.db` seeded with 1 Admin and 2 multi-plot Farmers via `scripts/setup_test_users.py`.
- **Map Precision & i18n Polish (2026-12-17):**
  - Configured Esri World Imagery `maxNativeZoom: 17` (`maxZoom: 21`) and OSM `maxNativeZoom: 19` so deep field zoom scales native satellite imagery instead of fetching placeholder tiles.
  - Added interactive **Point-by-Point Shape** boundary/plot drawing (`FarmMapEditor.tsx`) with live dashed preview lines, undo-last-point, and click-point-1 / finish closure for tilted or irregular plots.
  - Expanded locales to 279 keys × 11 languages (`scripts/check_i18n.py` verified) and wired localized crop names (`cropNames.ts`) + provenance labels across Dashboard, Farms & Map, Soil Card, Next Crop, and Organic Fertilizer screens.
  - Created gitignored local `.env` (server-side `GEMINI_API_KEY` + 32+ byte `JWT_SECRET`) and updated `run.txt`.
