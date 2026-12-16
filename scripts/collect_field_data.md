# Field Photo Collection Guide (`own_field` Test Set)

**Purpose:** Collect at least **200 phone photos (target 300+)** from real farms, nurseries, Krishi Vigyan Kendras (KVKs), or local produce markets around **Pune / Maharashtra** and **Gujarat** to serve as a strictly held-out **real-field test set**.

> **CRITICAL RULE:** Photos in `ml/data/own_field/` are **ONLY for evaluation (`ml/eval.py`)** and are **NEVER used for training or hyperparameter tuning**.

---

## 1. Consent and Privacy Protocol
1. Ask the farmer, nursery owner, or KVK officer for verbal/written permission before taking photos.
2. **Do not include faces, people, house numbers, or vehicle plates** in any frame.
3. Strip EXIF GPS coordinates from images before sharing publicly unless explicit field-level geo-tagging consent was given (`scripts/strip_exif.py` or backend upload sanitizer).

## 2. Target Coverage (12 Trained-Tier Crops + Out-of-Scope Negative Samples)
Aim for 15–25 photos per crop across healthy leaves and visible symptomatic leaves, plus ~20–30 `not_a_leaf_or_unclear` negatives (soil, hands, sky, blurry shots, weeds, non-crop objects):
- **Maharashtra priority:** `tomato`, `grape`, `pomegranate`, `soybean`, `cotton`, `sugarcane`, `maize`, `potato`, `chilli`
- **Gujarat priority:** `cotton`, `groundnut`, `potato`, `wheat`, `chilli`, `brinjal`, `tomato`

## 3. Capture Diversity (Avoid Lab Bias)
Capture natural field variability rather than plucking leaves onto white paper:
- **Lighting:** Morning sun, harsh midday glare, overcast shade, and leaf-on-leaf shadows.
- **Backgrounds:** Soil, mulch, drip lines, adjacent green canopy, trellis wires.
- **Angles & Distances:** 15–30 cm close-up filling ~60% of frame + slightly wider 40–50 cm context shots.
- **Devices:** Standard budget Android smartphones (JPEG compression preserved naturally).

## 4. Labelling Workflow
1. Place images in `ml/data/own_field/images/` (e.g., `field_0001.jpg`).
2. Fill in `ml/data/own_field/labels.csv` using `labels_template.csv`:
   - `filename`: exact filename inside `images/`
   - `crop_id`: one of the 12 trained crops or `unknown`
   - `taxonomy_label`: exact `crop__condition` class from `ml/taxonomy.yaml` (or `not_a_leaf_or_unclear`)
   - `severity_bucket`: `none` | `low` (<10%) | `moderate` (10–25%) | `high` (25–50%) | `severe` (>50%)
   - `district`: e.g. `Pune`, `Nashik`, `Anand`
   - `lighting`: `sunlight` | `shade` | `overcast`
   - `label_source`: `kvk_expert` | `agronomist_review` | `field_verified`
   - `consent_confirmed`: `true` | `false`
3. Run `python ml/eval.py` to automatically compute separate held-out metrics on `own_field` alongside the lab-style and external field-style test sets.
