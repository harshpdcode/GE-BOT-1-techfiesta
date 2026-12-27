import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { Activity, AlertTriangle, Camera, Clock, Download, Layers, Printer, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { api, AlertItem, FieldItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { Button, Card, MetricTile, StatusPill } from "../components/ui/Primitives";
import { PageSkeleton } from "../components/ui/PageSkeleton";

const LEVEL_COLORS: Record<string, string> = {
  low: "#2F7D5B",
  watch: "#D98E04",
  high: "#C8453B",
  severe: "#8F1D17",
};

export function DashboardPage() {
  const { includeSimulated, setIncludeSimulated } = useAppPrefs();
  const [fields, setFields] = useState<FieldItem[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [robots, setRobots] = useState<any[]>([]);
  const [pendingCases, setPendingCases] = useState<any[]>([]);
  const [kpis, setKpis] = useState<any>({});
  const [cropFilter, setCropFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");
  const [blockFilter, setBlockFilter] = useState("");
  const [mapLayerMode, setMapLayerMode] = useState<"satellite" | "street">("satellite");
  const [users, setUsers] = useState<any[]>([]);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [selectedUserDetail, setSelectedUserDetail] = useState<any>(null);
  const [userProfileDraft, setUserProfileDraft] = useState({ name: "", email: "" });
  const [savingUserProfile, setSavingUserProfile] = useState(false);
  const [manualPassword, setManualPassword] = useState("");
  const [manualPasswordConfirm, setManualPasswordConfirm] = useState("");
  const [savingManualPassword, setSavingManualPassword] = useState(false);
  const [profileNotice, setProfileNotice] = useState("");
  const [passwordNotice, setPasswordNotice] = useState("");
  const [loadingRegional, setLoadingRegional] = useState(true);
  const [regionalError, setRegionalError] = useState("");

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const overlayLayerRef = useRef<L.FeatureGroup | null>(null);

  const loadData = () => {
    setLoadingRegional(true);
    setRegionalError("");
    api.adminRegionalMapForUser(selectedUserId || undefined).then((r) => {
      const plotFields = (r.plots || []).filter((p: any) => p.lat != null && p.lon != null && (includeSimulated || !p.simulated)).map((p: any) => ({
        id: p.id, name: `${p.farm_name} · ${p.name}`, crop_id: p.crop_id || "unknown", stage: "unknown", state: "India", district: p.district || "", village_or_block: p.district || "", lat: p.lat, lon: p.lon,
        geometry_geojson: p.geometry_geojson, simulated: Boolean(p.simulated), risk_level: p.cells?.red ? "high" : p.cells?.yellow ? "watch" : "low", active_alert_count: p.cells?.red || 0,
      }));
      for (const f of r.fields || []) {
        if (!includeSimulated && f.simulated) continue;
        plotFields.push({ id: f.id, name: `${f.village_or_block || f.district} · ${f.name}`, crop_id: f.crop_id || "unknown", stage: f.stage || "unknown", state: f.state || "India", district: f.district || "", village_or_block: f.village_or_block || f.district || "", lat: f.lat, lon: f.lon, geometry_geojson: f.polygon_geojson, simulated: Boolean(f.simulated), risk_level: f.risk_level || "low", active_alert_count: 0 } as FieldItem);
      }
      if (plotFields.length === 0) {
        for (const farm of r.farms || []) {
          if (farm.boundary_geojson && (includeSimulated || !farm.simulated)) plotFields.push({ id: farm.id, name: farm.name, crop_id: "unknown", stage: "unknown", state: "India", district: farm.district || "", village_or_block: farm.district || "", lat: farm.lat, lon: farm.lon, geometry_geojson: farm.boundary_geojson, simulated: Boolean(farm.simulated), risk_level: "low", active_alert_count: 0 } as FieldItem);
        }
      }
      setFields(plotFields);
      const scanAlerts = (r.scans || []).filter((s: any) => s.lat != null && s.lon != null && (includeSimulated || !s.simulated)).map((s: any) => ({ id: s.id, field_id: s.plot_id, field_name: (r.plots || []).find((p: any) => p.id === s.plot_id)?.name || "Mapped plot", district: (r.farms || []).find((f: any) => f.id === s.farm_id)?.district || "", crop_id: s.crop_id || "unknown", threat_id: s.threat_id || "", level: s.state === "likely" ? "high" : "watch", title: s.threat_id || s.state || "Recent scan", reasons: [], status: s.state || "unknown", is_outbreak_alert: false, simulated: Boolean(s.simulated), created_at: s.created_at, lat: s.lat, lon: s.lon }));
      setAlerts(scanAlerts as AlertItem[]);
      setRobots((r.robots || []).filter((robot: any) => robot.lat != null && robot.lon != null && (includeSimulated || !robot.simulated)));
      setPendingCases(r.pending_cases || []);
      setKpis({ farms: r.farms?.filter((f: any) => includeSimulated || !f.simulated).length || 0, plots: plotFields.length, scans: scanAlerts.length, robots: r.robots?.length || 0, cases: r.pending_cases?.length || 0 });
    }).catch((e: any) => {
      setRegionalError(e?.message || "The regional map data could not be loaded.");
    }).finally(() => setLoadingRegional(false));
  };

  useEffect(() => {
    loadData();
    const onRef = () => loadData();
    window.addEventListener("gebot-refresh", onRef);
    return () => window.removeEventListener("gebot-refresh", onRef);
  }, [includeSimulated, cropFilter, levelFilter, blockFilter, selectedUserId]);

  useEffect(() => { api.adminUsers().then((r) => setUsers(r.users || [])).catch(() => setUsers([])); }, []);
  useEffect(() => {
    if (!selectedUserId) { setSelectedUserDetail(null); return; }
    api.adminUserDetail(selectedUserId).then((detail) => {
      setSelectedUserDetail(detail);
      setUserProfileDraft({ name: detail.user?.name || "", email: detail.user?.email || "" });
      setManualPassword("");
      setManualPasswordConfirm("");
      setProfileNotice("");
      setPasswordNotice("");
    }).catch(() => setSelectedUserDetail(null));
  }, [selectedUserId]);

  const saveSelectedUserProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedUserDetail?.user?.id) return;
    setSavingUserProfile(true);
    setProfileNotice("");
    try {
      const result = await api.adminUpdateUser(selectedUserDetail.user.id, {
        name: userProfileDraft.name.trim(),
        email: userProfileDraft.email.trim() || null,
      });
      setSelectedUserDetail((current: any) => current ? { ...current, user: result.user } : current);
      setUsers((current) => current.map((item) => item.id === result.user.id ? { ...item, ...result.user } : item));
      setProfileNotice("User name and email saved.");
    } catch (error: any) {
      setProfileNotice(error?.message || "Could not save user details.");
    } finally {
      setSavingUserProfile(false);
    }
  };

  const saveSelectedUserPassword = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedUserDetail?.user?.id || manualPassword.length < 8 || manualPassword !== manualPasswordConfirm) return;
    setSavingManualPassword(true);
    setPasswordNotice("");
    try {
      await api.adminSetUserPassword(selectedUserDetail.user.id, manualPassword);
      setManualPassword("");
      setManualPasswordConfirm("");
      setPasswordNotice("Password updated. The user’s existing sessions have been signed out.");
    } catch (error: any) {
      setPasswordNotice(error?.message || "Could not update this user’s password.");
    } finally {
      setSavingManualPassword(false);
    }
  };

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current).setView([22.5, 79], 4);
    const tile = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      { attribution: "Tiles &copy; Esri / OpenStreetMap", maxZoom: 18 }
    ).addTo(map);
    const layer = L.featureGroup().addTo(map);
    mapRef.current = map;
    tileLayerRef.current = tile;
    overlayLayerRef.current = layer;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!mapRef.current || !tileLayerRef.current) return;
    tileLayerRef.current.remove();
    const url =
      mapLayerMode === "satellite"
        ? "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        : "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
    tileLayerRef.current = L.tileLayer(url, { maxZoom: 18 }).addTo(mapRef.current);
  }, [mapLayerMode]);

  useEffect(() => {
    const layer = overlayLayerRef.current;
    if (!layer) return;
    layer.clearLayers();
    const visibleFields = fields.filter(
      (f) => (!cropFilter || f.crop_id === cropFilter) && (!blockFilter || f.village_or_block === blockFilter)
    );

    visibleFields.forEach((f) => {
      const col = LEVEL_COLORS[f.risk_level] || "#2F7D5B";
      if (f.geometry_geojson) {
        L.geoJSON(f.geometry_geojson, { style: { color: col, weight: 3, fillColor: col, fillOpacity: 0.24 } })
          .bindPopup(`<strong>${f.name}</strong><br/>Crop: ${f.crop_id}<br/>District: ${f.district || "—"}${f.simulated ? "<br/><em>SIMULATED DATA</em>" : ""}`)
          .addTo(layer);
        return;
      }
      const dot = L.circleMarker([f.lat, f.lon], {
        color: "#FFFFFF",
        fillColor: col,
        fillOpacity: 1,
        weight: 2,
        radius: f.risk_level === "high" || f.risk_level === "severe" ? 7 : 5,
      });
      dot.bindPopup(`<strong>${f.name}</strong><br/>Crop: ${f.crop_id}<br/>District: ${f.district || "—"}${f.simulated ? "<br/><em>SIMULATED DATA</em>" : ""}`).addTo(layer);
    });

    alerts.filter((a: any) => a.lat != null && a.lon != null).forEach((a: any) => {
      L.circleMarker([a.lat, a.lon], { color: "#fff", fillColor: a.risk_level === "high" ? "#C8453B" : "#D98E04", fillOpacity: 1, weight: 2, radius: 6 })
        .bindPopup(`<strong>Recent scan</strong><br/>Crop: ${a.crop_id || "—"}<br/>Finding: ${a.decision_state || a.risk_level}`)
        .addTo(layer);
    });
    robots.forEach((robot: any) => {
      L.circleMarker([robot.lat, robot.lon], { color: "#fff", fillColor: "#2563eb", fillOpacity: 1, weight: 2, radius: 7 })
        .bindPopup(`<strong>${robot.name}</strong><br/>Robot ${robot.status || "registered"}<br/>${robot.last_seen_at || "No heartbeat"}`)
        .addTo(layer);
    });

    if (visibleFields.length > 0 && mapRef.current) {
      const bounds = layer.getBounds();
      if (bounds.isValid()) mapRef.current.fitBounds(bounds, { padding: [24, 24], maxZoom: 15, animate: true });
      else if (visibleFields.length === 1) mapRef.current.setView([visibleFields[0].lat, visibleFields[0].lon], 13, { animate: true });
    }
  }, [fields, alerts, robots, cropFilter, blockFilter]);

  const exportCsv = () => {
    const hdr = ["id", "field_name", "district", "village_or_block", "crop_id", "threat_id", "level", "title", "simulated", "created_at"];
    const rows = alerts.map((a) => hdr.map((k) => `"${String((a as any)[k] ?? "").replace(/"/g, '""')}"`).join(","));
    const csv = [hdr.join(","), ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ge_bot_1_alerts.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const uniqueBlocks = Array.from(new Set(fields.map((f) => f.village_or_block).filter(Boolean))) as string[];
  const uniqueCrops = Array.from(new Set(fields.map((f) => f.crop_id)));

  if (loadingRegional) return <PageSkeleton kind="regional" />;

  return (
    <div className="space-y-5">
      {/* Executive Header Row */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink">Regional Map</h1>
          <p className="text-sm text-muted">
            Farm plots, recent scans, robot fleet and pending expert cases •{" "}
            <a href="https://open-meteo.com/en/docs" target="_blank" rel="noopener noreferrer" className="underline text-accent min-h-0">
              Weather data by Open-Meteo.com
            </a>
          </p>
        </div>
        <div className="no-print flex flex-wrap gap-2">
          <label className="inline-flex items-center gap-2 rounded-xl border border-borderline bg-surface px-3 py-2 text-xs font-bold text-ink">View farmer
            <select value={selectedUserId} onChange={(e) => setSelectedUserId(e.target.value)} className="min-h-0 bg-transparent text-xs">
              <option value="">All farmers</option>{users.map((farmer) => <option key={farmer.id} value={farmer.id}>{farmer.name} · {farmer.district || farmer.state || "India"}</option>)}
            </select>
          </label>
          <Button variant="secondary" onClick={() => setIncludeSimulated(!includeSimulated)}>
            {includeSimulated ? "SIMULATED DATA: ON" : "SIMULATED DATA: OFF"}
          </Button>
          <Button variant="secondary" onClick={exportCsv}>
            <Download className="w-4 h-4" /> Export CSV
          </Button>
          <Button variant="secondary" onClick={() => window.print()}>
            <Printer className="w-4 h-4" /> Print 1-Page PDF
          </Button>
        </div>
      </div>

      {selectedUserDetail && <Card className="space-y-3">
        <div><h2 className="font-bold text-ink">{selectedUserDetail.user?.name} · farm workspace</h2><p className="text-xs text-muted">Admin view · {selectedUserDetail.user?.district || selectedUserDetail.user?.state || "Location not set"}</p></div>
        <form onSubmit={saveSelectedUserProfile} className="grid gap-2 rounded-xl border border-borderline bg-canvas p-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <label className="text-xs font-semibold text-muted">User name<input required minLength={2} maxLength={120} value={userProfileDraft.name} onChange={(event) => setUserProfileDraft((draft) => ({ ...draft, name: event.target.value }))} className="mt-1 w-full rounded-lg border border-borderline bg-surface px-2.5 py-2 text-sm font-normal text-ink"/></label>
          <label className="text-xs font-semibold text-muted">User email<input type="email" maxLength={160} value={userProfileDraft.email} onChange={(event) => setUserProfileDraft((draft) => ({ ...draft, email: event.target.value }))} placeholder="Optional email" className="mt-1 w-full rounded-lg border border-borderline bg-surface px-2.5 py-2 text-sm font-normal text-ink"/></label>
          <Button type="submit" disabled={savingUserProfile || userProfileDraft.name.trim().length < 2} className="min-h-[40px] px-3 py-2 text-xs">{savingUserProfile ? "Saving…" : "Save user"}</Button>
          {profileNotice && <div role="status" className="text-xs font-semibold text-accent-deep sm:col-span-3">{profileNotice}</div>}
        </form>
        <form onSubmit={saveSelectedUserPassword} className="space-y-2 rounded-xl border border-borderline bg-canvas p-3">
          <div><h3 className="text-sm font-bold text-ink">Set a password for this user</h3><p className="text-xs text-muted">At least 8 characters. Changing it signs out existing sessions.</p></div>
          <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <label className="text-xs font-semibold text-muted">New password<input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={manualPassword} onChange={(event) => setManualPassword(event.target.value)} className="mt-1 w-full rounded-lg border border-borderline bg-surface px-2.5 py-2 text-sm font-normal text-ink"/></label>
            <label className="text-xs font-semibold text-muted">Confirm password<input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={manualPasswordConfirm} onChange={(event) => setManualPasswordConfirm(event.target.value)} className="mt-1 w-full rounded-lg border border-borderline bg-surface px-2.5 py-2 text-sm font-normal text-ink"/></label>
            <Button type="submit" disabled={savingManualPassword || manualPassword.length < 8 || manualPassword !== manualPasswordConfirm} className="min-h-[40px] px-3 py-2 text-xs">{savingManualPassword ? "Saving…" : "Set password"}</Button>
          </div>
          {manualPasswordConfirm && manualPassword !== manualPasswordConfirm && <p role="alert" className="text-xs font-semibold text-status-red">Passwords do not match.</p>}
          {passwordNotice && <div role="status" className="text-xs font-semibold text-accent-deep">{passwordNotice}</div>}
        </form>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          {[["Soil tests", selectedUserDetail.soil_tests], ["Next crop options", selectedUserDetail.crop_suggestions], ["Fertilizer plans", selectedUserDetail.fertilizer_plans]].map(([label, records]: any) => <div key={label} className="rounded-xl bg-canvas p-3"><strong>{label}</strong><p className="mt-1 text-muted">{records?.length || 0} saved records</p>{records?.length > 0 && <details className="mt-2"><summary className="cursor-pointer font-semibold text-accent">View records</summary><pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-surface p-2 text-[10px]">{JSON.stringify(records, null, 2)}</pre></details>}</div>)}
          <div className="rounded-xl bg-canvas p-3"><strong>Robots</strong><p className="mt-1 text-muted">{selectedUserDetail.robots?.length || 0} assigned devices</p>{selectedUserDetail.robots?.slice(0, 2).map((x: any) => <p key={x.id} className="mt-1">{x.name} · {x.status}</p>)}</div>
        </div>
      </Card>}

      {/* KPI Strip (Reference Accent-Top Tile Cards) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <MetricTile
          accent="green"
          label="MAPPED FIELD LOCATIONS"
          value={kpis.plots ?? 0}
          leftSub={`${kpis.farms ?? 0} farm records`}
          rightSub="Saved field data"
          icon={<Camera className="w-5 h-5" />}
        />
        <MetricTile
          accent="red"
          label="RECENT PLOT SCANS"
          value={kpis.scans ?? 0}
          leftSub="Linked to mapped plots"
          rightSub="Recent records"
          icon={<ShieldAlert className="w-5 h-5" />}
        />
        <MetricTile
          accent="amber"
          label="PENDING EXPERT CASES"
          value={kpis.cases ?? 0}
          leftSub="Needs review"
          rightSub="Open queue"
          icon={<AlertTriangle className="w-5 h-5" />}
        />
        <MetricTile
          accent="blue"
          label="ROBOT FLEET"
          value={kpis.robots ?? 0}
          leftSub="Registered devices"
          rightSub="Live records"
          icon={<Clock className="w-5 h-5" />}
        />
      </div>

      {/* Satellite Map & Health Zoning Card (Reference Card 1 Layout) */}
      <Card className="p-0 overflow-hidden">
        <div className="px-5 py-3.5 border-b border-borderline flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <span className="w-9 h-9 rounded-xl bg-accent-soft text-accent-deep flex items-center justify-center shrink-0">
              <Layers className="w-5 h-5" />
            </span>
            <div>
              <h2 className="font-bold text-ink leading-tight">Farm locations and plot observations</h2>
              <p className="text-xs text-muted">{fields.length ? `${fields.length} mapped plots from farm records` : "No mapped plots available yet."}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs font-bold">
            <span className="inline-flex items-center gap-1.5 text-status-red">
              <span className="w-3 h-3 rounded-sm bg-status-red inline-block" /> Danger Zone
            </span>
            <span className="inline-flex items-center gap-1.5 text-status-amber">
              <span className="w-3 h-3 rounded-sm bg-status-amber inline-block" /> Moderate Zone
            </span>
            <span className="inline-flex items-center gap-1.5 text-accent">
              <span className="w-3 h-3 rounded-sm bg-accent inline-block" /> Safe Zone
            </span>
            <button
              type="button"
              onClick={() => setMapLayerMode((m) => (m === "satellite" ? "street" : "satellite"))}
              className="no-print px-2.5 py-1 rounded-lg bg-canvas border border-borderline text-ink min-h-0"
            >
              {mapLayerMode === "satellite" ? "Street Map" : "Satellite HD"}
            </button>
          </div>
        </div>

        <div className="relative">
          <div ref={mapContainerRef} className="w-full h-[390px] z-10" />
          {(loadingRegional || regionalError || (fields.length === 0 && robots.length === 0)) && <div className="absolute inset-0 z-20 flex items-center justify-center"><div className="max-w-md rounded-2xl bg-surface/95 px-6 py-5 text-center shadow-lg" role="status" aria-live="polite">
            {loadingRegional ? <><span className="mx-auto mb-3 block h-7 w-7 animate-spin rounded-full border-2 border-accent/25 border-t-accent"/><strong>Loading regional farm data…</strong><p className="mt-1 text-sm text-muted">Connecting to the saved farm and robot records.</p></> : regionalError ? <><strong>Regional map data is temporarily unavailable</strong><p className="mt-1 text-sm text-muted">{regionalError}</p><button type="button" onClick={loadData} className="mt-3 rounded-lg bg-accent px-4 py-2 text-sm font-bold text-white">Retry loading</button></> : <><strong>No mapped farms or robot locations yet</strong><p className="mt-1 text-sm text-muted">Saved farm boundaries, recent scans, and robot GPS will appear here. Demo records are labeled simulated.</p></>}
          </div></div>}
          <div className="pointer-events-none absolute bottom-3 right-3 z-20 bg-slate-900/85 text-white text-xs font-semibold px-3 py-1.5 rounded-xl shadow flex items-center gap-2">
            <Activity className="w-3.5 h-3.5 text-emerald-400" />
            <span>{mapLayerMode === "satellite" ? "SATELLITE HD" : "STREET MAP"} • {fields.length} Plots</span>
          </div>
        </div>
      </Card>

      <Card className="space-y-3"><div className="flex items-center justify-between"><h2 className="font-bold">Pending expert cases</h2><Link to="/expert" className="text-sm font-semibold text-accent underline">Review queue</Link></div>{pendingCases.length ? pendingCases.slice(0,8).map((item:any)=><div key={item.id} className="flex flex-wrap justify-between gap-2 rounded-xl border border-borderline bg-canvas p-3 text-sm"><span>{item.farm_id || "Farm"} · {item.urgency} priority</span><span className="text-muted">{item.status} · {item.created_at?.slice(0,10)}</span></div>) : <p className="text-sm text-muted">No open cases.</p>}</Card>

      {/* Filters */}
      <Card className="no-print grid grid-cols-1 sm:grid-cols-3 gap-3">
        <select value={cropFilter} onChange={(e) => setCropFilter(e.target.value)} className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-sm font-semibold">
          <option value="">All crops</option>
          {uniqueCrops.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select value={blockFilter} onChange={(e) => setBlockFilter(e.target.value)} className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-sm font-semibold">
          <option value="">All blocks / clusters</option>
          {uniqueBlocks.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
        <select value={levelFilter} onChange={(e) => setLevelFilter(e.target.value)} className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-sm font-semibold">
          <option value="">All severities</option>
          <option value="severe">Severe</option>
          <option value="high">High</option>
          <option value="watch">Watch</option>
          <option value="low">Low</option>
        </select>
      </Card>

      {/* Alert Timeline */}
      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-bold text-ink">Active Alert &amp; Outbreak Operations ({alerts.length})</h2>
          <Link to="/expert" className="text-xs font-bold text-[#1565D8] underline min-h-0">Open Expert Queue -&gt;</Link>
        </div>
        <div className="space-y-2.5">
          {alerts.slice(0, 20).map((a) => (
            <div key={a.id} className="p-3.5 rounded-xl bg-canvas border border-borderline flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <div className="font-bold text-ink">{a.title}</div>
                <div className="text-xs text-muted">
                  <Link to={`/fields/${a.field_id}`} className="underline text-[#1565D8] font-semibold min-h-0">{a.field_name}</Link>{" "}
                  ({a.village_or_block || a.district}) • {(a.reasons || [])[0] || ""}
                </div>
              </div>
              <div className="flex items-center gap-2">
                {a.is_outbreak_alert && <StatusPill tone="high" label="OUTBREAK" />}
                <StatusPill tone={a.level} label={a.level.toUpperCase()} />
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
