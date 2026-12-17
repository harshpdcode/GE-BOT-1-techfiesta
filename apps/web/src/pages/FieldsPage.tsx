import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Calculator, FlaskConical, MapPin, Plus, Sprout } from "lucide-react";
import { api, CropItem, FarmItem, PlotCellItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { getLocalCropName } from "../lib/cropNames";
import { Button, Card, EmptyStateIllustration } from "../components/ui/Primitives";
import { FarmMapEditor } from "../components/map/FarmMapEditor";

export function FieldsPage() {
  const { t } = useTranslation();
  const { lang, activeFarmId, setActiveFarmId, setActivePlotId } = useAppPrefs();
  const [farms, setFarms] = useState<FarmItem[]>([]);
  const [crops, setCrops] = useState<CropItem[]>([]);
  const [cells, setCells] = useState<PlotCellItem[]>([]);
  const [showNewFarm, setShowNewFarm] = useState(false);
  const [newName, setNewName] = useState("");
  const [newState, setNewState] = useState("Maharashtra");
  const [newDistrict, setNewDistrict] = useState("Pune");
  const [msg, setMsg] = useState("");

  const loadFarms = async () => {
    try {
      const res = await api.farms();
      const fs = res.farms || [];
      setFarms(fs);
      const selected = fs.find((f) => f.id === activeFarmId) || fs[0];
      if (selected) {
        setActiveFarmId(selected.id);
        if (selected.plots?.[0]) {
          const c = await api.plotCells(selected.plots[0].id).catch(() => null);
          if (c?.cells) setCells(c.cells);
        } else {
          setCells([]);
        }
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    api.crops(lang).then((r) => setCrops(r.crops || [])).catch(() => {});
    loadFarms();
  }, [lang]);

  const activeFarm = farms.find((f) => f.id === activeFarmId) || farms[0] || null;

  const createNewFarm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    const defaultBoundary = {
      type: "Polygon",
      coordinates: [[[73.855, 18.52], [73.857, 18.52], [73.857, 18.522], [73.855, 18.522], [73.855, 18.52]]],
    };
    const res = await api.createFarm({
      name: newName.trim(),
      state: newState,
      district: newDistrict,
      boundary_geojson: defaultBoundary,
    });
    setNewName("");
    setShowNewFarm(false);
    setActiveFarmId(res.id);
    setMsg("Farm created! Now draw its exact boundary on the satellite map.");
    await loadFarms();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink flex items-center gap-2">
            <MapPin className="w-6 h-6 text-accent" />
            {t("nav.fields")}
          </h1>
          <p className="text-sm text-muted">
            {t("fields.subtitle")}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {farms.length > 0 && (
            <select
              value={activeFarm?.id || ""}
              onChange={(e) => setActiveFarmId(e.target.value)}
              className="px-3 py-2 rounded-xl border border-borderline bg-surface text-sm font-bold min-h-[44px]"
            >
              {farms.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} ({f.area_conversions?.acres ?? 0} {t("map.acres")})
                </option>
              ))}
            </select>
          )}
          <Button variant="secondary" onClick={() => setShowNewFarm(!showNewFarm)}>
            <Plus className="w-4 h-4" />
            {t("fields.new_farm")}
          </Button>
        </div>
      </div>

      {msg && (
        <div className="rounded-xl bg-accent-soft border border-accent/30 px-3.5 py-2 text-xs font-semibold text-accent-deep">
          {msg}
        </div>
      )}

      {showNewFarm && (
        <Card>
          <form onSubmit={createNewFarm} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
            <div>
              <label className="text-xs font-bold uppercase text-muted">Farm Name</label>
              <input required value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="e.g. East Orchard" className="w-full mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm" />
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">State</label>
              <select value={newState} onChange={(e) => setNewState(e.target.value)} className="w-full mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm">
                <option value="Maharashtra">Maharashtra</option>
                <option value="Gujarat">Gujarat</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">District</label>
              <input value={newDistrict} onChange={(e) => setNewDistrict(e.target.value)} className="w-full mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm" />
            </div>
            <Button type="submit">Create Farm</Button>
          </form>
        </Card>
      )}

      {!activeFarm ? (
        <EmptyStateIllustration
          title="No farm created yet"
          description="Click New Farm above or complete onboarding to draw your boundary and divide plots."
          action={<Button onClick={() => setShowNewFarm(true)}>Create First Farm</Button>}
        />
      ) : (
        <>
          <Card>
            <FarmMapEditor
              mode="draw"
              farm={activeFarm}
              plots={activeFarm.plots || []}
              cells={cells}
              crops={crops}
              onSaveBoundary={async (gj) => {
                await api.updateFarm(activeFarm.id, {
                  name: activeFarm.name,
                  state: activeFarm.state,
                  district: activeFarm.district,
                  taluka: activeFarm.taluka,
                  village: activeFarm.village,
                  land_type: activeFarm.land_type,
                  water_source: activeFarm.water_source,
                  irrigation_method: activeFarm.irrigation_method,
                  soil_type: activeFarm.soil_type,
                  practice: activeFarm.practice,
                  boundary_geojson: gj,
                });
                setMsg("Farm boundary updated and area recomputed server-side.");
                await loadFarms();
              }}
              onCreatePlot={async (gj, cropId, name, sowingDate) => {
                await api.createPlot(activeFarm.id, {
                  name,
                  crop_id: cropId,
                  sowing_date: sowingDate || null,
                  geometry_geojson: gj,
                });
                setMsg(`Plot "${name}" saved and health grid generated.`);
                await loadFarms();
              }}
              onUpdatePlot={async (plotId, payload) => {
                await api.updatePlot(plotId, payload);
                setMsg("Plot updated.");
                await loadFarms();
              }}
              onSplitPlot={async (plotId, rows, cols) => {
                await api.splitPlot(plotId, { rows, cols });
                setMsg(`Plot split into ${rows * cols} equal parts.`);
                await loadFarms();
              }}
              onDeletePlot={async (plotId) => {
                await api.deletePlot(plotId);
                setMsg("Plot deleted.");
                await loadFarms();
              }}
              heightClass="h-[440px]"
            />
          </Card>

          {/* Plots List */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(activeFarm.plots || []).map((p) => (
              <Card key={p.id} className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-xs font-bold uppercase text-accent">{getLocalCropName(p.crop_id, lang)}</div>
                    <h3 className="text-lg font-bold text-ink">{p.name}</h3>
                    <div className="text-xs text-muted">
                      {p.area_conversions?.acres ?? 0} {t("map.acres")} • {p.area_conversions?.guntha ?? 0} {t("map.guntha")} •{" "}
                      {t(`scan.stages.${p.stage}`, { defaultValue: p.stage })}
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 text-xs">
                  <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
                    {t("fields.plots_green")}: {p.cell_summary?.green ?? 0}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                    {t("fields.plots_watch")}: {p.cell_summary?.yellow ?? 0}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-red-50 text-red-800 border border-red-200">
                    {t("fields.plots_risk")}: {p.cell_summary?.red ?? 0}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                    {t("fields.plots_grey")}: {p.cell_summary?.grey ?? 0}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2 pt-2 border-t border-borderline text-xs">
                  <Link
                    to="/soil"
                    onClick={() => setActivePlotId(p.id)}
                    className="inline-flex items-center gap-1 font-bold text-accent hover:underline"
                  >
                    <FlaskConical className="w-3.5 h-3.5" /> {t("nav.soil")}
                  </Link>
                  <Link
                    to="/rotation"
                    onClick={() => setActivePlotId(p.id)}
                    className="inline-flex items-center gap-1 font-bold text-accent hover:underline"
                  >
                    <Sprout className="w-3.5 h-3.5" /> {t("nav.rotation")}
                  </Link>
                  <Link
                    to="/fertilizer"
                    onClick={() => setActivePlotId(p.id)}
                    className="inline-flex items-center gap-1 font-bold text-accent hover:underline"
                  >
                    <Calculator className="w-3.5 h-3.5" /> {t("nav.fertilizer")}
                  </Link>
                </div>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
