# GE-BOT-1 System Architecture

```mermaid
flowchart LR
  Farmer["Farmer PWA (React + Vite + Leaflet/Geoman + IndexedDB + 11 Languages)"] -->|"HttpOnly JWT + X-CSRF-Token"| API["FastAPI Multi-User Backend (apps/api)"]
  Admin["Admin & Agronomist Control Center (/admin)"] -->|"Audited RBAC (farmer|admin)"| API
  Robot["GE-BOT-1 Field Robot / Simulator (APM 2.8 + ESP32-S3 + RPi)"] -->|"Device Bearer Token (/api/robot/*)"| API

  subgraph Backend_Services["Explainable & Provenance-Tracked Services"]
    Geo["GIS Service (shapely + pyproj.Geod + 5-25m Plot Cells)"]
    Zone["Zone Health Engine (Green / Yellow / Red / Grey)"]
    CV["MobileNetV3-Large ONNX (T=0.906) + Quality Gate"]
    OM["Open-Meteo Weather, Wind & Rainfall Archive (1h Cache)"]
    Agron["Rotation & Organic Fertilizer Engines (Sourced Rules + LP)"]
    Rep["Playwright Chromium PDF & XLSX Exporter (Noto Fonts)"]
  end

  API --> Geo
  API --> Zone
  API --> CV
  API --> OM
  API --> Agron
  API --> Rep
  API --> DB[("SQLite / PostgreSQL + Alembic + Audit Log")]
```

## Key Design Decisions

1. **Zero Header Spoofing Auth & IDOR Protection:** Argon2id password hashing, 10-digit Indian mobile/email login, `HttpOnly` JWT access + rotating refresh cookies, CSRF double-submit tokens (`X-CSRF-Token`), and centralized `scoped_query` / `require_owned` filters across all farmer resources.
2. **GIS Source of Truth on Server:** While Leaflet-Geoman and Turf provide responsive client previews at `360px+` mobile widths, `shapely` and `pyproj.Geod` recompute geodesic areas and validate containment/non-overlap on every plot write.
3. **Provenance & Honest Color Mapping:** Cells without observations in the freshness window remain **grey** (`No data yet`), low-confidence scans become **yellow** (`Watch`), and simulated robot data uses the identical public `/api/robot/*` endpoints tagged `source = simulator`.
4. **Hardware Sensor Boundaries:** The ESP32-S3 measures soil moisture, ambient temperature, humidity, and battery voltage (`measured_by_robot`); NPK, pH, EC, and organic carbon enter strictly through farmer-submitted Soil Health Cards (`entered_by_user`).
5. **11-Language Offline PWA & Guardrailed AI:** Bundled Noto Sans font packs (`en, hi, gu, mr, pa, bn, ta, te, kn, ml, or`), build-validated keys (`scripts/check_i18n.py`), IndexedDB offline scan queue, and numeric-guarded Gemini fallback templates.
