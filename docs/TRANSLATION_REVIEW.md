# KhetRaksha Translation & Local Terminology Review Log

All static UI strings in `apps/web/src/locales/{en,hi,mr,gu}.json` and crop/disease local names in `knowledge/crops.csv` and `knowledge/threats.csv` were drafted in farmer-friendly vocabulary. Before wide district deployment, native KVK agronomists in Pune (Marathi), Anand/Rajkot (Gujarati), and Hindi belts should sign off on the items flagged below.

| Key / Scope | Language | Current String | Review Status | Notes |
| --- | --- | --- | --- | --- |
| `result.states.healthy_at_risk` | `gu`, `mr`, `hi` | Preventive warning wording ("पत्ती अभी स्वस्थ है...") | **Flagged for KVK review** | Confirm farmers clearly distinguish preventive weather risk from active infection. |
| `result.read_label` | `gu`, `mr`, `hi` | Standard PPE & wind spray warning | **Flagged for KVK review** | Verify local colloquial terms for protective gloves/mask in Saurashtra & Vidarbha dialects. |
| `knowledge/threats.csv` (`local_name_*`) | `gu`, `mr`, `hi` | Regional disease names (e.g. `બંગડી રોગ`, `करपा`, `झुलसा`) | **Flagged for SAU review** | Verify district dialect synonyms alongside standard university names. |
| `crops.csv` (`local_name_*`) | `gu`, `mr`, `hi` | Verified everyday crop names (`ટામેટાં`, `बटाटा`, `મગફળી`, etc.) | Approved in prototype | Standard regional names; expand for Punjabi, Tamil, Telugu, Bengali, Kannada in future release. |
