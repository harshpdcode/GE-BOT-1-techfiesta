# Phase 0 Research Log — KhetRaksha

**Date:** 2026-12-16  
**Scope:** Region-to-crop-to-threat matrix, verified IPM/CIB&RC interventions, and weather-risk forecasting rules for Maharashtra (Pune & surroundings) and Gujarat.

---

## 1. Legacy Workspace Audit
- Checked workspace `GE-BOT-1` for `backend/data/organic_remedies.json` and `ml/plant_disease/README.md`. Neither file existed in this fresh repository, so no unverified legacy remedies were carried over. All knowledge rows were researched and verified directly from official sources.

## 2. Region & Agro-Climatic Model
- **Framework:** Planning Commission 15 Agro-Climatic Zones of India (`knowledge/agro_climatic_zones.csv`).
- **Primary Demo Hubs (`knowledge/regions.csv`):**
  - **Maharashtra (`Zone 9: Western Plateau and Hills Region`):** Pune, Nashik, Ahmednagar, Satara, Sangli, Solapur, Kolhapur (plus `Zone 12: West Coast Plains and Ghat Region` Raigad as an extensibility example).
  - **Gujarat (`Zone 13: Gujarat Plains and Hills Region`):** Anand, Banaskantha, Mehsana, Rajkot, Junagadh, Surat, Sabarkantha, Kutch.
- Adding any new Indian state or district requires only inserting rows into `knowledge/regions.csv` and `knowledge/crop_region_season.csv` without code changes.

## 3. Candidate Crop Evaluation (Trained Tier vs Advisory Tier)
All 15 candidate crops from Maharashtra and Gujarat were evaluated against three criteria: (a) regional agronomic/economic importance in Pune/Maharashtra and Gujarat, (b) availability of verified openly-licensed multi-class leaf/fruit image datasets, and (c) quality of citable Indian management advice.

### Trained Tier (12 crops — within target 8–15 crop scope)
1. **`tomato`** — Major peri-urban Kharif/Rabi crop (Pune Narayangaon/Junnar, Nashik, Anand). Datasets: PlantVillage (10 classes) + PlantDoc (9 classes).
2. **`potato`** — Major Gujarat Rabi hub (Banaskantha/Deesa) & Pune/Satara pockets. Datasets: PlantVillage (3 classes) + PlantDoc (3 classes).
3. **`grape`** — Western Maharashtra export cluster (Nashik, Pune, Sangli, Solapur). Datasets: PlantVillage (4 classes) + PlantDoc + Mendeley CC BY 4.0 Grape Leaf (`10.17632/378c69nwk5.1`) & Niphad Grape Leaf (`10.17632/94j4ws2325.1`).
4. **`maize`** — Kharif/Rabi cereal in Pune, Nashik, Panchmahal/Dahod. Datasets: PlantVillage (4 classes) + PlantDoc (3 classes).
5. **`chilli`** — Major spice/vegetable crop across Gujarat & Maharashtra. Datasets: Mendeley Multi-Crop Disease Dataset (`10.17632/6243z8r6t6.1`, CC BY 4.0) + PlantVillage Pepper.
6. **`groundnut`** — Saurashtra (Rajkot/Junagadh) flagship Kharif/Zaid oilseed. Datasets: Mendeley Multi-Crop Disease Dataset (`10.17632/6243z8r6t6.1`, CC BY 4.0, real-field Tamil Nadu images).
7. **`cotton`** — Major cash crop across Gujarat (Saurashtra/Surat) and Maharashtra. Datasets: Mendeley CC BY 4.0 Cotton Leaf (`10.17632/t9hgvk2h9p.1`) & CoSEV (`10.17632/y7544ghy3y.1`).
8. **`brinjal`** — Peri-urban Maharashtra & Gujarat vegetable crop. Datasets: SLIF-Brinjal (`10.17632/6yg6vktrc2.1`, 8,987 in-field images) + Mendeley Eggplant (`10.17632/ss63ftnjnh.1`, CC BY 4.0).
9. **`wheat`** — Irrigated Rabi staple in Gujarat & Maharashtra. Datasets: Mendeley Wheat Disease (`10.17632/5gc7hwydwg.1`, CC BY 4.0) & Wheat Leaf (`10.17632/wgd66f8n6h.1`).
10. **`pomegranate`** — Solapur/Pune (Baramati/Indapur)/Nashik orchard crop. Datasets: Mendeley Real-Farm Pomegranate (`10.17632/p2b5w6v7xt.1`, CC BY 4.0) & Pomegranate Fruit (`10.17632/b6s2rkpmvh.1`, CC BY 4.0).
11. **`soybean`** — Major Kharif crop in Western Maharashtra & Marathwada. Datasets: Mendeley Multi-Class Soybean Leaf (`10.17632/6fhphxg297.2`, CC BY 4.0) + PlantVillage healthy.
12. **`sugarcane`** — Major perennial/Adsali/Suru crop in Pune/Satara/Sangli/Kolhapur. Datasets: Mendeley Sugarcane Leaf (`10.17632/9424skmnrk.1`, CC BY 4.0) & Sugarcane Disease (`10.17632/7fbnxcbnhp.2`, CC BY 4.0).

### Advisory Tier (3 crops — important regionally, kept out of trained classifier tier)
13. **`onion`** — Crucial Pune (Junnar/Ambegaon), Nashik, and Saurashtra crop, but lacks a large standardized multi-class open leaf-disease benchmark comparable to the 12 trained crops. Served via symptom questions + weather rules + optional AI second opinion + expert escalation.
14. **`castor`** — Major North Gujarat/Kutch Kharif oilseed; lacks large standardized multi-class open leaf-disease dataset. Served via Advisory Tier.
15. **`cumin`** — Premier North Gujarat (Unjha/Mehsana/Banaskantha) Rabi spice; delicate finely divided foliage lacks open multi-class leaf-image benchmarks. Served via Advisory Tier.

*(Dataset licences and class-level splits will be audited in detail during Phase 1 before downloading/training.)*

## 4. Sources Consulted & Excluded
- **PPQ&S / CIB&RC Official Regulatory PDFs (updated 30.09.2026 & 31.03.2024):**
  - Fungicides MUP (`https://ppqs.gov.in/sites/default/files/Fungicide%20MUP%20%20as%20on%2030.09.2026.pdf`)
  - Insecticides MUP (`https://ppqs.gov.in/sites/default/files/MUP%20%28insecticide%29%20%2030.09.2026.pdf`)
  - Bio-Fungicides MUP (`https://ppqs.gov.in/sites/default/files/3.%20bio%20fungicides%20MUP%20as%20on%2030.09.2026.pdf`)
  - Bio-Insecticides MUP (`https://ppqs.gov.in/sites/default/files/MUP%20%28bio%20insecticide%29%2030.09.2026.pdf`)
  - Banned/Refused/Restricted Pesticides (`https://ppqs.gov.in/sites/default/files/list_of_pesticides_which_are_banned_refused_registration_and_restricted_in_use_0.pdf`)
- **Excluded Banned / Crop-Restricted Chemicals Found in Older University Pages:**
  - *Dinocap* (banned 03.10.2023), *Tridemorph* (banned 08.08.2018), *Carbaryl* (banned 08.08.2018), *Benomyl* (banned 08.08.2018), *Dimethoate* (banned on raw-consumed fruits/vegetables 03.10.2023), *Malathion* (banned on tomato, brinjal, grape, soybean, castor 03.10.2023), *Monocrotophos* (banned on vegetables & 36% SL cancelled). None of these appear in `knowledge/interventions.csv`.
- **TNAU Agritech Portal (`agritech.tnau.ac.in`):** Verified static HTML disease and pest pages for cultural, biological, and symptom descriptions. Note: TNAU's `groundnut_d1.html` and `groundnut_d2.html` returned HTTP 404, so Groundnut Tikka Leaf Spot relies on the live CIB&RC Fungicide and Bio-Fungicide MUP PDFs; TNAU's `tomato_diseases_9.html` menu link actually hosts bacterial stem/fruit canker while `tomato_diseases_6.html` hosts Tomato Leaf Curl Virus and `tomato_diseases_11.html` hosts Tomato Bacterial Leaf Spot (corrected in our table).
- **Vikaspedia (`en.vikaspedia.in/viewcontent/...`):** Returned HTTP 200 Angular SPA shell without server-rendered disease text, so excluded as a primary `verify_knowledge.py` `source_url` in favour of static TNAU HTML and official PPQS PDFs.
- **Quarantine / Regulated Check:** Potato Brown Rot / Bacterial Wilt (*Ralstonia solanacearum*) is flagged `is_quarantine_or_notifiable=true` per India's Destructive Insects and Pests Act / PQ Order 2003 and always triggers expert/officer escalation.
- **Kisan Call Centre (`knowledge/helplines.json`):** Verified toll-free `1800-180-1551` (short code `1551`, 6:00 AM–10:00 PM, 22 local languages) via official `https://dackkms.gov.in/docs/Inputs_of_schemes.pdf`.

## 5. Weather-Risk Rules (`knowledge/weather_rules.json`)
- **INDO-BLIGHTCAST (`potato_late_blight`):** Implemented from Singh et al. (2016), *International Journal of Pest Management* 62(4):360–367 (DOI `10.1080/09670874.2016.1210839`, verified via CrossRef API). Uses 7-day moving sums of Physiological Days (P-days > 52.5) and mean night-time RH (> 525), predicting late blight within 15 days with 73.6% published accuracy (AUC 0.725). Marked *"indicative outside the validated region"*.
- **Published Epidemiological Criteria (Indicative):** Grape downy mildew (20–22 °C, RH 80–100%), tomato early blight (24–29 °C, humid/wet), tomato late blight (18–22 °C, RH >= 90%), cotton Alternaria (25–28 °C, RH >= 80%), cotton bacterial blight (30–40 °C, RH >= 85%), maize common rust (15–25 °C, RH >= 80%) from TNAU Agritech Portal.
- **Generic Fallback (`generic_foliar_disease_favourable`):** Leaf-wetness proxy (RH >= 90% or T - Td <= 2 °C or rain > 0.1 mm in 15–32 °C), explicitly labelled `"generic, not validated"`.

## 6. UNVERIFIED Entries
Three traditional Tier C farmer practices (fermented buttermilk spray on chilli, dashparni decoction on tomato, jeevamrut drench on cotton) were recorded with `status=UNVERIFIED` because no official quantitative ICAR/CIB&RC trial URL was verified in Phase 0. They are excluded from farmer-facing recommendations.
