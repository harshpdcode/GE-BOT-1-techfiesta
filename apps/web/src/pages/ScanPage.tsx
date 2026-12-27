import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Camera, Check, ChevronRight, Leaf, Sparkles } from "lucide-react";
import { motion } from "framer-motion";
import { api, CropItem, FieldItem } from "../lib/api";
import { enqueueOfflineScan } from "../lib/offlineQueue";
import { useAppPrefs } from "../AppContext";
import { Button, Card, StatusPill } from "../components/ui/Primitives";
import { CameraGuide } from "../components/ui/CameraGuide";
import { PageSkeleton } from "../components/ui/PageSkeleton";

const STAGES = ["seedling", "vegetative", "flowering", "fruiting", "harvest"];

export function ScanPage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const { lang, includeSimulated, activePlotId } = useAppPrefs();

  const [crops, setCrops] = useState<CropItem[]>([]);
  const [fields, setFields] = useState<FieldItem[]>([]);
  const [plots, setPlots] = useState<{ id: string; name: string; farmName: string; crop_id: string }[]>([]);
  const [loadingPlots, setLoadingPlots] = useState(true);
  const [step, setStep] = useState<0 | 1 | 2 | 3>(0);
  const [mode, setMode] = useState<"quick" | "detailed">(() => sessionStorage.getItem("gebot_scan_mode") === "quick" ? "quick" : "detailed");

  const [cropId, setCropId] = useState<string>("tomato");
  const [stage, setStage] = useState<string>("vegetative");
  const [fieldId, setFieldId] = useState<string>("");
  const [plotId, setPlotId] = useState<string>(activePlotId || "");
  const [symptoms, setSymptoms] = useState<{ spots: boolean; wilting: boolean; insects: boolean }>({
    spots: false,
    wilting: false,
    insects: false,
  });
  const [exifConsent, setExifConsent] = useState(false);
  const [photoBlob, setPhotoBlob] = useState<Blob | File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    let current = true;
    setLoadingPlots(true);
    Promise.allSettled([api.crops(lang), api.fields(false), api.farms()]).then(([cropResult, fieldResult, farmResult]) => {
      if (!current) return;
      if (cropResult.status === "fulfilled") setCrops(cropResult.value.crops || []);
      if (fieldResult.status === "fulfilled") {
        setFields(fieldResult.value.fields || []);
        if (fieldResult.value.fields?.length > 0 && !fieldId) setFieldId(fieldResult.value.fields[0].id);
      }
      const farms = farmResult.status === "fulfilled" ? farmResult.value.farms || [] : [];
      const list = farms.flatMap((f) =>
        (f.plots || []).map((p) => ({ id: p.id, name: p.name, farmName: f.name, crop_id: p.crop_id }))
      );
      setPlots(list);
      // localStorage can contain a plot from another account or a plot that
      // was deleted. Never submit that stale ID; choose an owned plot instead.
      const active = list.find((p) => p.id === activePlotId) || list[0];
      setPlotId(active?.id || "");
      if (active?.crop_id) setCropId(active.crop_id);
    }).finally(() => { if (current) setLoadingPlots(false); });
    return () => { current = false; };
  }, [lang, includeSimulated, activePlotId]);

  if (loadingPlots) return <PageSkeleton kind="scan" />;

  const handleSubmit = async () => {
    if (!photoBlob) return;
    setSubmitting(true);
    setErrorMsg("");

    const fd = new FormData();
    fd.append("image", photoBlob, (photoBlob as File).name || "leaf.jpg");
    if (cropId && cropId !== "unknown") fd.append("crop_id", cropId);
    fd.append("stage", stage);
    if (fieldId) fd.append("field_id", fieldId);
    if (plotId) fd.append("plot_id", plotId);
    fd.append("language", lang);
    fd.append("symptom_answers", JSON.stringify(symptoms));
    fd.append("exif_consent", String(exifConsent));

    try {
      if (!navigator.onLine) throw new Error("offline");
      const res = await api.scan(fd);
      nav(`/result/${res.id}`, { state: { result: res } });
    } catch (err: any) {
      // Save to IndexedDB offline queue if network or server unreachable
      if (!navigator.onLine) {
        await enqueueOfflineScan({
          imageBlob: photoBlob,
          filename: (photoBlob as File).name || "leaf.jpg",
          cropId,
          stage,
          fieldId: fieldId || undefined,
          language: lang,
          symptomAnswers: symptoms,
          exifConsent,
        });
        nav("/");
      } else {
        setErrorMsg(err?.message || "Could not complete scan right now. Check connection or queue offline.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-2xl font-bold text-ink">{t("nav.scan")}</h1>
        {step > 0 && <div className="flex items-center gap-1.5 text-sm font-bold">
          {[1, 2, 3].map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => setStep(n as 1 | 2 | 3)}
              className={`w-9 h-9 rounded-full min-h-[36px] ${
                step === n ? "bg-accent text-white" : step > n ? "bg-accent-soft text-accent-deep" : "bg-surface border border-borderline text-muted"
              }`}
            >
              {n}
            </button>
          ))}
        </div>}
      </div>

      {step === 0 && <div className="grid gap-4 sm:grid-cols-2">
        <button type="button" onClick={() => { setMode("quick"); sessionStorage.setItem("gebot_scan_mode", "quick"); setStep(3); }} className="min-h-56 rounded-[24px] border-2 border-accent bg-accent/5 p-6 text-left hover:bg-accent/10">
          <Camera className="h-8 w-8 text-accent"/><h2 className="mt-5 text-xl font-bold">Quick Scan</h2><p className="mt-2 text-sm text-muted">Open the camera and scan a leaf using your active plot details.</p>
        </button>
        <button type="button" onClick={() => { setMode("detailed"); sessionStorage.setItem("gebot_scan_mode", "detailed"); setStep(1); }} className="min-h-56 rounded-[24px] border border-borderline bg-surface p-6 text-left hover:border-accent">
          <Leaf className="h-8 w-8 text-accent"/><h2 className="mt-5 text-xl font-bold">Detailed Scan</h2><p className="mt-2 text-sm text-muted">Choose crop, stage, symptoms, plot and photo privacy settings.</p>
        </button>
      </div>}

      {step === 1 && (
        <Card className="space-y-4">
          <h2 className="text-xl font-bold text-ink">{t("scan.step1_crop")}</h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            <button
              type="button"
              onClick={() => {
                setCropId("unknown");
                setStep(2);
              }}
              className={`p-3 rounded-[16px] border-2 text-left transition-all ${
                cropId === "unknown" ? "border-accent bg-accent-soft/60" : "border-borderline bg-canvas/50"
              }`}
            >
              <div className="text-2xl">❓</div>
              <div className="font-bold text-ink mt-1">{t("scan.dont_know_crop")}</div>
            </button>
            {crops.map((c) => {
              const selected = cropId === c.crop_id;
              return (
                <button
                  key={c.crop_id}
                  type="button"
                  onClick={() => {
                    setCropId(c.crop_id);
                    setStep(2);
                  }}
                  className={`p-3 rounded-[16px] border-2 text-left transition-all flex flex-col justify-between ${
                    selected ? "border-accent bg-accent-soft/60" : "border-borderline bg-surface hover:border-accent/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <Leaf className="h-6 w-6 text-accent" />
                    {selected && <Check className="w-5 h-5 text-accent" />}
                  </div>
                  <div className="mt-2">
                    <div className="font-bold text-ink leading-snug">{c.display_name}</div>
                    <div className="text-[11px] font-semibold mt-0.5 text-muted">
                      {c.tier === "trained" ? t("scan.trained_badge") : t("scan.advisory_badge")}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
          <Button className="w-full" onClick={() => setStep(2)}>
            {t("lang_picker.continue")} <ChevronRight className="w-5 h-5" />
          </Button>
        </Card>
      )}

      {step === 2 && (
        <Card className="space-y-5">
          <div className="space-y-3">
            <h2 className="text-xl font-bold text-ink">{t("scan.step2_stage")}</h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
              {STAGES.map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStage(st)}
                  className={`p-3 rounded-[16px] border-2 font-semibold text-left ${
                    stage === st ? "border-accent bg-accent-soft/60 text-accent-deep" : "border-borderline bg-surface"
                  }`}
                >
                  {t(`scan.stages.${st}`)}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2.5">
            <h3 className="font-bold text-ink">{t("scan.step3_symptoms")}</h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {[
                { key: "spots", label: t("scan.symp_spots") },
                { key: "wilting", label: t("scan.symp_wilting") },
                { key: "insects", label: t("scan.symp_insects") },
              ].map((q) => {
                const active = (symptoms as any)[q.key];
                return (
                  <button
                    key={q.key}
                    type="button"
                    onClick={() => setSymptoms((s) => ({ ...s, [q.key]: !active }))}
                    className={`p-3 rounded-[16px] border-2 font-semibold text-left flex items-center justify-between ${
                      active ? "border-accent bg-accent-soft/60" : "border-borderline bg-surface"
                    }`}
                  >
                    <span>{q.label}</span>
                    {active && <Check className="w-4 h-4 text-accent" />}
                  </button>
                );
              })}
            </div>
          </div>

          {plots.length > 0 && (
            <div className="space-y-1.5">
              <label className="font-semibold text-sm text-muted block">{t("dashboard.plot_switcher")}</label>
              <select
                value={plotId}
                onChange={(e) => {
                  const selected = plots.find((p) => p.id === e.target.value);
                  setPlotId(selected?.id || "");
                  if (selected?.crop_id) setCropId(selected.crop_id);
                }}
                disabled={loadingPlots || plots.length === 0}
                className="w-full rounded-[14px] border border-borderline bg-surface px-3 py-2.5 text-ink disabled:opacity-60"
              >
                <option value="">{loadingPlots ? "Loading your plots…" : plots.length ? "No specific plot" : "No farm plots available"}</option>
                {plots.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.farmName} — {p.name} ({p.crop_id})
                  </option>
                ))}
              </select>
            </div>
          )}

          {fields.length > 0 && (
            <div className="space-y-1.5">
              <label className="font-semibold text-sm text-muted block">{t("nav.fields")}</label>
              <select
                value={fieldId}
                onChange={(e) => setFieldId(e.target.value)}
                className="w-full rounded-[14px] border border-borderline bg-surface px-3 py-2.5 text-ink"
              >
                <option value="">Pune Demo Default (18.52, 73.85)</option>
                {fields.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} — {f.district} ({f.crop_id})
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex gap-3">
            <Button variant="secondary" onClick={() => setStep(1)}>Back</Button>
            <Button className="flex-1" onClick={() => setStep(3)}>
              {t("lang_picker.continue")} <ChevronRight className="w-5 h-5" />
            </Button>
          </div>
        </Card>
      )}

      {step === 3 && (
        <Card className="space-y-4">
          <h2 className="text-xl font-bold text-ink">{t("scan.step4_camera")}</h2>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm text-muted">This scan is set to:</span>
            <button type="button" onClick={() => setStep(1)} className="rounded-full border border-accent/30 bg-accent/5 px-4 py-2 text-sm font-semibold text-accent">
              {crops.find(c => c.crop_id === cropId)?.display_name || cropId} · change crop
            </button>
          </div>

          {!previewUrl ? (
            <CameraGuide
              autoStart={mode === "quick"}
              onPhotoReady={(blob, url) => {
                setPhotoBlob(blob);
                setPreviewUrl(url);
              }}
            />
          ) : (
            <div className="space-y-4">
              <div className="relative rounded-[18px] overflow-hidden border border-borderline bg-black/5">
                <img src={previewUrl} alt="Leaf preview" className="w-full max-h-[340px] object-contain mx-auto" />
                {submitting && (
                  <div className="absolute inset-0 bg-black/45 flex flex-col items-center justify-center text-white gap-3 p-4">
                    <motion.div
                      className="w-4/5 h-1 bg-accent-soft rounded-full shadow-[0_0_12px_#E6F1EA]"
                      animate={{ y: [-90, 90, -90] }}
                      transition={{ duration: 1.4, repeat: Infinity, ease: "easeInOut" }}
                    />
                    <StatusPill tone="info" label={t("scan.analyzing")} />
                  </div>
                )}
              </div>

              {mode === "detailed" && <label className="flex items-center gap-3 text-sm text-muted cursor-pointer">
                <input
                  type="checkbox"
                  checked={exifConsent}
                  onChange={(e) => setExifConsent(e.target.checked)}
                  className="w-5 h-5 accent-accent min-h-0"
                />
                <span>{t("scan.exif_consent")}</span>
              </label>}

              {errorMsg && <p className="text-status-red font-semibold text-sm">{errorMsg}</p>}

              <div className="flex flex-col sm:flex-row gap-3">
                <Button
                  type="button"
                  variant="secondary"
                  disabled={submitting}
                  onClick={() => {
                    setPhotoBlob(null);
                    setPreviewUrl("");
                  }}
                >
                  {t("scan.retake")}
                </Button>
                <Button type="button" className="flex-1" disabled={submitting} onClick={handleSubmit}>
                  <Sparkles className="w-5 h-5" /> {submitting ? t("scan.analyzing") : t("home.start_scan")}
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
