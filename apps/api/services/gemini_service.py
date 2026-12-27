"""Server-side Google Gemini integration with boot check, schema check, numeric guard, and offline fallbacks."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any

from apps.api.config import get_settings
from apps.api.services.knowledge_service import get_knowledge_store

logger = logging.getLogger("ge_bot_1.gemini")

_DEVA_TRANS = str.maketrans("०१२३४५६७८९", "0123456789")
_GUJ_TRANS = str.maketrans("૦૧૨૩૪૫૬૭૮૯", "0123456789")
LANGUAGE_NAMES = {
    "en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati",
    "pa": "Punjabi", "bn": "Bengali", "ta": "Tamil", "te": "Telugu",
    "kn": "Kannada", "ml": "Malayalam", "or": "Odia",
}


def extract_numbers(text: str) -> set[float]:
    """Extract normalized float numbers from text (including Devanagari/Gujarati numerals)."""
    if not text:
        return set()
    norm = text.translate(_DEVA_TRANS).translate(_GUJ_TRANS)
    nums: set[float] = set()
    for m in re.findall(r"\d+(?:\.\d+)?", norm):
        try:
            nums.add(float(m))
        except ValueError:
            pass
    return nums


def check_numeric_consistency(generated_text: str, source_record: dict[str, Any]) -> tuple[bool, str]:
    """Mandatory numeric guard comparing generated numbers against verified KB record.

    Returns (ok, reason). If any number in generated_text is absent from the verified
    source_record, OR if a positive waiting_period_days number is dropped/altered, reject.
    """
    source_fields = [
        str(source_record.get("formulation", "")),
        str(source_record.get("dose", "")),
        str(source_record.get("water_volume", "")),
        str(source_record.get("waiting_period_days", "")),
        str(source_record.get("application_notes", "")),
    ]
    allowed_nums = extract_numbers(" ".join(source_fields))
    gen_nums = extract_numbers(generated_text)

    extra = gen_nums - allowed_nums
    if extra:
        return False, f"unexpected_numbers:{sorted(extra)}"

    wait_nums = extract_numbers(str(source_record.get("waiting_period_days", "")))
    if wait_nums and not wait_nums.issubset(gen_nums) and any(n > 0 for n in wait_nums):
        return False, f"missing_waiting_period:{sorted(wait_nums)}"

    dose_nums = extract_numbers(str(source_record.get("dose", "")))
    if dose_nums and not (dose_nums & gen_nums):
        return False, f"missing_dose_numbers:{sorted(dose_nums)}"

    return True, "ok"


def build_template_summary(source_record: dict[str, Any], language: str = "en") -> str:
    """Deterministic pre-written plain-language template using exact verified KB numbers."""
    practice = source_record.get("active_ingredient_or_practice", "")
    form = source_record.get("formulation", "")
    dose = source_record.get("dose", "N/A")
    water = source_record.get("water_volume", "N/A")
    wait = source_record.get("waiting_period_days", "0")
    safety = source_record.get("safety_notes", "")
    notes = source_record.get("application_notes", "")

    if language == "hi":
        return (
            f"सलाह: {practice} ({form}) का उपयोग करें। मात्रा: {dose}; पानी: {water}। "
            f"फसल कटाई से पहले {wait} दिन रुकें। {notes} सुरक्षा: {safety}"
        )
    if language == "mr":
        return (
            f"उपाय: {practice} ({form}) वापरा. प्रमाण: {dose}; पाणी: {water}. "
            f"कापणीपूर्वी {wait} दिवस थांबा. {notes} सुरक्षा: {safety}"
        )
    if language == "gu":
        return (
            f"ઉપાય: {practice} ({form}) વાપરો. પ્રમાણ: {dose}; પાણી: {water}. "
            f"લણણી પહેલાં {wait} દિવસ રાહ જુઓ. {notes} સુરક્ષા: {safety}"
        )
    return (
        f"Action: Use {practice} ({form}). Dose: {dose}; water: {water}. "
        f"Wait {wait} days before harvest. {notes} Safety: {safety}"
    )


class GeminiService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.available = False
        self.active_model: str | None = None
        self.tts_model: str | None = self.settings.gemini_tts_model or None
        self.available_models: list[str] = []
        self.boot_status = "not_checked"
        self._client = None
        self._cache: dict[str, Any] = {}

    def verify_models_at_boot(self) -> dict[str, Any]:
        """Call Gemini models.list at boot cleanly; fall back automatically if unconfigured/unreachable."""
        api_key = (self.settings.gemini_api_key or "").strip()
        if not api_key or api_key == "your_gemini_api_key_here":
            self.available = False
            self.boot_status = "disabled_no_api_key"
            logger.info("Gemini disabled at boot (no API key configured); template & offline fallbacks active.")
            return {"available": False, "status": self.boot_status, "active_model": None}

        try:
            from google import genai  # official google-genai SDK

            self._client = genai.Client(api_key=api_key, http_options={"timeout": 15000})
            names: list[str] = []
            for m in self._client.models.list():
                raw_name = getattr(m, "name", "") or ""
                short = raw_name.replace("models/", "")
                if short:
                    names.append(short)
            self.available_models = names

            cfg_primary = self.settings.gemini_model
            cfg_fallback = self.settings.gemini_fallback_model
            if cfg_primary in names:
                self.active_model = cfg_primary
            elif cfg_fallback in names:
                self.active_model = cfg_fallback
            else:
                # Prefer the newest numbered Flash model returned by the live API.
                flash_candidates = [n for n in names if "gemini" in n.lower() and "flash" in n.lower()]
                def flash_rank(name: str) -> tuple[int, int, str]:
                    nums = [int(v) for v in re.findall(r"\d+", name)]
                    return (nums[0] if nums else 0, nums[1] if len(nums) > 1 else 0, name)
                self.active_model = max(flash_candidates, key=flash_rank) if flash_candidates else (names[0] if names else cfg_fallback)

            if not self.tts_model:
                tts_candidates = [n for n in names if "tts" in n.lower()]
                if tts_candidates:
                    self.tts_model = tts_candidates[0]

            self.available = True
            self.boot_status = f"ready:{self.active_model}"
            logger.info(
                "Gemini boot check ok: primary=%s configured=%s active=%s total_models=%d",
                cfg_primary,
                cfg_primary in names,
                self.active_model,
                len(names),
            )
            return {
                "available": True,
                "status": self.boot_status,
                "configured_exists": cfg_primary in names,
                "fallback_exists": cfg_fallback in names,
                "active_model": self.active_model,
                "tts_model": self.tts_model,
            }
        except Exception as exc:
            self.available = False
            self.boot_status = f"fallback_offline:{type(exc).__name__}"
            logger.warning("Gemini boot check failed cleanly (%s); offline fallback enabled.", exc)
            return {"available": False, "status": self.boot_status, "active_model": None}

    def _candidate_models(self) -> list[str]:
        raw = [
            self.active_model,
            self.settings.gemini_fallback_model,
            "gemini-2.5-flash",
        ]
        out: list[str] = []
        for m in raw:
            if m and m not in out and (not self.available_models or m in self.available_models):
                out.append(m)
        return out

    def _generate_with_fallback(self, contents: Any, config: dict[str, Any] | None = None) -> tuple[Any, str]:
        if self.boot_status == "not_checked":
            self.verify_models_at_boot()
        if not self.available or self._client is None:
            raise RuntimeError("Gemini client unavailable")
        last_exc: Exception | None = None
        for model_name in self._candidate_models():
            try:
                resp = self._client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                return resp, model_name
            except Exception as exc:
                last_exc = exc
                logger.warning("Gemini model %s failed (%s); trying next fallback.", model_name, exc)
        raise last_exc or RuntimeError("All Gemini models failed")

    def second_opinion_on_image(
        self,
        image_path: Path,
        crop_id: str | None,
        stage: str,
        symptoms_hint: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Structured JSON second opinion on uncertain/advisory images. Never invents doses."""
        cache_key = f"2op:{image_path.name}:{crop_id}:{stage}:{json.dumps(symptoms_hint or {}, sort_keys=True)}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        fallback = {
            "used_ai": False,
            "label": "AI second opinion, not verified",
            "crop_guess": crop_id or "unknown",
            "candidate_threats": [],
            "visible_symptoms": "Gemini AI unavailable offline; escalate clear photos to a local KVK expert.",
            "confidence_words": "unavailable",
        }
        if self.boot_status == "not_checked":
            self.verify_models_at_boot()
        if not self.available or self._client is None or not self.active_model:
            return fallback

        try:
            from PIL import Image

            prompt = (
                "You are assisting an Indian agricultural expert. Inspect this crop photo and return ONLY valid JSON "
                "with keys: crop_guess (string), candidate_threats (list of 1-3 short disease/pest names), "
                "visible_symptoms (one plain sentence), confidence_words ('low', 'medium', or 'uncertain'). "
                f"Context: farmer_crop={crop_id or 'unknown'}, growth_stage={stage}, notes={symptoms_hint or {}}. "
                "Infer crop_guess from the visible plant independently. farmer_crop is unverified user metadata, "
                "not ground truth; if the photo does not clearly show the crop, use 'unknown'. "
                "If the visible crop conflicts with farmer_crop, report the visible crop in crop_guess. "
                "Do NOT recommend any pesticide, chemical, or dose."
            )
            with Image.open(image_path) as im:
                resp, used_model = self._generate_with_fallback(
                    contents=[prompt, im.convert("RGB")],
                    config={"response_mime_type": "application/json", "temperature": 0.2},
                )
            parsed = json.loads(resp.text or "{}")
            out = {
                "used_ai": True,
                "model": used_model,
                "label": "AI second opinion, not verified",
                "crop_guess": str(parsed.get("crop_guess", crop_id or "unknown")),
                "candidate_threats": list(parsed.get("candidate_threats", []))[:3],
                "visible_symptoms": str(parsed.get("visible_symptoms", ""))[:300],
                "confidence_words": str(parsed.get("confidence_words", "uncertain")),
            }
            self._cache[cache_key] = out
            return out
        except Exception as exc:
            logger.warning("Gemini second opinion error (%s); returning fallback.", exc)
            return fallback

    def inspect_crop_scope(
        self,
        image_path: Path,
        supported_crops: list[dict[str, str]],
        language: str = "en",
    ) -> dict[str, Any]:
        """Independently check whether an image is one close leaf of a supported crop.

        This is a fail-closed scope gate, not a disease diagnosis or a verified
        botanical identification. If the vision service is unavailable or unsure,
        callers must withhold crop/disease labels instead of trusting the nearest
        disease-model class.
        """
        crop_ids = {str(c.get("crop_id", "")).strip() for c in supported_crops}
        crop_ids.discard("")
        fallback: dict[str, Any] = {
            "verified_supported_crop": False,
            "status": "unverified",
            "crop_id": None,
            "plant_name": None,
            "confidence": "low",
        }
        if not crop_ids:
            return fallback
        if self.boot_status == "not_checked":
            self.verify_models_at_boot()
        if not self.available or self._client is None or not self.active_model:
            return fallback

        crop_catalog = [{"crop_id": c["crop_id"], "name": c.get("name", c["crop_id"])} for c in supported_crops]
        lang_name = LANGUAGE_NAMES.get(language, "English")
        prompt = (
            "Perform a conservative crop-scope check only. Do NOT diagnose disease or describe treatment. "
            "Inspect the image itself; ignore the farmer's selected crop and do not guess from surrounding context. "
            "Decide whether the image clearly contains ONE close, individual leaf from exactly one crop in this supported list: "
            f"{json.dumps(crop_catalog, ensure_ascii=False)}. "
            "Return ONLY JSON with keys subject_type, crop_id, plant_name, confidence. "
            "subject_type must be supported_crop_leaf, unsupported_plant_leaf, whole_plant_or_many_leaves, non_plant, or unclear. "
            "crop_id must exactly match one listed id only for a clearly recognized supported crop; otherwise null. "
            f"plant_name should be a short common plant name, or unknown, written in {lang_name}. "
            "confidence must be high, medium, or low. Use low/unclear rather than guessing if the plant species is not clear."
        )
        try:
            from PIL import Image

            with Image.open(image_path) as im:
                resp, used_model = self._generate_with_fallback(
                    contents=[prompt, im.convert("RGB")],
                    config={"response_mime_type": "application/json", "temperature": 0.0},
                )
            parsed = json.loads(resp.text or "{}")
            subject = str(parsed.get("subject_type", "unclear")).strip().lower()
            confidence = str(parsed.get("confidence", "low")).strip().lower()
            raw_crop_id = parsed.get("crop_id")
            detected_crop = str(raw_crop_id).strip() if raw_crop_id else None
            if detected_crop not in crop_ids:
                detected_crop = None
            plant_name = str(parsed.get("plant_name") or "").strip()[:80]
            if plant_name.lower() in {"", "unknown", "unclear", "not sure", "none"}:
                plant_name = None
            verified = subject == "supported_crop_leaf" and detected_crop is not None and confidence in {"high", "medium"}
            is_explicit_unsupported = subject in {"unsupported_plant_leaf", "whole_plant_or_many_leaves", "non_plant"} and confidence in {"high", "medium"}
            return {
                "verified_supported_crop": verified,
                "status": "supported" if verified else ("unsupported" if is_explicit_unsupported else "unverified"),
                "crop_id": detected_crop,
                "plant_name": plant_name,
                "confidence": confidence if confidence in {"high", "medium", "low"} else "low",
                "model": used_model,
            }
        except Exception as exc:
            logger.warning("Crop scope inspection failed (%s); withholding crop diagnosis.", exc)
            return fallback

    def simplify_recommendation(
        self,
        source_record: dict[str, Any],
        language: str = "en",
        custom_generator=None,
    ) -> dict[str, Any]:
        """Simplify a verified KB intervention record to grade-5 local language with strict numeric guard."""
        template_text = build_template_summary(source_record, language)
        cache_key = f"simp:{source_record.get('threat_id')}:{source_record.get('active_ingredient_or_practice')}:{language}"
        if custom_generator is None and cache_key in self._cache:
            return self._cache[cache_key]

        candidate_text: str | None = None
        used_ai = False
        if custom_generator is not None:
            candidate_text = custom_generator(source_record, language)
            used_ai = True
        elif self.available and self._client is not None and self.active_model:
            try:
                lang_name = LANGUAGE_NAMES.get(language, "English")
                prompt = (
                    f"Translate and simplify this verified farm advisory into simple {lang_name} at a grade-5 reading level. "
                    "Keep it under 3 short sentences. Copy EVERY number (dose, water volume, waiting period days) EXACTLY; "
                    "do NOT add, round, convert, or omit any number.\n"
                    f"Verified record JSON: {json.dumps(source_record, ensure_ascii=False)}"
                )
                resp, _ = self._generate_with_fallback(
                    contents=prompt,
                    config={"temperature": 0.1},
                )
                candidate_text = (resp.text or "").strip()
                used_ai = bool(candidate_text)
            except Exception as exc:
                logger.warning("Gemini simplify failed (%s); falling back to template.", exc)
                candidate_text = None

        if candidate_text:
            ok, guard_reason = check_numeric_consistency(candidate_text, source_record)
            if ok:
                res = {"text": candidate_text, "used_ai": used_ai, "numeric_guard": "passed", "fallback_used": False}
                if custom_generator is None:
                    self._cache[cache_key] = res
                return res
            logger.warning("Numeric guard rejected Gemini output (%s); using safe template.", guard_reason)
            return {"text": template_text, "used_ai": False, "numeric_guard": f"rejected:{guard_reason}", "fallback_used": True}

        return {"text": template_text, "used_ai": False, "numeric_guard": "template_fallback", "fallback_used": True}

    def grounded_chat(
        self,
        question: str,
        crop_id: str | None = None,
        language: str = "en",
    ) -> dict[str, Any]:
        """Ask Khet-Mitra grounded retrieval over verified KB only; never invents pesticide doses."""
        kb = get_knowledge_store()
        hits = kb.search_knowledge(question, crop_id=crop_id, limit=3)
        kcc = kb.helplines.get("kisan_call_centre", {})

        if not hits:
            no_data = {
                "en": "I do not have verified information in GE-BOT-1's knowledge base for this question. Please escalate a photo to an expert or call the Kisan Call Centre at 1800-180-1551.",
                "hi": "GE-BOT-1 ज्ञान आधार में इस प्रश्न की सत्यापित जानकारी उपलब्ध नहीं है। कृपया विशेषज्ञ से पूछें या किसान कॉल सेंटर 1800-180-1551 पर कॉल करें।",
                "mr": "GE-BOT-1 माहितीकोशात या प्रश्नाची प्रमाणित माहिती उपलब्ध नाही. कृपया तज्ज्ञांचा सल्ला घ्या किंवा किसान कॉल सेंटर 1800-180-1551 वर संपर्क साधा.",
                "gu": "GE-BOT-1 જ્ઞાનકોશમાં આ પ્રશ્નની ચકાસાયેલ માહિતી ઉપલબ્ધ નથી. કૃપા કરીને નિષ્ણાતની સલાહ લો અથવા કિસાન કોલ સેન્ટર 1800-180-1551 પર કૉલ કરો.",
            }.get(language, "No verified knowledge base entry found; please escalate to a KVK expert.")
            answer = no_data
            if self.available and self._client is not None and self.active_model:
                try:
                    lang_name = LANGUAGE_NAMES.get(language, "English")
                    prompt = ("You are Khet-Mitra, a farming assistant for Indian farmers. Reply in short, simple "
                              f"{lang_name} sentences. Answer general farming questions, but do not give chemical names or doses "
                              "unless they appear in verified reference records. If asked about chemicals or doses without a reference, "
                              "direct the farmer to the product label or KVK / Kisan Call Centre 1800-180-1551. Politely decline non-farming topics.\n"
                              f"Question: {question}\nVerified reference records: none")
                    response, _ = self._generate_with_fallback(prompt, config={"temperature": 0.2})
                    if response.text:
                        answer = response.text.strip()
                except Exception as exc:
                    logger.warning("Gemini no-match chat fallback (%s).", exc)
            return {
                "answer": answer,
                "sources": [],
                "offer_escalation": True,
                "used_ai": answer != no_data,
                "source_status": "AI answer, confirm with a local expert" if answer != no_data else "offline notice",
                "kcc_helpline": kcc.get("toll_free_number", "1800-180-1551"),
            }

        sources: list[dict[str, str]] = []
        context_blocks: list[dict[str, Any]] = []
        for h in hits:
            t = h["threat"]
            sources.append({"title": t["name_en"], "source_name": t["source_name"], "url": t["source_url"]})
            verified_steps = h["interventions"][:4]
            for iv in verified_steps:
                sources.append({
                    "title": f"{iv['active_ingredient_or_practice']} ({iv['dose']})",
                    "source_name": iv["source_name"],
                    "url": iv["source_url"],
                })
            context_blocks.append({"threat": t, "verified_interventions": verified_steps})

        # Deduplicate sources by URL+title
        dedup_sources = []
        seen_s = set()
        for s in sources:
            k = (s["url"], s["title"])
            if k not in seen_s:
                seen_s.add(k)
                dedup_sources.append(s)

        # Build safe deterministic fallback answer from top hit
        top_t = hits[0]["threat"]
        top_steps = hits[0]["interventions"][:3]
        t_local = kb.get_threat_local_name(top_t["threat_id"], language)
        step_lines = [build_template_summary(s, language) for s in top_steps]
        deterministic_answer = (
            f"{t_local}: {top_t.get('symptoms_leaf', '')}\n" + "\n".join(step_lines)
            if step_lines
            else f"{t_local}: {top_t.get('symptoms_leaf', '')} Consult your local KVK or call {kcc.get('toll_free_number', '1800-180-1551')}."
        )

        if self.available and self._client is not None and self.active_model:
            try:
                lang_name = {"en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati"}.get(language, "English")
                prompt = (
                    f"You are Ask Khet-Mitra. Answer in simple {lang_name} using ONLY the verified JSON records below. "
                    "NEVER invent any pesticide or dose that is not inside the verified records. Keep all doses and waiting periods exact. "
                    "If the answer is not in the records, say you do not know and suggest asking an expert.\n"
                    f"Farmer question: {question}\n"
                    f"Verified records: {json.dumps(context_blocks, ensure_ascii=False)}"
                )
                resp, _ = self._generate_with_fallback(
                    contents=prompt,
                    config={"temperature": 0.1},
                )
                txt = (resp.text or "").strip()
                # Check numeric consistency across concatenated top interventions
                allowed_union: set[float] = {1800.0, 180.0, 1551.0}
                for s in top_steps:
                    allowed_union |= extract_numbers(
                        f"{s.get('formulation','')} {s.get('dose','')} {s.get('water_volume','')} {s.get('waiting_period_days','')} {s.get('application_notes','')}"
                    )
                if txt and extract_numbers(txt).issubset(allowed_union):
                    return {
                        "answer": txt,
                        "sources": dedup_sources[:6],
                        "offer_escalation": False,
                        "used_ai": True,
                        "kcc_helpline": kcc.get("toll_free_number", "1800-180-1551"),
                    }
            except Exception as exc:
                logger.warning("Gemini grounded_chat fallback (%s).", exc)

        return {
            "answer": deterministic_answer,
            "sources": dedup_sources[:6],
            "offer_escalation": False,
            "used_ai": False,
            "kcc_helpline": kcc.get("toll_free_number", "1800-180-1551"),
        }

    def synthesize_tts_fallback(self, text: str, language: str = "en") -> Path | None:
        """Optional server-side Gemini TTS audio cache when device lacks local SpeechSynthesis voice."""
        if not self.available or self._client is None or not self.tts_model:
            return None
        digest = hashlib.sha256(f"{language}:{text}".encode("utf-8")).hexdigest()[:16]
        out_path = self.settings.tts_cache_dir / f"{language}_{digest}.wav"
        if out_path.exists():
            return out_path
        try:
            resp = self._client.models.generate_content(
                model=self.tts_model,
                contents=text,
                config={"response_modalities": ["AUDIO"]},
            )
            for cand in getattr(resp, "candidates", []) or []:
                for part in getattr(cand.content, "parts", []) or []:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        out_path.write_bytes(inline.data)
                        return out_path
        except Exception as exc:
            logger.warning("Gemini TTS fallback unavailable (%s).", exc)
        return None


_gemini: GeminiService | None = None


def get_gemini_service() -> GeminiService:
    global _gemini
    if _gemini is None:
        _gemini = GeminiService()
    return _gemini
