# GE-BOT-1 Technical Judge Q&A

1. **Why `mobilenetv3_large_100` quantized ONNX instead of a heavy ViT or cloud-only Vision LLM?**
   - Smallholder phones and Raspberry Pi supervision nodes need fast deterministic CPU inference offline. ONNX Runtime CPU executes `mobilenetv3_large_100` in tens of milliseconds without cloud GPU dependency, while Gemini acts only as a strict JSON-schema second opinion on uncertain scans with mandatory numeric guardrails.

2. **How do you prevent fake or uncalibrated data from misleading farmers?**
   - Every metric card and cell carries a `source` provenance badge (`measured_by_robot`, `entered_by_user`, `computed`, `external_api`, `knowledge_base`, or `simulator`). Map cells without observations in the freshness window remain **grey** ("No data yet"), never green. Unverified products carry `team_provided_unverified`, and KB rows without passing `verify_knowledge.py` are filtered out of farmer UI responses.

3. **Can the robot measure soil NPK or pH directly?**
   - No — per our hardware spec, the ESP32-S3 measures capacitive soil moisture, DHT11 air temperature/humidity, and battery voltage. NPK, pH, EC, and organic carbon come exclusively from a farmer-entered Government Soil Health Card or lab test.

4. **How is multi-user farmer privacy protected?**
   - Argon2id password hashes, `HttpOnly; SameSite=Lax` JWT cookies, double-submit CSRF tokens, `scoped_query` / `require_owned` ownership checks on every query (verified by IDOR pytests), coordinate rounding on community outbreak signals, EXIF location stripping by default, and audited admin access.
