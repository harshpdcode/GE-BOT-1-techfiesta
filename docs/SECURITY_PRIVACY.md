# GE-BOT-1 Security & Privacy Notice (India DPDPA 2023 Aligned)

## Authentication & Session Security
- Passwords hashed with **Argon2id** (`argon2-cffi`); minimum 8 characters; no default or shared credentials exist in source control.
- Login accepts 10-digit Indian mobile number or email. Repeated failures trigger temporary account lockout (5 attempts -> 15 min cooldown).
- Access & rotating refresh tokens are stored in **`HttpOnly; SameSite=Lax`** cookies (with `Secure` controlled by `COOKIE_SECURE` in deployment).
- Every state-changing request (`POST`, `PUT`, `PATCH`, `DELETE`) requires matching `X-CSRF-Token` double-submit validation (`gebot_csrf`).
- Device endpoints (`/api/robot/*`) authenticate exclusively with per-robot SHA-256 hashed bearer tokens and reject out-of-geofence telemetry.

## Two-Role RBAC & IDOR Prevention
- Roles are strictly `farmer` and `admin` (plus `is_agronomist` flag on admin accounts for reviewing escalated crop cases).
- All farmer resources (`farms`, `plots`, `scans`, `soil_tests`, `fertilizer_plans`, `crop_suggestions`, `service_requests`) pass through `scoped_query` / `require_owned` filters enforced on `user_id`.
- Admins cannot impersonate farmers, never see plaintext passwords or password hashes, and every admin inspection of farmer records writes an entry to `audit_log`.

## DPDPA 2023 Farmer Consent & Data Minimisation
- Registration captures explicit checkboxes for:
  1. Storing farm boundaries, Soil Health Card inputs, and crop records.
  2. Analysing leaf images for disease warnings & optional agronomy review.
  3. Optional reading of EXIF GPS tags (disabled by default; stripped via Pillow before saving unless consented).
- Outbreak alerts shared across farmers round coordinates to ~1 km and omit farmer names and farm titles.
- Farmers or admins can export a complete user data JSON bundle (`GET /api/admin/users/{id}/export`) or delete/deactivate user data on request.
