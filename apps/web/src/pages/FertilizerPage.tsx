import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, Calculator, CheckCircle2, Info, Printer } from "lucide-react";
import { useAppPrefs } from "../AppContext";
import { getLocalCropName } from "../lib/cropNames";
import { api, FarmItem, PlotItem } from "../lib/api";
import { Button, Card, EmptyStateIllustration, ProvenanceBadge } from "../components/ui/Primitives";
import { PageSkeleton } from "../components/ui/PageSkeleton";

export function FertilizerPage() {
  const { t } = useTranslation();
  const { activeFarmId, activePlotId, setActivePlotId, lang } = useAppPrefs();
  const [farms, setFarms] = useState<FarmItem[]>([]);
  const [selectedPlotId, setSelectedPlotId] = useState(activePlotId || "");
  const [sourceType, setSourceType] = useState<"animal_waste" | "crop_waste">("animal_waste");
  const [stage, setStage] = useState("basal");
  const [organicSharePct, setOrganicSharePct] = useState(100);
  const [areaOverride, setAreaOverride] = useState("");
  const [areaUnit, setAreaUnit] = useState<"acre" | "hectare" | "guntha">("acre");
  const [plan, setPlan] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadingFarms, setLoadingFarms] = useState(true);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.farms().then((res) => {
      const fs = res.farms || [];
      setFarms(fs);
      const farm = fs.find((f) => f.id === activeFarmId) || fs[0];
      if (!selectedPlotId && farm?.plots?.[0]) {
        setSelectedPlotId(farm.plots[0].id);
        setActivePlotId(farm.plots[0].id);
      }
    }).catch(() => {}).finally(() => setLoadingFarms(false));
  }, []);

  useEffect(() => {
    if (!selectedPlotId) return;
    api.fertilizerPlans(selectedPlotId).then((res) => {
      const list = res.plans || [];
      setHistory(list);
      setPlan(list[0] || null);
    }).catch(() => {});
  }, [selectedPlotId]);

  const allPlots: { farmName: string; plot: PlotItem }[] = farms.flatMap((f) =>
    (f.plots || []).map((p) => ({ farmName: f.name, plot: p }))
  );

  if (loadingFarms) return <PageSkeleton kind="fertilizer" />;

  const calculate = async () => {
    if (!selectedPlotId) return;
    setLoading(true);
    setErr("");
    try {
      const res = await api.calculateFertilizerPlan(selectedPlotId, {
        source_type: sourceType,
        stage,
        organic_share_pct: organicSharePct,
        area_override: areaOverride ? Number(areaOverride) : null,
        area_unit: areaUnit,
        language: lang,
      });
      setPlan(res);
      const h = await api.fertilizerPlans(selectedPlotId);
      setHistory(h.plans || []);
    } catch (ex: any) {
      setErr(ex.message || "Failed to calculate plan");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink flex items-center gap-2">
            <Calculator className="w-6 h-6 text-accent" />
            {t("fertilizer.title")}
          </h1>
          <p className="text-sm text-muted">{t("fertilizer.subtitle")}</p>
        </div>
        <Button variant="secondary" onClick={() => window.print()} className="no-print text-sm">
          <Printer className="w-4 h-4" />
          {t("fertilizer.print_plan")}
        </Button>
      </div>

      {allPlots.length === 0 ? (
        <EmptyStateIllustration
          title="No farm plots available"
          description="Draw your farm on the map and assign a crop first so we can compute exact kg/ha & bag requirements."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Controls */}
          <Card className="lg:col-span-4 space-y-4 no-print">
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("fertilizer.select_plot")}</label>
              <select
                value={selectedPlotId}
                onChange={(e) => {
                  setSelectedPlotId(e.target.value);
                  setActivePlotId(e.target.value);
                }}
                className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas text-sm"
              >
                {allPlots.map(({ farmName, plot }) => (
                  <option key={plot.id} value={plot.id}>
                    {farmName} — {plot.name} ({getLocalCropName(plot.crop_id, lang)}, {plot.area_conversions?.acres ?? ""} {t("map.acres")})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("fertilizer.source_type")}</label>
              <div className="grid grid-cols-1 gap-2 mt-1">
                <button
                  type="button"
                  onClick={() => setSourceType("animal_waste")}
                  className={`p-3 rounded-xl border text-left text-xs font-bold ${
                    sourceType === "animal_waste" ? "border-accent bg-accent-soft text-accent-deep" : "border-borderline bg-canvas"
                  }`}
                >
                  {t("fertilizer.animal_waste")}
                </button>
                <button
                  type="button"
                  onClick={() => setSourceType("crop_waste")}
                  className={`p-3 rounded-xl border text-left text-xs font-bold ${
                    sourceType === "crop_waste" ? "border-accent bg-accent-soft text-accent-deep" : "border-borderline bg-canvas"
                  }`}
                >
                  {t("fertilizer.crop_waste")}
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("fertilizer.stage")}</label>
                <select value={stage} onChange={(e) => setStage(e.target.value)} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-xs">
                  <option value="basal">Basal / Before Sowing</option>
                  <option value="vegetative">Vegetative</option>
                  <option value="flowering">Flowering</option>
                  <option value="fruiting">Fruiting / Grain Fill</option>
                </select>
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("fertilizer.share")}</label>
                <select value={organicSharePct} onChange={(e) => setOrganicSharePct(Number(e.target.value))} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-xs">
                  <option value={100}>100% Organic</option>
                  <option value={75}>75% Integrated</option>
                  <option value={50}>50% Integrated</option>
                  <option value={25}>25% Starter</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-[11px] font-bold uppercase text-muted">Area Override (opt)</label>
                <input type="number" step="0.1" value={areaOverride} onChange={(e) => setAreaOverride(e.target.value)} placeholder="Auto from map" className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-xs" />
              </div>
              <div>
                <label className="text-[11px] font-bold uppercase text-muted">Unit</label>
                <select value={areaUnit} onChange={(e) => setAreaUnit(e.target.value as any)} className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-xs">
                  <option value="acre">{t("map.acres")}</option>
                  <option value="hectare">{t("map.hectares")}</option>
                  <option value="guntha">{t("map.guntha")}</option>
                </select>
              </div>
            </div>

            {err && <div className="rounded-xl bg-red-50 border border-status-red/30 p-2.5 text-xs text-red-900">{err}</div>}

            <Button onClick={calculate} disabled={loading} className="w-full">
              {loading ? "Calculating..." : t("fertilizer.calculate")}
            </Button>
          </Card>

          {/* Plan Results */}
          <div className="lg:col-span-8 min-w-0 space-y-4">
            {plan ? (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <Card className="border-t-[3px] border-t-accent">
                    <div className="text-[11px] font-bold uppercase text-muted">{t("fertilizer.total_cost")}</div>
                    <div className="text-2xl font-bold text-ink mt-1">{plan.totals?.cost_formatted}</div>
                    <div className="text-xs text-muted mt-1">{plan.area?.hectares} ha ({plan.crop_id})</div>
                  </Card>
                  <Card className="border-t-[3px] border-t-status-blue">
                    <div className="text-[11px] font-bold uppercase text-muted">{t("fertilizer.total_bags")}</div>
                    <div className="text-2xl font-bold text-ink mt-1">{plan.totals?.bags} bags</div>
                    <div className="text-xs text-muted mt-1">{plan.totals?.kg} kg total</div>
                  </Card>
                  <Card className="border-t-[3px] border-t-status-amber">
                    <div className="text-[11px] font-bold uppercase text-muted">Calculation Basis</div>
                    <div className="mt-1"><ProvenanceBadge source="computed" /></div>
                    <div className="text-xs text-muted mt-1">Organic share: {plan.organic_share_pct}%</div>
                  </Card>
                </div>

                {/* Warnings */}
                {(plan.warnings || []).length > 0 && (
                  <Card className="bg-amber-50 border-amber-300 space-y-1.5">
                    <div className="font-bold text-sm text-amber-900 flex items-center gap-1.5">
                      <AlertTriangle className="w-4 h-4 text-status-amber" />
                      {t("fertilizer.safety_warnings")}
                    </div>
                    <ul className="list-disc pl-5 text-xs text-amber-900 space-y-1">
                      {plan.warnings.map((w: any, i: number) => (
                        <li key={i} className="break-words">{typeof w === "string" ? w : w.message}</li>
                      ))}
                    </ul>
                  </Card>
                )}

                {/* Product Allocation Table */}
                <Card className="space-y-3 overflow-x-auto max-w-full">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <h2 className="font-bold text-ink">{t("fertilizer.recommended_bags")}</h2>
                    <span className="text-xs text-muted">Rounded up to whole bags</span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-left border-collapse min-w-[460px]">
                      <thead>
                        <tr className="border-b border-borderline text-muted uppercase">
                          <th className="py-2 pr-2">Product</th>
                          <th className="py-2 px-2">Rate (kg/ha)</th>
                          <th className="py-2 px-2">Bags</th>
                          <th className="py-2 px-2">Cost</th>
                          <th className="py-2 pl-2">Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(plan.products || []).map((p: any) => (
                          <tr key={p.product_id} className="border-b border-borderline/60">
                            <td className="py-2.5 pr-2 font-semibold text-ink">
                              {p.name}
                              <div className="text-[11px] font-normal text-muted">Price updated: {p.price_updated_at || "N/A"}</div>
                            </td>
                            <td className="py-2.5 px-2">{p.rate_kg_ha}</td>
                            <td className="py-2.5 px-2 font-bold">{p.bags} x {p.bag_kg} kg ({p.kg_for_plot} kg)</td>
                            <td className="py-2.5 px-2 font-bold">{p.cost_formatted}</td>
                            <td className="py-2.5 pl-2"><ProvenanceBadge source={p.status} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>

                {/* Nutrient Balance */}
                <Card className="space-y-3">
                  <h2 className="font-bold text-ink">{t("fertilizer.balance_table")}</h2>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                    {["N", "P2O5", "K2O"].map((nut) => {
                      const b = plan.nutrient_balance?.[nut] || {};
                      const diff = b.gap_or_surplus_kg_ha ?? 0;
                      return (
                        <div key={nut} className="rounded-xl bg-canvas border border-borderline p-3 space-y-1">
                          <div className="font-bold text-sm text-ink">{nut}</div>
                          <div>Target: <strong>{b.target_kg_ha}</strong> kg/ha</div>
                          <div>Supplied: <strong>{b.supplied_kg_ha}</strong> kg/ha</div>
                          <div className={diff < 0 ? "text-status-amber font-bold" : "text-accent font-bold"}>
                            {diff < 0 ? `Gap: ${Math.abs(diff)}` : `Surplus: ${diff}`} kg/ha
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </Card>

                {/* How We Calculated */}
                <Card className="space-y-2 text-xs min-w-0">
                  <div className="font-bold text-ink flex items-center gap-1.5">
                    <Info className="w-4 h-4 text-status-blue shrink-0" />
                    {t("fertilizer.how_calculated")}
                  </div>
                  <div className="flex flex-wrap gap-2 text-muted break-words">
                    <span>
                      Target Source: <strong className="text-ink">{plan.how_we_calculated?.crop_target_source_name}</strong>
                    </span>
                    {plan.how_we_calculated?.first_season_availability && (
                      <span>
                        • First-Season Availability ({plan.how_we_calculated.first_season_availability.status}): N{" "}
                        <strong>{Math.round((plan.how_we_calculated.first_season_availability.n ?? 0) * 100)}%</strong>, P{" "}
                        <strong>{Math.round((plan.how_we_calculated.first_season_availability.p ?? 0) * 100)}%</strong>, K{" "}
                        <strong>{Math.round((plan.how_we_calculated.first_season_availability.k ?? 0) * 100)}%</strong>
                      </span>
                    )}
                    {plan.how_we_calculated?.stage_split_pct && (
                      <span>
                        • Stage Split: N <strong>{plan.how_we_calculated.stage_split_pct.N}%</strong>, P{" "}
                        <strong>{plan.how_we_calculated.stage_split_pct.P2O5}%</strong>, K{" "}
                        <strong>{plan.how_we_calculated.stage_split_pct.K2O}%</strong>
                      </span>
                    )}
                  </div>
                  <p className="text-muted break-words">{plan.safety_and_application_notes}</p>
                </Card>
              </>
            ) : (
              <Card className="text-center py-10 text-sm text-muted">
                Select organic source type and growth stage, then click <strong>{t("fertilizer.calculate")}</strong>.
                {history.length > 0 && (
                  <div className="mt-4 text-xs text-accent font-semibold">
                    <CheckCircle2 className="w-4 h-4 inline mr-1" />
                    {history.length} saved plan(s) stored for this plot.
                  </div>
                )}
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
