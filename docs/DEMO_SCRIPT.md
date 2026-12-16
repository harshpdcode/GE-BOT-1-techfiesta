# KhetRaksha 5-Minute Live Demo Script

**Pre-demo Setup:** Ensure `python scripts/seed_demo.py` has been run so 40 simulated Maharashtra/Gujarat demo fields, alerts, and 4 sample escalations are present (clearly tagged **SIMULATED DEMO DATA**). Start the FastAPI server (`uvicorn apps.api.main:app --port 8000`).

---

## Scene 1 (0:00–1:00): Farmer Leaf Scan in Gujarati + Voice Output
1. Open KhetRaksha (`http://127.0.0.1:8000`) and select **ગુજરાતી (Gujarati)** on the first screen.
2. Tap **પાંદડાનો ફોટો લો (Take Leaf Photo)** -> select **Tomato** (`ટામેટાં`) -> stage **Flowering** -> upload a leaf showing concentric brown lesions.
3. Point out the scan animation, **Severity Gauge** (`estimate from this photo`), **"સાંભળો (Listen)"** voice readout button, and **3 numbered IPM action cards** (cultural -> biological -> CIB&RC Tier A chemical with exact `dose`, `waiting_period_days`, PPE safety, and clickable `Open Source` URL).
4. Toggle **Very Simple View** to show the ultra-low-literacy single-action screen.

## Scene 2 (1:00–2:00): Blurry / Uncertain Photo -> Automatic Expert Escalation
1. Go back to **Scan Leaf**, upload a blurry/dark frame -> show the **Quality Gate** rejecting the blurred photo with a specific tip.
2. Upload an ambiguous leaf -> classifier calibrated confidence/margin falls below `thresholds.json` (`likely_conf=0.80`) -> verdict displays **"We are not sure — sent to an expert"** without inventing any chemical spray dose.

## Scene 3 (2:00–2:45): KVK Expert Review & Farmer Voice Notification
1. Switch to **Expert (`/expert`)**, choose `Demo KVK Agronomist (Pune)`, open the pending escalation, inspect top-3 probabilities + weather context, confirm diagnosis (`tomato_early_blight`), type Marathi/English advice, and click **Confirm Diagnosis & Mark Resolved**.
2. Return to **Home (`/`)** -> show the **Expert Replies** card and tap **Listen** to play the expert's response.

## Scene 4 (2:45–3:30): Healthy Leaf + Humid Weather -> Early Warning
1. Scan a healthy **Potato** leaf linked to a **Banaskantha (Deesa)** plot during cool humid conditions (`7-day P-days > 52.5` & `night RH sum > 525`).
2. Highlight verdict: **"Healthy leaf now, high weather risk ahead"** (`healthy_at_risk`), expand **"How we decided"**, and point out the **INDO-BLIGHTCAST** rule note (`Indicative outside the Indo-Gangetic plains`) plus `"Weather data by Open-Meteo.com"`.

## Scene 5 (3:30–4:15): Officer / FPO Risk Map & Community Outbreak Alert
1. Open **Officer (`/dashboard`)**.
2. Point out the persistent amber **"SIMULATED DEMO DATA"** ribbon and toggle switch, the 4-metric KPI strip, filters (`crop`, `village_or_block`, `severity`), pulsing markers around **Narayangaon (Pune)** (`4 nearby tomato cases within 10 km -> Nearby Outbreak Alert`), and click **Export CSV** / **Print 1-Page PDF**.

## Scene 6 (4:15–5:00): Honest Evidence & Limits (`/evidence`)
1. Open **Evidence (`/evidence`)** — show the live Recharts bar chart comparing **Lab vs External Field** accuracy read dynamically from `ml/reports/metrics.json`, calibrated abstain rate bringing field accepted accuracy up to **94.7%**, dataset licences (`CC0` / `CC BY 4.0`, with IP102 & small pomegranate sets honestly excluded), `116 verified / 3 blocked UNVERIFIED` KB rows, assumptions, and limitations.

---

## Fallback Plan During Live Demo
- **No Internet / Weak Hotspot:** Switch browser DevTools to Offline -> submit a scan -> show IndexedDB offline queue banner (`scans saved offline — ready to sync`), plus previously cached knowledge lookups working seamlessly.
- **Open-Meteo Unreachable:** `weather_service.py` uses the 1-hour SQLite `weather_cache` or falls back to a cautious `weather_unavailable` indicator without crashing.
- **Gemini Key Missing / Rate-Limited:** `gemini_service.py` logs cleanly at boot and uses deterministic pre-translated templates (`en/hi/mr/gu`) and local KB retrieval in Ask Khet-Mitra without interrupting any scan flow.
