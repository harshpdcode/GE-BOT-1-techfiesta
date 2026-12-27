import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Calculator, FlaskConical, LocateFixed, MapPin, Plus, Sprout, SquarePen } from "lucide-react";
import { api, CropItem, FarmItem, PlotCellItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { getLocalCropName } from "../lib/cropNames";
import { Button, Card, EmptyStateIllustration } from "../components/ui/Primitives";
import { FarmMapEditor } from "../components/map/FarmMapEditor";
import { PageSkeleton } from "../components/ui/PageSkeleton";

export function FieldsPage() {
  const { t } = useTranslation();
  const { lang, activeFarmId, setActiveFarmId, setActivePlotId } = useAppPrefs();
  const [farms, setFarms] = useState<FarmItem[]>([]);
  const [crops, setCrops] = useState<CropItem[]>([]);
  const [cells, setCells] = useState<PlotCellItem[]>([]);
  const [showNewFarm, setShowNewFarm] = useState(false);
  const [plotDrawingEnabled, setPlotDrawingEnabled] = useState(false);
  const [showBoundaryPlotForm, setShowBoundaryPlotForm] = useState(false);
  const [boundaryPlotName, setBoundaryPlotName] = useState("Main field");
  const [boundaryPlotCrop, setBoundaryPlotCrop] = useState("tomato");
  const [boundaryPlotSowing, setBoundaryPlotSowing] = useState("");
  const [savingBoundaryPlot, setSavingBoundaryPlot] = useState(false);

  const [lgdTree, setLgdTree] = useState<any[]>([]);
  const [newName, setNewName] = useState("");
  const [newState, setNewState] = useState("Maharashtra");
  const [newDistrict, setNewDistrict] = useState("Pune");
  const [newTaluka, setNewTaluka] = useState("Junnar");
  const [newVillage, setNewVillage] = useState("Narayangaon");
  const [customCoords, setCustomCoords] = useState<[number, number] | null>(null);
  const [msg, setMsg] = useState("");
  const [loadingFarms, setLoadingFarms] = useState(true);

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
    } finally {
      setLoadingFarms(false);
    }
  };

  useEffect(() => {
    api.crops(lang).then((r) => setCrops(r.crops || [])).catch(() => {});
    api.onboardingLgd().then((r) => setLgdTree(r.states || [])).catch(() => {});
    loadFarms();
  }, [lang]);

  useEffect(() => {
    setPlotDrawingEnabled(false);
    setShowBoundaryPlotForm(false);
  }, [activeFarmId]);

  // Cascading LGD lists for new farm location form
  const stateObj = lgdTree.find((s) => s.name === newState) || lgdTree[0];
  const distList = stateObj?.districts || [];
  const distObj = distList.find((d: any) => d.name === newDistrict) || distList[0];
  const talukaList = distObj?.talukas || [];
  const talukaObj = talukaList.find((tk: any) => tk.name === newTaluka) || talukaList[0];
  const villageList = talukaObj?.villages || [];
  const villageObj = villageList.find((v: any) => v.name === newVillage) || villageList[0];

  const activeFarm = farms.find((f) => f.id === activeFarmId) || farms[0] || null;

  if (loadingFarms) return <PageSkeleton kind="fields" />;

  const createWholeBoundaryPlot = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeFarm?.boundary_geojson || !boundaryPlotName.trim()) return;
    setSavingBoundaryPlot(true);
    try {
      await api.createPlot(activeFarm.id, {
        name: boundaryPlotName.trim(),
        crop_id: boundaryPlotCrop,
        sowing_date: boundaryPlotSowing || null,
        geometry_geojson: activeFarm.boundary_geojson,
      });
      setMsg(`Plot “${boundaryPlotName.trim()}” created from the saved farm boundary.`);
      setShowBoundaryPlotForm(false);
      setPlotDrawingEnabled(false);
      await loadFarms();
    } catch (error: any) {
      setMsg(error.message || "Could not create a plot from the farm boundary.");
    } finally {
      setSavingBoundaryPlot(false);
    }
  };

  const useGpsForNewFarm = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setCustomCoords([pos.coords.latitude, pos.coords.longitude]);
    });
  };

  const createNewFarm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    const lat = customCoords?.[0] ?? villageObj?.lat;
    const lon = customCoords?.[1] ?? villageObj?.lon;
    // IMPORTANT: Do NOT send any fake defaultBoundary here!
    // The farm starts at the farmer's location with boundary_geojson = null
    // until they draw the lines/points themselves on the satellite map.
    const res = await api.createFarm({
      name: newName.trim(),
      state: stateObj?.name || newState,
      district: distObj?.name || newDistrict,
      taluka: talukaObj?.name || newTaluka,
      village: villageObj?.name || newVillage,
      centroid_lat: lat,
      centroid_lon: lon,
      boundary_geojson: null,
    });
    setNewName("");
    setCustomCoords(null);
    setShowNewFarm(false);
    setActiveFarmId(res.id);
    setMsg(
      "Location saved! No boundary frame created yet — tap 'Point-by-Point Shape' (or 'Quick Rectangle') on the map below to draw your field corners and save."
    );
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
          <p className="text-sm text-muted">{t("fields.subtitle")}</p>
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
                  {f.name} ({f.boundary_geojson ? `${f.area_conversions?.acres ?? 0} ${t("map.acres")}` : "No boundary drawn"})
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
        <Card className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-sm font-bold text-ink">Step 1: Enter Farm Name &amp; Location (Map will open here so you can draw lines)</div>
            <Button variant="secondary" onClick={useGpsForNewFarm} className="text-xs py-1.5 min-h-[36px]">
              <LocateFixed className="w-4 h-4 text-accent" />
              {customCoords ? `GPS Set (${customCoords[0].toFixed(4)}, ${customCoords[1].toFixed(4)})` : t("onboarding.use_gps")}
            </Button>
          </div>
          <form onSubmit={createNewFarm} className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 items-end">
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.farm_name")}</label>
              <input
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. North Field"
                className="w-full mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm"
              />
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.state")}</label>
              <select
                value={stateObj?.name || newState}
                onChange={(e) => {
                  const sName = e.target.value;
                  setNewState(sName);
                  const st = lgdTree.find((x) => x.name === sName);
                  if (st?.districts?.[0]) {
                    setNewDistrict(st.districts[0].name);
                    if (st.districts[0].talukas?.[0]) {
                      setNewTaluka(st.districts[0].talukas[0].name);
                      if (st.districts[0].talukas[0].villages?.[0]) {
                        setNewVillage(st.districts[0].talukas[0].villages[0].name);
                      }
                    }
                  }
                }}
                className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm"
              >
                {lgdTree.map((s) => (
                  <option key={s.name} value={s.name}>
                    {s.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.district")}</label>
              <select
                value={distObj?.name || newDistrict}
                onChange={(e) => {
                  const dName = e.target.value;
                  setNewDistrict(dName);
                  const dt = distList.find((x: any) => x.name === dName);
                  if (dt?.talukas?.[0]) {
                    setNewTaluka(dt.talukas[0].name);
                    if (dt.talukas[0].villages?.[0]) {
                      setNewVillage(dt.talukas[0].villages[0].name);
                    }
                  }
                }}
                className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm"
              >
                {distList.map((d: any) => (
                  <option key={d.name} value={d.name}>
                    {d.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.taluka")}</label>
              <select
                value={talukaObj?.name || newTaluka}
                onChange={(e) => {
                  const tkName = e.target.value;
                  setNewTaluka(tkName);
                  const tk = talukaList.find((x: any) => x.name === tkName);
                  if (tk?.villages?.[0]) setNewVillage(tk.villages[0].name);
                }}
                className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm"
              >
                {talukaList.map((tk: any) => (
                  <option key={tk.name} value={tk.name}>
                    {tk.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.village")}</label>
              <select
                value={villageObj?.name || newVillage}
                onChange={(e) => setNewVillage(e.target.value)}
                className="w-full mt-1 px-2.5 py-2 rounded-xl border border-borderline bg-canvas text-sm"
              >
                {villageList.map((v: any) => (
                  <option key={v.name} value={v.name}>
                    {v.name}
                  </option>
                ))}
              </select>
            </div>
            <Button type="submit">Open Map at Location</Button>
          </form>
        </Card>
      )}

      {!activeFarm ? (
        <EmptyStateIllustration
          title="No farm created yet"
          description="Click New Farm above, pick your village/location, and draw your farm lines directly on the satellite map."
          action={<Button onClick={() => setShowNewFarm(true)}>Enter Farm Location</Button>}
        />
      ) : (
        <>
          {!activeFarm.boundary_geojson && (
            <div className="rounded-xl bg-amber-50 border border-amber-300 px-4 py-2.5 text-xs text-amber-950 font-semibold">
              No boundary frame drawn for <strong>{activeFarm.name}</strong> ({activeFarm.village || activeFarm.district}) yet. Use{" "}
              <strong>{t("map.draw_points")}</strong> below to mark each corner of your field and click <strong>{t("map.save_boundary")}</strong>.
            </div>
          )}

          {activeFarm.boundary_geojson && (activeFarm.plots || []).length === 0 && <Card className="space-y-4 border-accent/25 bg-gradient-to-br from-surface to-accent/5">
            <div><h2 className="text-lg font-bold">Farm boundary saved</h2><p className="mt-1 text-sm text-muted">The bright outline on the map is your farm boundary. Choose how to create the first plot.</p></div>
            <div className="flex flex-wrap gap-3"><Button onClick={() => { setPlotDrawingEnabled(false); setShowBoundaryPlotForm(v => !v); }}><MapPin className="h-4 w-4"/>Use boundary as one plot</Button><Button variant="secondary" onClick={() => { setShowBoundaryPlotForm(false); setPlotDrawingEnabled(true); }}><SquarePen className="h-4 w-4"/>Draw plots inside boundary</Button></div>
            {showBoundaryPlotForm && <form onSubmit={createWholeBoundaryPlot} className="grid gap-3 rounded-2xl border border-borderline bg-surface p-4 sm:grid-cols-3"><label className="text-xs font-bold">Plot name<input required value={boundaryPlotName} onChange={e=>setBoundaryPlotName(e.target.value)} className="mt-1 w-full rounded-xl border border-borderline bg-canvas px-3 py-2 text-sm"/></label><label className="text-xs font-bold">Crop<select required value={boundaryPlotCrop} onChange={e=>setBoundaryPlotCrop(e.target.value)} className="mt-1 w-full rounded-xl border border-borderline bg-canvas px-3 py-2 text-sm">{crops.map(c=><option key={c.crop_id} value={c.crop_id}>{getLocalCropName(c.crop_id,lang)||c.display_name}</option>)}</select></label><label className="text-xs font-bold">Sowing date (optional)<input type="date" value={boundaryPlotSowing} onChange={e=>setBoundaryPlotSowing(e.target.value)} className="mt-1 w-full rounded-xl border border-borderline bg-canvas px-3 py-2 text-sm"/></label><div className="sm:col-span-3"><Button type="submit" disabled={savingBoundaryPlot}>{savingBoundaryPlot?"Saving…":"Create plot from boundary"}</Button></div></form>}
          </Card>}

          {activeFarm.boundary_geojson && (activeFarm.plots || []).length > 0 && <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-borderline bg-surface p-4"><div><h2 className="font-bold">Farm fields</h2><p className="text-sm text-muted">Draw another plot inside the highlighted boundary.</p></div><Button variant="secondary" onClick={()=>setPlotDrawingEnabled(v=>!v)}><SquarePen className="h-4 w-4"/>{plotDrawingEnabled?"Stop drawing plots":"Draw another plot"}</Button></div>}

          <Card>
            <FarmMapEditor
              mode="draw"
              draftKey={`gebot_map_draft_${activeFarm.id}`}
              boundaryDrawingEnabled={!activeFarm.boundary_geojson}
              plotDrawingEnabled={Boolean(activeFarm.boundary_geojson && (plotDrawingEnabled || (activeFarm.plots || []).length > 0))}
              farm={activeFarm}
              onCoordinatesChange={async (lat, lon) => {
                await api.updateFarm(activeFarm.id, {
                  name: activeFarm.name, state: activeFarm.state, district: activeFarm.district,
                  taluka: activeFarm.taluka, village: activeFarm.village, land_type: activeFarm.land_type,
                  water_source: activeFarm.water_source, irrigation_method: activeFarm.irrigation_method,
                  soil_type: activeFarm.soil_type, practice: activeFarm.practice,
                  centroid_lat: lat, centroid_lon: lon,
                });
                setMsg("Farm coordinates saved. The map will reopen at this location.");
                await loadFarms();
              }}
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
                setMsg("Farm boundary saved from your drawn lines and area computed server-side.");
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
              onSplitPlot={async (plotId, rows, cols, lineGeojson) => {
                await api.splitPlot(plotId, lineGeojson ? { mode: "line", line_coords: lineGeojson.coordinates } : { mode: "grid", rows, cols });
                setMsg(lineGeojson ? "Plot cut along your drawn line." : `Plot split into ${rows * cols} equal parts.`);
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
