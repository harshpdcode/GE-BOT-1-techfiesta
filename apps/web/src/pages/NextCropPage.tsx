import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, Ban, CheckCircle2, ExternalLink, RefreshCw, Sprout } from "lucide-react";
import { useAppPrefs } from "../AppContext";
import { getLocalCropName } from "../lib/cropNames";
import { api, FarmItem, PlotItem } from "../lib/api";
import { Button, Card, EmptyStateIllustration, ProvenanceBadge } from "../components/ui/Primitives";
import { PageSkeleton } from "../components/ui/PageSkeleton";

export function NextCropPage() {
  const { t } = useTranslation();
  const { activeFarmId, activePlotId, setActivePlotId, lang } = useAppPrefs();
  const [farms, setFarms] = useState<FarmItem[]>([]);
  const [selectedPlotId, setSelectedPlotId] = useState("");
  const [farmsLoaded, setFarmsLoaded] = useState(false);
  const [targetSeason, setTargetSeason] = useState("Kharif");
  const [result, setResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.farms().then((res) => {
      const fs = res.farms || [];
      setFarms(fs);
      const preferredFarm = fs.find((f) => f.id === activeFarmId) || fs[0];
      const preferredPlot = preferredFarm?.plots?.find((plot) => plot.id === activePlotId)
        || preferredFarm?.plots?.[0]
        || fs.flatMap((farm) => farm.plots || [])[0];
      setSelectedPlotId(preferredPlot?.id || "");
      if (preferredPlot) setActivePlotId(preferredPlot.id);
    }).catch((error: any) => {
      setErr(error?.message || "Could not load your farm plots.");
    }).finally(() => setFarmsLoaded(true));
  }, []);

  const allPlots: { farmName: string; plot: PlotItem }[] = farms.flatMap((f) =>
    (f.plots || []).map((p) => ({ farmName: f.name, plot: p }))
  );

  const runEngine = async () => {
    // Do not send stale plot IDs restored from a different account/session.
    if (!selectedPlotId || !allPlots.some(({ plot }) => plot.id === selectedPlotId)) return;
    setLoading(true);
    setErr("");
    try {
      const res = await api.nextCrop(selectedPlotId, { target_season: targetSeason, language: lang } as any);
      setResult(res);
    } catch (ex: any) {
      setErr(ex.message || "Could not compute rotation");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (farmsLoaded && selectedPlotId && allPlots.some(({ plot }) => plot.id === selectedPlotId)) void runEngine();
  }, [farmsLoaded, selectedPlotId]);

  const recs = result?.top_3 || result?.all_ranked || [];
  const avoidList = result?.do_not_grow || [];

  if (!farmsLoaded || (selectedPlotId && loading && !result)) return <PageSkeleton kind="rotation" />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink flex items-center gap-2">
            <Sprout className="w-6 h-6 text-accent" />
            {t("rotation.title")}
          </h1>
          <p className="text-xs text-muted mt-1">{result?.disclaimer || t("rotation.disclaimer")}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedPlotId}
            onChange={(e) => {
              setSelectedPlotId(e.target.value);
              setActivePlotId(e.target.value);
            }}
            className="px-3 py-2 rounded-xl border border-borderline bg-surface text-sm min-h-[44px]"
          >
            {!selectedPlotId && <option value="">{farmsLoaded ? "No plots available" : "Loading plots…"}</option>}
            {allPlots.map(({ farmName, plot }) => (
              <option key={plot.id} value={plot.id}>
                {farmName} — {plot.name} ({getLocalCropName(plot.crop_id, lang)})
              </option>
            ))}
          </select>

          <select
            value={targetSeason}
            onChange={(e) => setTargetSeason(e.target.value)}
            className="px-3 py-2 rounded-xl border border-borderline bg-surface text-sm min-h-[44px]"
          >
            <option value="Kharif">Next Season: Kharif</option>
            <option value="Rabi">Next Season: Rabi</option>
            <option value="Zaid">Next Season: Zaid</option>
          </select>

          <Button onClick={runEngine} disabled={loading || !farmsLoaded || !allPlots.some(({ plot }) => plot.id === selectedPlotId)}>
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            {t("rotation.run_engine")}
          </Button>
        </div>
      </div>

      {err && <div className="rounded-xl bg-red-50 border border-status-red/30 p-3 text-sm text-red-900">{err}</div>}

      {!farmsLoaded ? (
        <Card className="text-sm text-muted">Loading your farm plots…</Card>
      ) : allPlots.length === 0 ? (
        <EmptyStateIllustration
          title="No mapped plots yet"
          description="Draw your farm and assign a crop to a plot to compute rule-based rotation options."
        />
      ) : result ? (
        <>
          <Card className="bg-canvas/70 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="space-y-0.5">
              <div className="font-bold text-ink">
                Previous Crop: <span className="uppercase">{result.previous_crop}</span> • Target Season:{" "}
                <span className="uppercase">{result.target_season}</span> • State: {result.state}
              </div>
              <div className="text-muted">
                Open-Meteo Rainfall Normal: {result.rainfall_context?.annual_rainfall_mm ? `${result.rainfall_context.annual_rainfall_mm} mm/yr` : "Unavailable"}
              </div>
            </div>
            <ProvenanceBadge source="computed" />
          </Card>

          <div className="space-y-3">
            <h2 className="font-bold text-lg text-ink">{t("rotation.recommended")}</h2>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              {recs.map((rec: any, idx: number) => (
                <Card key={rec.crop_id} className="space-y-3 border-t-4 border-t-accent">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="text-[11px] font-bold uppercase text-accent">Option #{idx + 1} • {rec.family}</span>
                      <h3 className="text-xl font-bold text-ink">{rec.name}</h3>
                    </div>
                    <span className="px-3 py-1 rounded-full bg-accent-soft text-accent-deep font-bold text-sm">
                      {rec.score} / 100
                    </span>
                  </div>

                  <div className="text-xs bg-canvas rounded-xl px-3 py-2 border border-borderline/60">
                    <strong>{t("rotation.sowing_window")}:</strong> {rec.sowing_window} • {t("rotation.duration_label")}:{" "}
                    <strong>{rec.duration_days} {t("result.days")}</strong>
                  </div>

                  <div className="space-y-1">
                    <div className="text-xs font-bold text-ink flex items-center gap-1">
                      <CheckCircle2 className="w-4 h-4 text-accent" />
                      {t("rotation.why_list")}
                    </div>
                    <ul className="text-xs text-muted list-disc pl-4 space-y-1">
                      {(rec.why || []).map((w: string, i: number) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  </div>

                  {rec.watch_out?.length > 0 && (
                    <div className="space-y-1 rounded-xl bg-amber-50 border border-amber-200 p-2.5">
                      <div className="text-xs font-bold text-amber-900 flex items-center gap-1">
                        <AlertTriangle className="w-3.5 h-3.5" />
                        {t("rotation.warnings")}
                      </div>
                      <ul className="text-xs text-amber-900 list-disc pl-4 space-y-0.5">
                        {rec.watch_out.map((w: string, i: number) => (
                          <li key={i}>{w}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {rec.source_url && (
                    <div className="pt-2 border-t border-borderline text-[11px]">
                      <a href={rec.source_url} target="_blank" rel="noreferrer" className="text-accent font-semibold hover:underline inline-flex items-center gap-1">
                        {rec.source_name || "Official Source"} <ExternalLink className="w-3 h-3" />
                      </a>
                    </div>
                  )}
                </Card>
              ))}
            </div>
          </div>

          {avoidList.length > 0 && (
            <Card className="space-y-3">
              <h2 className="font-bold text-lg text-ink flex items-center gap-2">
                <Ban className="w-5 h-5 text-status-red" />
                {t("rotation.excluded")}
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {avoidList.map((ex: any) => (
                  <div key={ex.crop_id} className="rounded-xl bg-red-50/70 border border-status-red/25 p-3 text-xs space-y-1">
                    <div className="font-bold text-red-900">{ex.name} ({ex.family})</div>
                    <ul className="list-disc pl-4 text-red-800 space-y-0.5">
                      {(ex.reasons || []).map((r: string, i: number) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </>
      ) : null}
    </div>
  );
}
