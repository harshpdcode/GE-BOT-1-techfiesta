# KhetRaksha System Architecture

```mermaid
flowchart LR
  Farmer["Farmer PWA (React + Vite + IndexedDB + Voice)"] -->|"HTTPS / Image + Context"| API["FastAPI Backend (apps/api)"]
  Officer["KVK Expert & Officer Dashboard"] -->|"RBAC X-Role / Filters"| API

  subgraph Inference_and_Context["Explainable Decision Pipeline"]
    QG["Image Quality Gate (Laplacian Blur + Brightness + Leaf %)" ] --> CV["MobileNetV3-Large ONNX + Temp Scaling (T=0.906)"]
    CV --> Fusion["Fusion Engine (Image + Weather + Stage + Season + Neighbours)"]
    OM["Open-Meteo 7d+5d Weather (1h SQLite Cache) + Indo-Blightcast"] --> Fusion
    KB["Verified Knowledge Base (ICAR / SAU / CIB&RC only)"] --> Fusion
    Fusion -->|"Likely / Possible / Uncertain / Healthy-at-Risk"| Guard["Gemini Guardrail (JSON 2nd Opinion + Numeric-Checked Simplifier)"]
  end

  API --> QG
  API --> DB[("SQLite / PostgreSQL + Audit Log")]
```

## Key Design Decisions

1. **Single Python backend for ML & API:** ONNX Runtime (`ml/models/classifier.onnx`, ~15.7 ms CPU latency) runs directly inside FastAPI without heavy worker queues, Redis, or MinIO.
2. **Evidence & Guardrail Separation:** Gemini never generates pesticide recommendations from memory. Recommendations always originate from `knowledge/interventions.csv` (`status = verified` only), and a numeric consistency guard discards any simplified Gemini text whose numbers deviate from the verified source record.
3. **Offline-First Farmer PWA:** Scans taken without connectivity queue inside IndexedDB (`khetraksha-offline`) and automatically sync once connectivity returns. Self-hosted Noto Sans Devanagari and Gujarati fonts avoid tofu rendering on rural Android handsets.
4. **Future Roadmap (Not Yet Implemented):** Automated ingestion of geo-tagged canopy imagery from the team's **GE-Bot-1** field rover can post directly to `POST /api/scan` via a field robot client token.
