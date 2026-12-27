import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ChevronDown, ChevronUp, PhoneCall, Share2, Stethoscope, Volume2, VolumeX } from "lucide-react";
import { motion } from "framer-motion";
import { api, ScanResult } from "../lib/api";
import { speakText, stopSpeaking } from "../lib/voice";
import { getScanGuidance } from "../lib/scanGuidance";
import { useAppPrefs } from "../AppContext";
import { ActionCard, Button, Card, Gauge, Skeleton, StatusPill } from "../components/ui/Primitives";

export function ResultPage() {
  const { id } = useParams();
  const loc = useLocation();
  const { t } = useTranslation();
  const { simpleMode, setSimpleMode, lang } = useAppPrefs();

  const [scan, setScan] = useState<ScanResult | null>((loc.state as any)?.result || null);
  const [loading, setLoading] = useState(!scan);
  const [speaking, setSpeaking] = useState(false);
  const [showWhy, setShowWhy] = useState(false);
  const [escalateSent, setEscalateSent] = useState(false);
  const [consentRetrain, setConsentRetrain] = useState(true);
  const [imageAttempt, setImageAttempt] = useState(0);
  const [imageUnavailable, setImageUnavailable] = useState(false);

  useEffect(() => {
    if (!id) return;
    api.getScan(id)
      .then((res) => setScan(res))
      .catch(() => {})
      .finally(() => setLoading(false));
    return () => stopSpeaking();
  }, [id]);

  useEffect(() => {
    setImageAttempt(0);
    setImageUnavailable(false);
  }, [scan?.id, scan?.image_url]);

  if (loading) {
    return (
      <div className="max-w-3xl mx-auto space-y-4">
        <div className="flex justify-between gap-3"><Skeleton className="h-5 w-32" /><Skeleton className="h-7 w-40 rounded-full" /></div>
        <Card><div className="flex gap-4"><Skeleton className="h-32 w-32 shrink-0 rounded-xl" /><div className="flex-1 space-y-3"><Skeleton className="h-6 w-40 rounded-full" /><Skeleton className="h-7 w-64 max-w-full" /><Skeleton className="h-11 w-28 rounded-xl" /></div></div><Skeleton className="mt-5 h-16" /></Card>
        <Skeleton className="h-32 rounded-[18px]" />
        <Skeleton className="h-52 rounded-[18px]" />
      </div>
    );
  }

  if (!scan) {
    return (
      <Card className="max-w-xl mx-auto text-center space-y-3">
        <p className="font-bold text-ink">Scan result not found.</p>
        <Link to="/scan"><Button>{t("home.start_scan")}</Button></Link>
      </Card>
    );
  }

  const stateTitle = t(`result.states.${scan.decision_state}`);
  const cropMismatch = Boolean(scan.gemini_second_opinion?.crop_mismatch);
  const scanGuidance = getScanGuidance(lang);
  const scanGuidanceCard = (
    <Card className="space-y-3 border-status-blue/25 bg-blue-50/30">
      <div>
        <h2 className="text-lg font-bold text-ink">{scanGuidance.title}</h2>
        <p className="mt-1 text-sm text-muted">{scanGuidance.note}</p>
      </div>
      <ol className="list-decimal space-y-2 pl-5 text-sm text-ink">
        {scanGuidance.steps.map((step) => <li key={step}>{step}</li>)}
      </ol>
    </Card>
  );
  const rawDiseaseTitle = scan.top_threat_local_name || scan.top_threat?.name_en || scan.crop_local_name || "";
  const rejectedNonLeaf = scan.quality?.reason === "not_a_leaf";
  const rejectedScope = scan.quality?.reason === "unsupported_crop" || scan.quality?.reason === "crop_mismatch" || scan.quality?.reason === "scope_unverified";
  const rejectedPhoto = rejectedNonLeaf || rejectedScope;
  const qualityMessage = scan.quality?.reason === "crop_mismatch"
    ? scan.quality.detected_plant
      ? t("scan.quality_crop_mismatch", { plant: scan.quality.detected_plant })
      : t("scan.quality_crop_mismatch_generic")
    : scan.quality?.reason === "unsupported_crop"
    ? scan.quality.detected_plant
      ? t("scan.quality_unsupported_plant", { plant: scan.quality.detected_plant })
      : t("scan.quality_unsupported_generic")
    : scan.quality?.reason === "scope_unverified"
      ? t("scan.quality_scope_unverified")
      : rejectedNonLeaf
        ? t("scan.quality_not_leaf")
        : scan.quality?.tip;
  const diseaseTitle = scan.quality?.reason === "crop_mismatch"
    ? t("scan.quality_crop_mismatch_title")
    : scan.quality?.reason === "unsupported_crop"
    ? t("scan.quality_unsupported_title")
    : scan.quality?.reason === "scope_unverified"
    ? t("scan.quality_scope_title")
    : rejectedNonLeaf
    ? t("scan.quality_not_leaf_title")
    : cropMismatch
    ? "Crop mismatch — confirm the selected crop"
    : scan.decision_state === "uncertain" && (scan.top_threat_local_name || scan.top_threat)
      ? `Possible match: ${rawDiseaseTitle}`
      : rawDiseaseTitle;
  const firstActionText =
    scan.interventions?.[0]?.localized_summary?.text ||
    scan.interventions?.[0]?.application_notes ||
    scan.escalation_reason ||
    t("result.kvk_notice");

  const handleListen = () => {
    if (speaking) {
      stopSpeaking();
      setSpeaking(false);
      return;
    }
    const textToSpeak = `${stateTitle}. ${diseaseTitle}. ${rejectedPhoto ? qualityMessage : firstActionText}`;
    setSpeaking(true);
    speakText(textToSpeak, scan.language || lang, () => setSpeaking(false));
  };

  const handleAskExpert = async () => {
    try {
      await api.createEscalation({
        scan_id: scan.id,
        reason: "Farmer tapped Ask an Agricultural Expert on result screen",
        urgency: scan.severity?.bucket === "severe" ? "high" : "medium",
        farmer_consent_retrain: consentRetrain,
      });
      setEscalateSent(true);
    } catch {
      // ignore duplicate
    }
  };

  const retryScanImage = () => {
    if (imageAttempt >= 2) {
      setImageUnavailable(true);
      return;
    }

    const nextAttempt = imageAttempt + 1;
    setImageUnavailable(false);
    if (imageAttempt === 0 && id) {
      api.getScan(id).then(setScan).catch(() => {});
    }
    window.setTimeout(() => setImageAttempt(nextAttempt), nextAttempt * 350);
  };

  const whatsappUrl = `https://wa.me/?text=${encodeURIComponent(
    `GE-BOT-1 Case ${scan.id}: ${stateTitle} (${diseaseTitle}). Crop: ${scan.crop_local_name || scan.crop_id || "unknown"}.`
  )}`;

  const uncertainMode = scan.decision_state === "uncertain" || scan.decision_state === "retake_required" || scan.decision_state === "advisory_only";

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => setSimpleMode(!simpleMode)}
          className="text-sm font-semibold underline text-accent min-h-0"
        >
          {simpleMode ? "Show full details" : t("result.simple_mode_on")}
        </button>
        {scan.tier === "advisory" && (
          <StatusPill tone="advisory_only" label="Advisory tier — lower confidence" />
        )}
      </div>

      {/* Verdict Card */}
      <motion.div
        initial={{ scale: 0.96, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ type: "spring", stiffness: 260, damping: 24 }}
      >
        <Card className="space-y-4">
          <div className="flex flex-col sm:flex-row gap-4 items-start">
            {scan.image_url && !imageUnavailable ? (
              <img
                key={`${scan.id}-${imageAttempt}`}
                src={`${scan.image_url}${scan.image_url.includes("?") ? "&" : "?"}retry=${scan.id}-${imageAttempt}`}
                alt="Scanned crop leaf"
                onError={retryScanImage}
                className="w-full sm:w-32 h-40 sm:h-32 object-cover rounded-[14px] border border-borderline shrink-0"
              />
            ) : scan.image_url ? (
              <div className="w-full sm:w-32 h-40 sm:h-32 rounded-[14px] border border-borderline bg-canvas text-muted text-xs flex items-center justify-center text-center p-3 shrink-0">
                Photo unavailable. Reopen this scan to try again.
              </div>
            ) : null}
            <div className="flex-1 space-y-2">
              <StatusPill tone={scan.decision_state} label={stateTitle} />
              <h1 className="text-2xl font-bold text-ink leading-snug">
                {diseaseTitle || scan.crop_local_name || "Crop Check"}
              </h1>
              {scan.decision_state === "uncertain" && !cropMismatch && (scan.top_threat || scan.top_threat_local_name) && (
                <p className="text-sm text-muted">
                  Tentative visual match{scan.predictions?.[0]?.probability != null ? ` · top model score ${Math.round(scan.predictions[0].probability * 100)}%` : ""}. Expert confirmation is recommended.
                </p>
              )}
              {scan.decision_state === "retake_required" && qualityMessage && (
                <p className="text-status-red font-semibold">
                  {qualityMessage}
                </p>
              )}
              <div className="pt-1 flex flex-wrap gap-2">
                <Button onClick={handleListen} className="w-full sm:w-auto">
                  {speaking ? <VolumeX className="w-5 h-5" /> : <Volume2 className="w-5 h-5" />}
                  {speaking ? t("result.stop_audio") : t("result.listen")}
                </Button>
                {scan.decision_state === "retake_required" && (
                  <Link to="/scan">
                    <Button variant="secondary">{t("scan.retake")}</Button>
                  </Link>
                )}
              </div>
            </div>
          </div>

          {!simpleMode && scan.severity && scan.severity.bucket !== "unknown" && (
            <div className="pt-3 border-t border-borderline">
              <Gauge
                valuePct={scan.severity.lesion_pct}
                label={`${t("result.severity_title")}: ${scan.severity.bucket.toUpperCase()}`}
                sublabel={scan.severity.note}
              />
            </div>
          )}
        </Card>
      </motion.div>

      {!rejectedPhoto && scan.predictions?.[0] && (
        <Card className="space-y-2 border-accent/20 bg-accent-soft/20">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-bold text-ink">{t("result.model_signal_title")}</h2>
            <span className="rounded-full border border-borderline bg-surface px-3 py-1 text-xs font-bold text-muted">
              {t("result.model_score", { score: Math.round(scan.predictions[0].probability * 100) })}
            </span>
          </div>
          <p className="text-sm leading-relaxed text-muted">
            {scan.decision_state === "likely" || scan.decision_state === "healthy"
              ? t("result.model_signal_strong")
              : t("result.model_signal_cautious")}
          </p>
          {scan.crop_local_name && <p className="text-xs font-semibold text-ink">{t("result.crop_context", { crop: scan.crop_local_name })}</p>}
        </Card>
      )}

      {/* Very Simple Mode shows only 1 step + audio */}
      {simpleMode ? (
        <>
          <Card className="space-y-3 bg-accent-soft/40">
            <p className="text-lg font-bold text-ink">{firstActionText}</p>
            {scan.interventions[0] && (
              <p className="text-sm text-muted">Source: {scan.interventions[0].source_name}</p>
            )}
          </Card>
          {scanGuidanceCard}
        </>
      ) : (
        <>
          {/* Expert Reply / Escalation Banner */}
          {scan.escalation?.expert_reply ? (
            <Card className="border-accent bg-accent-soft/50 space-y-2">
              <div className="flex items-center justify-between">
                <StatusPill tone="healthy" label="Expert Confirmed Reply" />
                <Button variant="secondary" onClick={() => speakText(scan.escalation?.expert_reply || "", scan.escalation?.reply_language || lang)}>
                  <Volume2 className="w-4 h-4" /> {t("result.listen")}
                </Button>
              </div>
              <p className="text-ink font-medium">{scan.escalation.expert_reply}</p>
            </Card>
          ) : (scan.should_escalate || escalateSent) && (
            <Card className="border-status-amber/50 bg-amber-50/70 space-y-2">
              <StatusPill tone="watch" label={t("result.escalated_banner")} />
              {scan.escalation_reason && <p className="text-sm text-ink">{scan.escalation_reason}</p>}
            </Card>
          )}

          {/* Gemini AI Second Opinion (never verified, clearly tagged) */}
          {scan.gemini_second_opinion && (
            <Card className={`space-y-1.5 ${cropMismatch ? "border-status-amber/60 bg-amber-50/70" : "bg-blue-50/50 border-status-blue/30"}`}>
              {cropMismatch && (
                <p className="font-bold text-amber-950">
                  The photo may show {scan.gemini_second_opinion.observed_crop || scan.gemini_second_opinion.crop_guess}, but this scan is set to {scan.crop_local_name || scan.crop_id || "another crop"}. Confirm the crop and scan again. Disease advice is withheld.
                </p>
              )}
              <StatusPill tone="info" label={scan.gemini_second_opinion.label} />
              <p className="text-sm text-ink">{scan.gemini_second_opinion.visible_symptoms}</p>
              {scan.gemini_second_opinion.candidate_threats?.length > 0 && (
                <p className="text-xs text-muted">
                  Candidates: {scan.gemini_second_opinion.candidate_threats.join(", ")}
                </p>
              )}
            </Card>
          )}

          {/* Action Cards */}
          {scan.interventions.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-lg font-bold text-ink">{t("result.actions_title")}</h2>
              {scan.interventions.slice(0, 3).map((iv, idx) => (
                <ActionCard key={`${iv.active_ingredient_or_practice}-${idx}`} index={idx + 1} item={iv} />
              ))}
            </section>
          )}

          {scanGuidanceCard}

          {/* Explainable "How we decided" panel */}
          <Card className="space-y-3">
            <button
              type="button"
              onClick={() => setShowWhy((s) => !s)}
              className="w-full flex items-center justify-between font-bold text-ink min-h-[44px]"
            >
              <span>{t("result.why_title")}</span>
              {showWhy ? <ChevronUp className="w-5 h-5" /> : <ChevronDown className="w-5 h-5" />}
            </button>
            {showWhy && (
              <div className="space-y-3 pt-2 border-t border-borderline text-sm">
                <ul className="list-disc pl-5 space-y-1 text-ink">
                  {(scan.risk?.reasons || []).map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 bg-canvas rounded-xl p-3">
                  <div><span className="text-muted block text-xs">Image</span><strong>{Math.round((scan.risk?.image_evidence || 0) * 100)}%</strong></div>
                  <div><span className="text-muted block text-xs">Weather</span><strong>{Math.round((scan.risk?.weather_favourability || 0) * 100)}%</strong></div>
                  <div><span className="text-muted block text-xs">Stage</span><strong>{Math.round((scan.risk?.stage_susceptibility || 0) * 100)}%</strong></div>
                  <div><span className="text-muted block text-xs">Nearby</span><strong>{scan.risk?.neighbour_signal ?? 0}</strong></div>
                </div>
                {scan.risk?.weather && (
                  <p className="text-xs text-muted">
                    Rule: <strong>{scan.risk.weather.rule_name}</strong> ({scan.risk.weather.published_accuracy}).{" "}
                    {scan.risk.weather.applicability_note} —{" "}
                    <a href="https://open-meteo.com/en/docs" target="_blank" rel="noopener noreferrer" className="underline text-accent min-h-0">
                      {scan.risk.weather.attribution || "Weather data by Open-Meteo.com"}
                    </a>
                  </p>
                )}
              </div>
            )}
          </Card>

          {/* Calm Expert Escalation & Helpline Footer */}
          <Card className="space-y-3">
            <label className="flex items-center gap-2 text-xs text-muted">
              <input
                type="checkbox"
                checked={consentRetrain}
                onChange={(e) => setConsentRetrain(e.target.checked)}
                className="w-4 h-4 accent-accent min-h-0"
              />
              <span>Allow confirmed leaf label to improve future model accuracy</span>
            </label>
            <div className="flex flex-col sm:flex-row gap-3">
              {!scan.escalation_id && !escalateSent && (
                <Button variant={uncertainMode ? "primary" : "secondary"} onClick={handleAskExpert} className="flex-1">
                  <Stethoscope className="w-5 h-5" /> {t("result.ask_expert_btn")}
                </Button>
              )}
              <a href={whatsappUrl} target="_blank" rel="noopener noreferrer" className="flex-1">
                <Button variant="secondary" className="w-full">
                  <Share2 className="w-5 h-5" /> WhatsApp Share Case
                </Button>
              </a>
            </div>
            <div className="pt-2 border-t border-borderline text-xs text-muted space-y-1">
              <p>{t("result.kvk_notice")}</p>
              <a href="tel:18001801551" className="inline-flex items-center gap-1.5 font-bold text-accent min-h-0">
                <PhoneCall className="w-4 h-4" /> {t("result.kcc_call")}
              </a>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
