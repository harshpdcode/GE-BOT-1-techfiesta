# GE-BOT-1 End-to-End Demo Script (5 Minutes)

1. **Farmer Registration & Onboarding (Gujarati UI — 60s)**
   - Open `/register`, choose **ગુજરાતી (Gujarati)**, review the DPDPA 2023 plain-language notice, and register a farmer account.
   - Step through the 6-step wizard: select LGD location (`Gujarat -> Anand -> Anand -> Karamsad`), enter irrigation & soil basics, optionally enter a Government Soil Health Card, and draw a farm polygon on Esri Satellite imagery.

2. **Farm Boundary, Plot Split & Crop Assignment (60s)**
   - Open `/fields`, draw plots inside the farm boundary or use **Split Into Equal Plots (1x2)**.
   - Assign `Wheat` to Plot A and `Tomato` to Plot B. Show automatic server-side geodesic area conversion (`acres`, `hectares`, `guntha`) and `20m` health grid generation (`grey` initially — "unknown is not green").

3. **GE-BOT-1 Robot Patrol Simulator & Cell Inspection (60s)**
   - Show the farmer dashboard (`/`) with open-meteo wind direction compass arrow, soil snapshot, and empty/grey zone map.
   - Run `python -m scripts.simulate_robot --token <TOKEN> --steps 6` against the public `/api/robot/*` API (same endpoints as real ESP32-S3 + Raspberry Pi hardware), refresh the dashboard, click a Green/Yellow/Red cell to open the inspection side drawer showing exact sensor values (`SIMULATED` badge) + reasons.

4. **Rule-Based Next Crop & Scientific Organic Fertilizer Plan (45s)**
   - Open `/rotation` on the `Wheat` plot: inspect `Pearl Millet (Bajra)` vs `Green Gram (Moong)` legume N-credit comparison with TNAU/ICAR source links.
   - Open `/fertilizer`: pick **Animal Waste Based**, select basal/vegetative stage, inspect whole-bag rounding, INR currency totals (`₹`), nutrient balance table, and agronomic safety warnings.

5. **Admin Control Center & Gujarati Farm PDF Report (45s)**
   - Sign in as `admin` (`/admin`): review platform KPIs, check metrics pulled directly from `ml/reports/metrics.json`, rotate a robot bearer token, verify KB sources, export `.xlsx` workbook, and generate a Gujarati Farm Health PDF report (`/api/admin/reports/farm/{id}?language=gu`).
