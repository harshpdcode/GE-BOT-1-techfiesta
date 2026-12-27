import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, Bot, CheckCircle2, ClipboardCheck, ExternalLink, FlaskConical } from "lucide-react";
import { useAppPrefs } from "../AppContext";
import { getLocalCropName } from "../lib/cropNames";
import { api, FarmItem, PlotItem } from "../lib/api";
import { Button, Card, EmptyStateIllustration, ProvenanceBadge } from "../components/ui/Primitives";
import { PageSkeleton } from "../components/ui/PageSkeleton";

export function SoilCardPage() {
  const { t } = useTranslation();
  const { activeFarmId, activePlotId, setActivePlotId, lang } = useAppPrefs();
  const [farms, setFarms] = useState<FarmItem[]>([]);
  const [selectedPlotId, setSelectedPlotId] = useState(activePlotId || "");
  const [ratings, setRatings] = useState<any>(null);
  const [tests, setTests] = useState<any[]>([]);
  const [robotData, setRobotData] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [loadingPage, setLoadingPage] = useState(true);

  const [sampleDate, setSampleDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [source, setSource] = useState<"soil_health_card" | "lab" | "manual">("soil_health_card");
  const [ph, setPh] = useState("6.8");
  const [ec, setEc] = useState("0.45");
  const [oc, setOc] = useState("0.55");
  const [nVal, setNVal] = useState("240");
  const [pVal, setPVal] = useState("14");
  const [kVal, setKVal] = useState("210");
  const [sVal, setSVal] = useState("12");
  const [znVal, setZnVal] = useState("0.8");
  const [feVal, setFeVal] = useState("5.2");
  const [bVal, setBVal] = useState("0.6");

  useEffect(() => {
    let current = true;
    Promise.allSettled([api.soilRatings(), api.myRobot(), api.farms()]).then(([ratingsResult, robotResult, farmResult]) => {
      if (!current) return;
      if (ratingsResult.status === "fulfilled") setRatings(ratingsResult.value);
      if (robotResult.status === "fulfilled") setRobotData(robotResult.value);
      if (farmResult.status === "fulfilled") {
        const fs = farmResult.value.farms || [];
        setFarms(fs);
        const farm = fs.find((f) => f.id === activeFarmId) || fs[0];
        if (!selectedPlotId && farm?.plots?.[0]) {
          setSelectedPlotId(farm.plots[0].id);
          setActivePlotId(farm.plots[0].id);
        }
      }
    }).finally(() => { if (current) setLoadingPage(false); });
    return () => { current = false; };
  }, []);

  useEffect(() => {
    if (!selectedPlotId) return;
    api.plotSoilTests(selectedPlotId).then((res) => setTests(res.soil_tests || [])).catch(() => {});
  }, [selectedPlotId]);

  const allPlots: { farmName: string; plot: PlotItem }[] = farms.flatMap((f) =>
    (f.plots || []).map((p) => ({ farmName: f.name, plot: p }))
  );

  if (loadingPage) return <PageSkeleton kind="soil" />;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPlotId) return;
    setSaving(true);
    setErr("");
    setMsg("");
    try {
      await api.addPlotSoilTest(selectedPlotId, {
        source,
        sample_date: sampleDate,
        ph: Number(ph),
        ec_dsm: Number(ec),
        oc_pct: Number(oc),
        n_kg_ha: Number(nVal),
        p_kg_ha: Number(pVal),
        k_kg_ha: Number(kVal),
        s: sVal ? Number(sVal) : null,
        zn: znVal ? Number(znVal) : null,
        fe: feVal ? Number(feVal) : null,
        b: bVal ? Number(bVal) : null,
      });
      const updated = await api.plotSoilTests(selectedPlotId);
      setTests(updated.soil_tests || []);
      setMsg("Soil Health Card saved with provenance (entered_by_user).");
    } catch (ex: any) {
      setErr(ex.message || "Failed to save soil test");
    } finally {
      setSaving(false);
    }
  };

  const chipColor = (cls: string) => {
    const c = (cls || "").toLowerCase();
    if (c === "low" || c === "acidic" || c === "saline") return "bg-amber-50 text-amber-900 border-amber-200";
    if (c === "high" || c === "alkaline") return "bg-blue-50 text-blue-900 border-blue-200";
    return "bg-accent-soft text-accent-deep border-accent/25";
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink">{t("soil.title")}</h1>
          <p className="text-sm text-muted max-w-2xl">{t("soil.subtitle")}</p>
        </div>
        <select
          value={selectedPlotId}
          onChange={(e) => {
            setSelectedPlotId(e.target.value);
            setActivePlotId(e.target.value);
          }}
          className="px-3 py-2 rounded-xl border border-borderline bg-surface text-sm min-h-[44px]"
        >
          {allPlots.map(({ farmName, plot }) => (
            <option key={plot.id} value={plot.id}>
              {farmName} — {plot.name} ({getLocalCropName(plot.crop_id, lang)})
            </option>
          ))}
        </select>
      </div>

      {/* Provenance Split Banner */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card className="space-y-2 border-l-4 border-l-emerald-600">
          <div className="flex items-center justify-between">
            <span className="font-bold text-ink flex items-center gap-2">
              <Bot className="w-5 h-5 text-emerald-700" />
              {t("soil.robot_scope_title")}
            </span>
            <ProvenanceBadge source="measured_by_robot" />
          </div>
          <p className="text-xs text-muted">{t("soil.robot_measured_note")}</p>
          {robotData?.robots?.[0] ? (
            <div className="text-xs bg-canvas rounded-xl p-2.5 border border-borderline/60">
              Paired Robot: <strong>{robotData.robots[0].name}</strong> ({robotData.robots[0].status}) • Telemetry samples:{" "}
              <strong>{robotData.telemetry?.length || 0}</strong>
            </div>
          ) : (
            <div className="text-xs text-muted">No paired robot telemetry yet.</div>
          )}
        </Card>

        <Card className="space-y-2 border-l-4 border-l-blue-600">
          <div className="flex items-center justify-between">
            <span className="font-bold text-ink flex items-center gap-2">
              <ClipboardCheck className="w-5 h-5 text-blue-700" />
              {t("soil.shc_scope_title")}
            </span>
            <ProvenanceBadge source="entered_by_user" />
          </div>
          <p className="text-xs text-muted">
            {t("soil.shc_scope_desc")}
          </p>
          <a
            href="https://soilhealth.dac.gov.in/"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline"
          >
            soilhealth.dac.gov.in <ExternalLink className="w-3.5 h-3.5" />
          </a>
        </Card>
      </div>

      {allPlots.length === 0 ? (
        <EmptyStateIllustration
          icon="soil"
          title="No farm plots mapped yet"
          description="Draw your farm and add a plot on the map before saving Soil Health Card values."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Guided Entry Form */}
          <Card className="lg:col-span-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-lg text-ink flex items-center gap-2">
                <FlaskConical className="w-5 h-5 text-accent" />
                {t("soil.guided_entry_title")}
              </h2>
            </div>

            <div className="rounded-xl bg-canvas border border-borderline p-3 text-xs text-muted">
              {t("soil.guided_entry_hint")}
            </div>

            <form onSubmit={handleSave} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-bold text-muted">{t("soil.sample_date")}</label>
                  <input type="date" value={sampleDate} onChange={(e) => setSampleDate(e.target.value)} className="w-full mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm" />
                </div>
                <div>
                  <label className="text-xs font-bold text-muted">{t("soil.source_label")}</label>
                  <select value={source} onChange={(e) => setSource(e.target.value as any)} className="w-full mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm">
                    <option value="soil_health_card">Govt Soil Health Card</option>
                    <option value="lab">KVK / University Lab</option>
                    <option value="manual">Manual Field Kit</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2.5">
                <div><label className="text-xs font-bold text-muted">pH (3.5–10.5)</label><input required type="number" step="0.1" min="3.5" max="10.5" value={ph} onChange={(e) => setPh(e.target.value)} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm" /></div>
                <div><label className="text-xs font-bold text-muted">EC (dS/m)</label><input required type="number" step="0.05" min="0" max="20" value={ec} onChange={(e) => setEc(e.target.value)} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm" /></div>
                <div><label className="text-xs font-bold text-muted">OC (%)</label><input required type="number" step="0.05" min="0" max="5" value={oc} onChange={(e) => setOc(e.target.value)} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm" /></div>
              </div>

              <div className="grid grid-cols-3 gap-2.5">
                <div><label className="text-xs font-bold text-muted">N (kg/ha)</label><input required type="number" min="0" max="2000" value={nVal} onChange={(e) => setNVal(e.target.value)} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm" /></div>
                <div><label className="text-xs font-bold text-muted">P (kg/ha)</label><input required type="number" min="0" max="500" value={pVal} onChange={(e) => setPVal(e.target.value)} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm" /></div>
                <div><label className="text-xs font-bold text-muted">K (kg/ha)</label><input required type="number" min="0" max="2000" value={kVal} onChange={(e) => setKVal(e.target.value)} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm" /></div>
              </div>

              <div className="grid grid-cols-4 gap-2">
                <div><label className="text-[11px] font-bold text-muted">S (ppm)</label><input type="number" step="0.1" value={sVal} onChange={(e) => setSVal(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-xl border border-borderline bg-canvas text-xs" /></div>
                <div><label className="text-[11px] font-bold text-muted">Zn (ppm)</label><input type="number" step="0.1" value={znVal} onChange={(e) => setZnVal(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-xl border border-borderline bg-canvas text-xs" /></div>
                <div><label className="text-[11px] font-bold text-muted">Fe (ppm)</label><input type="number" step="0.1" value={feVal} onChange={(e) => setFeVal(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-xl border border-borderline bg-canvas text-xs" /></div>
                <div><label className="text-[11px] font-bold text-muted">B (ppm)</label><input type="number" step="0.1" value={bVal} onChange={(e) => setBVal(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-xl border border-borderline bg-canvas text-xs" /></div>
              </div>

              {err && <div className="rounded-xl bg-red-50 border border-status-red/30 p-2.5 text-xs text-red-900">{err}</div>}
              {msg && <div className="rounded-xl bg-accent-soft border border-accent/30 p-2.5 text-xs text-accent-deep flex items-center gap-1.5"><CheckCircle2 className="w-4 h-4" />{msg}</div>}

              <Button type="submit" disabled={saving} className="w-full">
                {saving ? "Saving..." : t("soil.add_test")}
              </Button>
            </form>
          </Card>

          {/* Saved Tests & Official Threshold Reference */}
          <div className="lg:col-span-6 space-y-4">
            <Card className="space-y-3">
              <h2 className="font-bold text-lg text-ink">{t("soil.saved_tests_title")}</h2>
              {tests.length === 0 ? (
                <p className="text-sm text-muted">No Soil Health Card entered yet for this plot.</p>
              ) : (
                <div className="space-y-3">
                  {tests.map((item) => (
                    <div key={item.id} className="rounded-2xl border border-borderline bg-canvas p-3.5 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-bold text-sm text-ink">Test Date: {item.sample_date || "Unknown"}</span>
                        <ProvenanceBadge source="entered_by_user" timestamp={item.sample_date} />
                      </div>
                      {item.warnings?.length > 0 && (
                        <div className="flex items-center gap-1.5 text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-xl px-2.5 py-1.5">
                          <AlertTriangle className="w-4 h-4 text-status-amber shrink-0" />
                          <span>{item.warnings[0]}</span>
                        </div>
                      )}
                      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                        <div className={`px-2.5 py-1.5 rounded-xl border ${chipColor(item.classes?.ph)}`}>
                          pH: <strong>{item.ph}</strong> ({item.classes?.ph})
                        </div>
                        <div className={`px-2.5 py-1.5 rounded-xl border ${chipColor(item.classes?.ec_dsm)}`}>
                          EC: <strong>{item.ec_dsm}</strong> ({item.classes?.ec_dsm})
                        </div>
                        <div className={`px-2.5 py-1.5 rounded-xl border ${chipColor(item.classes?.oc_pct)}`}>
                          OC: <strong>{item.oc_pct}%</strong> ({item.classes?.oc_pct})
                        </div>
                        <div className={`px-2.5 py-1.5 rounded-xl border ${chipColor(item.classes?.n_kg_ha)}`}>
                          N: <strong>{item.n_kg_ha}</strong> ({item.classes?.n_kg_ha})
                        </div>
                        <div className={`px-2.5 py-1.5 rounded-xl border ${chipColor(item.classes?.p_kg_ha)}`}>
                          P: <strong>{item.p_kg_ha}</strong> ({item.classes?.p_kg_ha})
                        </div>
                        <div className={`px-2.5 py-1.5 rounded-xl border ${chipColor(item.classes?.k_kg_ha)}`}>
                          K: <strong>{item.k_kg_ha}</strong> ({item.classes?.k_kg_ha})
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            {ratings?.sources && (
              <Card className="space-y-2 text-xs text-muted">
                <div className="font-bold text-ink">{t("soil.official_sources_title")}</div>
                {ratings.sources.map((s: any, idx: number) => (
                  <div key={idx} className="flex items-center justify-between gap-2">
                    <span>{s.name}</span>
                    <a href={s.url} target="_blank" rel="noreferrer" className="text-accent font-semibold hover:underline inline-flex items-center gap-1">
                      Open <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                ))}
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
