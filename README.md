# GE-BOT-1 — Multi-User Field Monitoring, Smart Robotics & Precision Agronomy

**GE-BOT-1** upgrades calibrated crop disease vision (`mobilenetv3_large_100` ONNX) into a full multi-user farm monitoring platform: farmers register with Argon2id + `HttpOnly` JWT authentication, complete 6-step LGD-backed onboarding, draw farm boundaries and crop plots on Esri Satellite / OpenStreetMap imagery, inspect red/yellow/green/grey field health cells powered by **GE-BOT-1 robot patrols** (`measured_by_robot`) and phone leaf scans, track **Soil Health Card** limits (ICAR-IISS / TNAU), generate **rule-based next-crop rotation plans**, compute **whole-bag scientific organic fertilizer plans**, and download **Gujarati/Hindi/Marathi/English Farm Health PDF reports** via an audited Admin Control Center.

> **Honesty, Provenance & Safety Rules:**
> - **Provenance everywhere:** Every displayed value carries its source (`measured_by_robot`, `entered_by_user`, `computed`, `external_api`, `knowledge_base`, or `simulator`).
> - **Unknown is NEVER green:** Unobserved or stale map cells stay **grey** (`No data yet`). Low-confidence findings count as **yellow (`Watch`)**, never `Red`.
> - **Zero fake metrics & verified agronomy:** All ML figures come directly from [`ml/reports/metrics.json`](ml/reports/metrics.json); `UNVERIFIED` KB rows never reach farmers; robot sensors measure moisture, temp, humidity & GPS (NPK/pH/OC come strictly from farmer Soil Health Cards).

## Quick Start

```powershell
# 1. Virtual environment & dependencies
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements-ml.txt

# 2. Configure .env (GEMINI_API_KEY stays server-side only)
copy .env.example .env

# 3. Run Alembic schema migrations (preserves existing rows)
.\.venv\Scripts\alembic.exe upgrade head

# 4. Create the first Admin account via CLI (never stored in git)
.\.venv\Scripts\python.exe -m apps.api.cli create-admin

# 5. Optional: Create realistic sample farmer + admin accounts with populated farms, plots & robot patrol
.\.venv\Scripts\python.exe -m scripts.setup_test_users

# 6. Validate 11-language translations & run full backend test suite
.\.venv\Scripts\python.exe scripts\check_i18n.py
.\.venv\Scripts\pytest.exe -v tests\

# 7. Build the React + Leaflet-Geoman + 11-language Noto PWA frontend
cd apps\web; npm install; npm run build; cd ..\..

# 8. Start FastAPI server (API + Web UI on port 8000)
.\.venv\Scripts\uvicorn.exe apps.api.main:app --host 127.0.0.1 --port 8000
```

## Key URLs
- `/` — Farmer Dashboard (Zone Health Map, Robot Status, Weather & Wind Compass, Soil Snapshot, Needs Attention, Next Crop, Organic Plan, Crop Calendar, Alerts)
- `/login`, `/register`, `/onboarding` — Argon2id + cookie session auth & 6-step LGD farm onboarding
- `/fields` — Interactive Esri Satellite / OSM map editor (rectangle & polygon tools, NxM plot splitting, server `pyproj.Geod` area, `5–25 m` health grid)
- `/scan` — Guided foliar leaf scanner (offline IndexedDB queue + plot/cell tagging)
- `/soil` — Guided Soil Health Card entry & ICAR-IISS / TNAU ratings
- `/rotation` — Rule-based Next-Crop rotation engine (legume N-credit trade-offs + sourced climate/family filters)
- `/fertilizer` — Bounded-LP Organic Fertilizer & Compost Calculator (animal vs crop waste, whole-bag rounding, INR currency formatting)
- `/admin` — Admin Control Center (Overview KPIs, User inspection + PDF/XLSX export + temp password reset, Expert Case Queue, Robot Fleet tokens, Service Requests, Organic Products, KB Verification, Translations, Audit Log)
- `/evidence` — Live Model Card & metrics read from [`ml/reports/metrics.json`](ml/reports/metrics.json)

## Repository Layout
- `alembic/` — Schema migrations (`0001_upgrade_schema`).
- `apps/api/` — FastAPI app, routers (`auth`, `onboarding`, `farms`, `soil`, `robot`, `agronomy`, `admin`), services (`geo_service`, `zone_engine`, `mission_planner`, `rotation_engine`, `fertilizer_engine`, `weather_service`, `report_service`).
- `apps/web/` — React 18 + Vite + TypeScript + Tailwind + Framer Motion + Leaflet/Geoman + Turf + 11-language i18next PWA.
- `knowledge/` — Verified crop/threat/intervention CSVs, `soil_ratings.json`, `zone_rules.json`, `lgd_locations.json`, `crop_nutrient_targets.csv`, `fertilizer_constants.json`, `rotation_crops.csv`, `local_names_11.json`.
- `locales/glossary.csv` & `scripts/check_i18n.py` — 11-language domain glossary and build-time translation validator.
- `scripts/` — `setup_test_users.py`, `simulate_robot.py` (talks to public `/api/robot/*` API), `visual_qa.py` (Playwright multi-viewport QA), `verify_knowledge.py`.
- `docs/` — `UPGRADE_PLAN.md`, `SECURITY_PRIVACY.md`, `DEMO_SCRIPT.md`, `JUDGE_QA.md`, `SLIDES_CONTENT.md`, `PROGRESS.md`, `screenshots/`.
