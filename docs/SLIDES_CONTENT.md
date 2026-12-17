# GE-BOT-1 Slide Deck Alignment Notes (`mobilenetv3_large_100`)

Use these exact verified facts across TechFiesta slides — never state unverified percentages or wrong model backbones:

1. **ML Vision Model (Verified in `ml/reports/metrics.json`):**
   - Backbone: **`mobilenetv3_large_100`** (`timm`, ImageNet pretrained, exported to CPU ONNX & uint8 quantized ONNX).
   - Taxonomy: **30 classes** (`crop__condition` + `not_a_leaf_or_unclear`).
   - Calibration: Temperature-scaled probabilities (`ECE` before/after reported in `ml/reports/metrics.json`) + selective prediction abstention thresholding.
   - Field vs Lab Honesty: Report lab-held-out accuracy and external real-field accuracy side-by-side directly from `ml/reports/metrics.json`. Do not claim field accuracy equals lab accuracy. Own team phone collection set (`scripts/collect_field_data.md`) remains labeled `pending_team_collection` until captured and re-evaluated with `ml/eval.py`.

2. **Hardware & Telemetry Boundaries (Rule A9):**
   - **Robot (`GE-BOT-1`, APM 2.8 + ESP32-S3 + Raspberry Pi):** measures **soil moisture**, **air temperature**, **relative humidity**, **GPS position**, and **battery voltage** (`measured_by_robot`). Captures sharpest of 5 leaf camera frames at 3 m-inset inspection points.
   - **Government Soil Health Card / Lab Input:** supplies **N, P, K, pH, EC, organic carbon, and micronutrients** (`entered_by_user`), rated via ICAR-IISS & TNAU critical limits.

3. **Two-Tier Agronomy & Explainable Calculators:**
   - Disease/pest interventions: **116 verified CIB&RC / ICAR / SAUs / TNAU / PlantwisePlus rows**; chemicals shown only for Tier A confirmed threats.
   - Next-Crop Rotation & Organic Fertilizer Engines: deterministic rule-based + bounded linear optimizer (`scipy.optimize.linprog`), whole-bag rounding, Indian currency formatting, and explicit `ASSUMPTION` labels where first-season mineralization constants are modeled.
