# KhetRaksha — AI-Based Crop Disease & Pest Early Warning

**KhetRaksha** combines calibrated leaf computer vision, 7-day + 5-day Open-Meteo weather-risk rules (including **INDO-BLIGHTCAST**), crop stage/season context, and nearby outbreak signals into explainable, local-language guidance (Gujarati, Marathi, Hindi, English) backed by verified Indian agricultural sources — with automatic escalation to KVK/SAU experts whenever the model is uncertain.

> **Honesty & Safety Commitments:** Zero invented facts (`status=UNVERIFIED` rows never reach farmers) • All metrics read live from [`ml/reports/metrics.json`](ml/reports/metrics.json) • Numeric-checked Gemini simplifier • Simulated Pune/Gujarat fields clearly tagged `SIMULATED DEMO DATA`.

## Quick Start (Under 10 Commands)

```powershell
# 1. Create virtual environment & install Python dependencies
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Configure environment variables (optional GEMINI_API_KEY stays server-side only)
copy .env.example .env

# 3. Verify knowledge base URLs & run test suite
.\.venv\Scripts\pytest.exe -v tests\

# 4. Seed 40 simulated demo fields/alerts across Pune & Gujarat (optional for dashboard demo)
.\.venv\Scripts\python.exe scripts\seed_demo.py

# 5. Build the React PWA frontend (pre-bundled Noto Sans Gujarati & Devanagari fonts)
cd apps\web; npm install; npm run build; cd ..\..

# 6. Start the full-stack FastAPI server (serves API + built PWA on port 8000)
.\.venv\Scripts\uvicorn.exe apps.api.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` (or `/design`, `/expert`, `/dashboard`, `/evidence`, `/docs` for OpenAPI).

## Repository Layout

- `knowledge/` — Verified crop/region/season/threat/intervention CSVs, `weather_rules.json` (Indo-Blightcast + TNAU rules + generic fallback), `helplines.json` (KCC `1800-180-1551`), and `verification_report.md`.
- `ml/` — Dataset registry (`DATASETS.md`), split deduplication (`prepare_splits.py`), two-stage MobileNetV3-Large trainer + temperature calibration + ONNX export (`train.py`), lesion severity estimator (`severity.py`), evaluation (`eval.py` -> `reports/metrics.json`, `reports/report.md`), and Colab GPU notebook (`notebooks/train_khetraksha.ipynb`).
- `apps/api/` — FastAPI backend, SQLite/PostgreSQL models, explainable decision fusion engine, Open-Meteo 1h weather cache, Gemini guardrails, EXIF stripper, and RBAC routes.
- `apps/web/` — Offline-first React + TypeScript + Tailwind + Framer Motion + Leaflet + Recharts + IndexedDB PWA.
- `scripts/` — Knowledge verifier (`verify_knowledge.py`), demo seeder (`seed_demo.py`), own-field collection guide (`collect_field_data.md`).
- `docs/` — `ARCHITECTURE.md`, `SECURITY_PRIVACY.md`, `DEMO_SCRIPT.md`, `JUDGE_QA.md`, `RESEARCH_LOG.md`, `TRANSLATION_REVIEW.md`, `PROGRESS.md`.
