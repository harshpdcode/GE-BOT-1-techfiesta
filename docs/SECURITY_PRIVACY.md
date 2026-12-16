# KhetRaksha Security & Privacy Practices

1. **Server-Side Secrets Only:**
   - `GEMINI_API_KEY` is read strictly server-side from `.env` (`.env` is `.gitignore`d; only `.env.example` is committed). No API credentials are ever bundled into `apps/web/`.
2. **EXIF GPS Privacy Stripping by Default:**
   - Every uploaded crop photo is decoded and re-encoded via Pillow (`apps/api/utils/image_utils.py`), stripping EXIF GPS coordinates and camera device identifiers unless `exif_consent=true` is explicitly checked by the farmer.
3. **Minimal Personal Data:**
   - Demo smallholder accounts (`farmer_demo`) operate without collecting Aadhaar, phone numbers, bank details, or unnecessary personal identifiers.
4. **Active Retraining Consent:**
   - Confirmed scan images from experts are appended to `ml/feedback/confirmed_labels.csv` **only** when `farmer_consent_retrain=true` and `simulated=false`.
5. **Upload Validation & Abuse Protection:**
   - Uploads restrict allowed image formats (`.jpg`, `.jpeg`, `.png`, `.webp`) and enforce an 8 MB ceiling. `/api/scan` and `/api/chat` apply sliding-window rate limits.
6. **Role-Based Access Control (RBAC) & Audit Trail:**
   - `PATCH /api/escalations/{id}` rejects `farmer` tokens with HTTP `403`, allowing only `expert` and `admin` roles, and logs mutations in `audit_log`.
7. **Data Deletion:**
   - Because all local state is stored in `khetraksha.db` and `apps/api/uploads/`, deleting a scan record and its associated file removes user imagery cleanly.
