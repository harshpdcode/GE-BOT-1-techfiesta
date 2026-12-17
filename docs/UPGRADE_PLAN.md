# GE-BOT-1 Production Upgrade Plan (Phase 0 Audit & Architecture Blueprint)

> **Scope:** Incremental upgrade of the existing **GE-BOT-1** prototype (`apps/api`, `apps/web`, `ml`, `knowledge`, `scripts`, `tests`, `docs`) into a real, multi-user, provenance-tracked farm monitoring product — without discarding the trained MobileNetV3 classifier (`ml/models/classifier.onnx`), verified 15-crop knowledge base (`knowledge/`), explainable fusion engine (`apps/api/services/decision_engine.py`), Gemini numeric guardrails, or offline PWA scan queue.

---

## 1. Phase 0 Audit Findings & Remediation Map

| Finding | Current State Verified in Repo | Required Upgrade Action |
| --- | --- | --- |
| **A1 — Fake Header Auth** | `apps/api/utils/auth.py` accepts `X-Role` & `X-User-Id` headers and defaults to `farmer_demo`. `apps/web/src/lib/api.ts` sends `X-Role`/`X-User-Id`. | **Phase 0 (Now):** Remove all header-based role/user trusting from `auth.py`, `api.ts`, `ExpertConsolePage.tsx`, and `tests/test_api.py`; reject spoofed headers with `401`. **Phase 1:** Full phone/email + argon2id password login, `HttpOnly` access + rotating refresh cookies, CSRF protection, rate limiting & lockout. |
| **A2 — Missing Registration & Onboarding** | `User` model has only `id, name, role, language, district, simulated, created_at`. | **Phase 1:** Self-service farmer registration, plain-language consent checkboxes, resumable 6-step onboarding wizard (profile, LGD location + GPS, farm basics, current/last crop & Soil Health Card prompt, map boundary draw, robot pairing/visit request), CLI admin bootstrap (`python -m apps.api.cli create-admin`). |
| **A3 — Single Lat/Lon Point Fields** | `Field` stores only centroid `lat, lon` and optional `polygon_json`; `FieldsPage.tsx` has a basic coordinate form without map drawing. | **Phase 2:** Upgrade to `farms` + `plots` + `plot_cells` + `cell_status` with Leaflet-Geoman touch drawing (rectangle/polygon, split N equal parts, edit/merge), server-side `shapely` topology checks & `pyproj.Geod` geodesic area calculation, crop assignment, and configurable `5–25 m` cells (grey = unmeasured). |
| **A4 — No Robot Pipeline** | No `robots`, `patrol_sessions`, `robot_telemetry`, or `sensor_readings` tables or robot endpoints; demo fields exist only via `scripts/seed_demo.py`. | **Phase 3:** Build device-bearer-token Robot API (`/api/robot/heartbeat`, `/sessions`, `/telemetry/batch`, `/readings/batch`, `/scans`, `/mission`), server-side 3m-inset mission planner, zone health engine (`knowledge/zone_rules.json`), and `scripts/simulate_robot.py` posting via the public robot API with `source = simulator`. |
| **A5 — Missing Rule Engines** | No organic fertilizer calculator or next-crop rotation recommender exists. | **Phase 5:** Build explainable, sourced `rotation_engine.py` and `fertilizer_engine.py` (with soil test class adjustments, availability factors, rate caps bounded by ICAR trials, bag rounding, Indian rupee formatting, warnings, and golden tests). |
| **A6 — Separate Expert Role & Officer Map** | `VALID_ROLES` includes `expert`; `/expert` & `/dashboard` sit outside unified admin governance. | **Phase 0/1/6:** Restrict roles strictly to `farmer` and `admin` (with `is_agronomist` flag on admins), protect admin routes, log every admin view of user data to `audit_log`, and merge case queue, fleet management, KB editor, product catalogue, translations, reports, and analytics under `/admin`. |
| **A7 — Limited i18n Coverage** | 4 languages (`en, hi, mr, gu`), ~78 keys each. | **Phase 7:** Expand to 11 languages (`en, hi, gu, mr, pa, bn, ta, te, kn, ml, or`), build `locales/glossary.csv` (150–200 sourced terms), Gemini-assisted glossary-constrained first pass + back-translation check + admin `/admin` review sign-off (`hi, gu, mr` reviewed), build-time completeness/placeholder validator, and self-hosted Noto fonts for all scripts. |
| **A8 — Model Name & Own-Field Gap** | Trained model is `mobilenetv3_large_100` (`metrics.json`: Lab `87.5%`, Field `78.3%` / `94.7%` accepted); `own_field` has 0 images (`pending_team_collection`). | **Phase 8/9:** Keep docs, UI, and TechFiesta slide copy 100% aligned with `ml/reports/metrics.json` (`mobilenetv3_large_100`). Collect own-field photos via `scripts/collect_field_data.md` and re-run `ml/eval.py` when supplied by team. |
| **A9 — NPK/pH Provenance** | Robot hardware measures soil moisture raw, DHT11 air temp & humidity, battery, GPS — **not** NPK/pH/OC. | **Phase 3/4/5:** Enforce provenance tags (`measured_by_robot`, `entered_by_user`, `computed`, `external_api`, `knowledge_base`, `simulator`). Only `soil_tests` (Soil Health Card / lab) carry NPK, pH, EC, OC, S, micronutrients using `knowledge/soil_ratings.json`. |

---

## 2. Database & Alembic Migration Strategy (Preserve Existing Rows)

1. Introduce Alembic (`alembic.ini`, `alembic/env.py`, `alembic/versions/`) in **Phase 1**.
2. Baseline initial revision reflects current tables (`users`, `fields`, `scans`, `alerts`, `escalations`, `weather_cache`, `kb_*`, `audit_log`).
3. Additive upgrade migrations add columns cleanly and create new tables:
   - Existing rows in `users`, `fields`, `scans`, `alerts`, `escalations` remain intact and are flagged `simulated = true` (migrated legacy `expert` role -> `admin` with `is_agronomist = true`).
   - New tables: `refresh_tokens`, `farms`, `plots`, `plot_cells`, `cell_status`, `robots`, `patrol_sessions`, `robot_telemetry`, `sensor_readings`, `soil_tests`, `organic_products`, `fertilizer_plans`, `crop_suggestions`, `service_requests`, `reports`, `translations_review`, `app_settings`.
4. All area, perimeter, containment, and grid cell computations execute on the server with `shapely` and `pyproj.Geod` (stored as GeoJSON + bounding boxes `[min_lat, min_lon, max_lat, max_lon]`).

---

## 3. Exact File Inventory by Phase

### Phase 0 — Audit & Removal of Header-Based Auth
- **Create:** `docs/UPGRADE_PLAN.md`
- **Modify:**
  - `apps/api/utils/auth.py` — Remove `X-Role`/`X-User-Id` header parsing; enforce `VALID_ROLES = {"farmer", "admin"}` and verified signed-token cookie check (returns `401` if unauthenticated).
  - `apps/api/main.py` — Enforce `require_roles("admin")` on escalation resolution; remove `expert` role assumption.
  - `apps/web/src/lib/api.ts` — Remove `"X-Role"` and `"X-User-Id"` headers and role parameters.
  - `apps/web/src/pages/ExpertConsolePage.tsx` — Remove client role/account spoofing arguments from `resolveEscalation` call.
  - `tests/test_api.py` — Add explicit tests verifying `X-Role: admin` and `X-Role: expert` headers fail with `401`; update RBAC check without header spoofing.
  - `docs/PROGRESS.md` — Log Phase 0 completion.

### Phase 1 — Real Auth, Registration, Onboarding Shell, Roles & Audit Log
- **Install Python deps:** `argon2-cffi`, `PyJWT`, `alembic`, `shapely`, `pyproj`.
- **Create:**
  - `alembic.ini`, `alembic/env.py`, `alembic/versions/0001_initial_and_auth.py`
  - `apps/api/cli.py` — `python -m apps.api.cli create-admin` (interactive password prompt, argon2id hash, never logs/stores plaintext)
  - `apps/api/services/auth_service.py` — argon2id password hashing, JWT access tokens, rotating refresh tokens in `refresh_tokens` table, CSRF double-submit token validation, failed-login lockout tracker
  - `apps/api/routers/auth.py` — `/api/auth/register`, `/api/auth/login`, `/api/auth/refresh`, `/api/auth/logout`, `/api/auth/me`, `/api/auth/csrf`
  - `apps/api/routers/onboarding.py` — resumable step-by-step onboarding persistence + LGD village lookup (`knowledge/lgd_locations.json` / sourced Maharashtra & Gujarat LGD hierarchy)
  - `apps/web/src/pages/LoginPage.tsx`, `RegisterPage.tsx`, `OnboardingPage.tsx`
  - `tests/test_auth_and_idor.py` — registration, login, wrong-password lockout, refresh rotation, logout revocation, `X-Role` ignored, admin-only CLI creation, full IDOR isolation tests across farms/plots/scans/plans/cases.

### Phase 2 — Farm Map Drawing, Plots, Crops & Health Grid Cells
- **Create / Modify:**
  - `apps/api/services/geo_service.py` — `pyproj.Geod` geodesic area/perimeter, `shapely` containment/non-overlap validation, server-side equal grid subdivision (`N` parts) and configurable `5–25 m` cell generator (max 400 cells/plot), unit conversion constants (hectare/acre/guntha sourced; optional admin state bigha).
  - `apps/api/routers/farms.py` — CRUD `/api/farms`, `/api/plots`, `/api/plots/{id}/split`, `/api/plots/{id}/cells`, geocoding proxy cache with Nominatim attribution & policy headers.
  - `apps/web/package.json` — add `@geoman-io/leaflet-geoman-free`, `@turf/turf`.
  - `apps/web/src/components/map/FarmMapEditor.tsx` — touch-friendly draw rectangle/polygon, split N parts, edit/delete, Esri Satellite HD + OSM toggle + imagery caveat, live area readouts, offline draft persistence.
  - `apps/web/src/pages/FieldsPage.tsx` (upgraded to Farms & Plots workspace).
  - `tests/test_geometry.py` — geodesic area accuracy (<0.5%), overlap/outside rejection, GeoJSON round-trip, cell counts.

### Phase 3 — Robot API, Mission Planner, Simulator, Zone Engine & Soil Tests
- **Create / Modify:**
  - `knowledge/zone_rules.json`, `knowledge/soil_ratings.json` (Soil Health Card ICAR-IISS thresholds for pH, EC, OC, N, P, K, S, Zn, Fe, Cu, Mn, B with `source_url`)
  - `apps/api/services/zone_engine.py` — Green / Yellow / Red / Grey cell status evaluation (grey when unmeasured/stale; low-confidence findings never red; excess-green plant index).
  - `apps/api/services/mission_planner.py` — 3 m geofence-inset inspection waypoints + nearest-neighbour/TSP ordering.
  - `apps/api/routers/robot.py` — bearer-token robot auth (`/api/robot/heartbeat`, `/sessions`, `/sessions/{id}`, `/telemetry/batch`, `/readings/batch`, `/scans`, `/mission`) with idempotency keys, out-of-order upload support, sensor range validation, farm geofence rejection, missed-heartbeat offline detector.
  - `apps/api/routers/soil.py` — `/api/plots/{id}/soil-tests` with SHC rating classification & stale >2yr warning.
  - `scripts/simulate_robot.py` — public-API robot simulator (`ALLOW_SIMULATOR` gated, `source=simulator`) driving mission waypoints with weather-coupled moisture/temp drift & held-out test leaf photos.
  - `tests/test_robot_and_zones.py`

### Phase 4 — Farmer Dashboard Upgrade, Weather/Wind & Crop Calendar
- **Create / Modify:**
  - `apps/api/services/weather_service.py` — add wind speed, gusts, direction, 5-day summary + historical rainfall normals endpoint via Open-Meteo archive.
  - `apps/web/src/pages/HomePage.tsx` & `apps/web/src/components/dashboard/*` — 12-column responsive farmer home with farm/plot switcher, provenance badges on every value, grey/green/yellow/red map hero + date slider, robot status/visit card, patrol summary, needs-attention action feed, weather & wind compass, soil snapshot, crop calendar, alerts timeline.

### Phase 5 — Next-Crop Suggestion & Scientific Organic Fertilizer Calculator
- **Create / Modify:**
  - `knowledge/crop_region_season.csv` (expanded with bajra, moong, guar, sesame, sunflower, chickpea with retrieved sources), `knowledge/crop_nutrient_targets.csv`, `knowledge/fertilizer_constants.json`
  - `apps/api/services/rotation_engine.py` — rule-based hard filters (season, same-family pathogen lock, pH/EC, water) + transparent weighted soft scores + "do not grow next" list + Gujarat wheat->Kharif (bajra vs moong/groundnut N-credit) explanation.
  - `apps/api/services/fertilizer_engine.py` — STCR/SHC soil adjustments (only cited), first-season nutrient availability factors, practical t/ha caps (explicitly preventing unverified 21.7 t/ha vermicompost extremes), stage splits, SciPy/greedy cost minimizer by waste source (`animal_waste` vs `crop_waste`), whole-bag rounding, `Intl`/INR formatting, agronomic warnings, integrated option (`25/50/75/100%`).
  - `apps/web/src/pages/NextCropPage.tsx`, `apps/web/src/pages/FertilizerPage.tsx`
  - `tests/test_agronomy_engines.py`

### Phase 6 — Unified Admin Panel (`/admin`), Case Queue, Reports & Exports
- **Create / Modify:**
  - `apps/api/routers/admin.py` — admin-only overview metrics, user list + full multi-tab user record (audit-logged reads), activate/deactivate, one-time temp password reset, GDPR/DPDPA-style user JSON/CSV export & deletion, fleet token issuance/rotation, CHC service request workflow, merged expert case queue, KB row editor (rejects rows without `source_url`), organic product/CoA editor, audit log viewer, settings editor.
  - `apps/api/services/report_service.py` — headless Chromium / HTML-to-PDF farm, plot, and regional reports with embedded Noto fonts + CSV/Excel (`.xlsx`) export.
  - `apps/web/src/pages/AdminPage.tsx` (tabs: Overview, Users, Robots, Service Requests, Expert Cases, Knowledge Base, Products, Translations, Audit Log, Settings).
  - `tests/test_admin_and_reports.py`

### Phase 7 — 11-Language Rollout, Glossary & Translation Review Workflow
- **Create / Modify:**
  - `locales/glossary.csv` (~180 agricultural terms), `apps/web/src/locales/{en,hi,gu,mr,pa,bn,ta,te,kn,ml,or}.json`
  - `@fontsource/noto-sans-{gurmukhi,bengali,tamil,telugu,kannada,malayalam,oriya}` bundled in `apps/web/package.json`
  - `knowledge/crops.csv` & `knowledge/threats.csv` expanded `local_name_*` columns for all 11 languages
  - `scripts/check_i18n.py` — fails build on missing keys, placeholder mismatches, or numeric mismatches across all 11 languages.

### Phase 8 — UI Redesign Pass, Animations, Accessibility & Playwright Visual QA
- **Modify:** `apps/web/src/components/Layout.tsx`, dashboard/map/onboarding/drawer components, SVG empty states, skeleton loaders, Framer Motion micro-interactions (`<600ms`), `48px` targets, `>=4.5:1` contrast.
- **Create:** `scripts/visual_qa.py` / Playwright test capturing 12 key screens across `360px`, `768px`, and `1440px` in `en` and `gu` into `docs/screenshots/`, verifying zero horizontal overflow and Lighthouse accessibility >= 90.

### Phase 9 — Final Docs, README, End-to-End Gujarati Script & Deck Alignment
- **Modify:** `README.md` (<10 commands), `docs/ARCHITECTURE.md`, `docs/SECURITY_PRIVACY.md` (with explicit India DPDPA 2023 deployment note), `docs/DEMO_SCRIPT.md`, `docs/JUDGE_QA.md`, `docs/SLIDES_CONTENT.md` (aligned strictly to `mobilenetv3_large_100` & `ml/reports/metrics.json`).
