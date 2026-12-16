import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { Activity, AlertTriangle, Camera, Clock, Download, Layers, Printer, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { api, AlertItem, FieldItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { Button, Card, MetricTile, StatusPill } from "../components/ui/Primitives";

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
  const [kpis, setKpis] = useState<any>({});
  const [metrics, setMetrics] = useState<any>(null);
  const [cropFilter, setCropFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");
  const [blockFilter, setBlockFilter] = useState("");
  const [mapLayerMode, setMapLayerMode] = useState<"satellite" | "street">("satellite");

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const overlayLayerRef = useRef<L.LayerGroup | null>(null);

  const loadData = () => {
    api.fields(includeSimulated).then((r) => setFields(r.fields)).catch(() => {});
    api.alerts({
      include_simulated: includeSimulated,
      crop: cropFilter || undefined,
      level: levelFilter || undefined,
      village_or_block: blockFilter || undefined,
    })
      .then((r) => {
        setAlerts(r.alerts);
        setKpis(r.kpis || {});
      })
      .catch(() => {});
    api.metrics().then(setMetrics).catch(() => {});
  };

  useEffect(() => {
    loadData();
    const onRef = () => loadData();
    window.addEventListener("gebot-refresh", onRef);
    return () => window.removeEventListener("gebot-refresh", onRef);
  }, [includeSimulated, cropFilter, levelFilter, blockFilter]);

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current).setView([19.12, 73.975], 12);
    const tile = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      { attribution: "Tiles &copy; Esri / OpenStreetMap", maxZoom: 18 }
    ).addTo(map);
    const layer = L.layerGroup().addTo(map);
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
      // Draw crisp health zoning square tile around field plot (Reference Satellite Health Zoning look)
      const dLat = 0.008;
      const dLon = 0.009;
      const rect = L.rectangle(
        [
          [f.lat - dLat, f.lon - dLon],
          [f.lat + dLat, f.lon + dLon],
        ],
        {
          color: col,
          fillColor: col,
          fillOpacity: f.risk_level === "low" ? 0.25 : 0.38,
          weight: 1.5,
        }
      );
      rect.bindPopup(
        `<strong>${f.name}</strong><br/>Zone Risk: <b>${f.risk_level.toUpperCase()}</b><br/>Crop: ${f.crop_id} (${f.stage})<br/>${f.district}, ${f.state}${f.simulated ? "<br/><em>SIMULATED DEMO DATA</em>" : ""}`
      );
      rect.addTo(layer);

      const dot = L.circleMarker([f.lat, f.lon], {
        color: "#FFFFFF",
        fillColor: col,
        fillOpacity: 1,
        weight: 2,
        radius: f.risk_level === "high" || f.risk_level === "severe" ? 7 : 5,
      });
      dot.addTo(layer);
    });

    if (visibleFields.length > 0 && mapRef.current) {
      const target = visibleFields.find((f) => f.risk_level === "high" || f.risk_level === "severe") || visibleFields[0];
      mapRef.current.setView([target.lat, target.lon], blockFilter ? 13 : 7, { animate: true });
    }
  }, [fields, cropFilter, blockFilter]);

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

  const fieldAcc = metrics?.field_test?.accepted_accuracy_at_threshold
    ? `${(metrics.field_test.accepted_accuracy_at_threshold * 100).toFixed(1)}%`
    : "—";

  return (
    <div className="space-y-5">
      {/* Executive Header Row */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink">Farm Early Warning &amp; Satellite Health Zoning</h1>
          <p className="text-sm text-muted">
            Maharashtra &amp; Gujarat field risk telemetry •{" "}
            <a href="https://open-meteo.com/en/docs" target="_blank" rel="noopener noreferrer" className="underline text-accent min-h-0">
              Weather data by Open-Meteo.com
            </a>
          </p>
        </div>
        <div className="no-print flex flex-wrap gap-2">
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

      {/* KPI Strip (Reference Accent-Top Tile Cards) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <MetricTile
          accent="green"
          label="SCANS THIS WEEK"
          value={kpis.scans_this_week ?? 0}
          leftSub={`Accepted Field Acc: ${fieldAcc}`}
          rightSub="ONNX CPU"
          icon={<Camera className="w-5 h-5" />}
        />
        <MetricTile
          accent="red"
          label="HIGH-RISK FIELDS"
          value={kpis.high_risk_fields ?? 0}
          leftSub={`${alerts.filter((a) => a.is_outbreak_alert).length} outbreak alerts`}
          rightSub="Active Monitor"
          icon={<ShieldAlert className="w-5 h-5" />}
        />
        <MetricTile
          accent="amber"
          label="PENDING EXPERT CASES"
          value={kpis.pending_expert_cases ?? 0}
          leftSub="Abstained / high severity"
          rightSub="KVK Queue"
          icon={<AlertTriangle className="w-5 h-5" />}
        />
        <MetricTile
          accent="blue"
          label="MEDIAN EXPERT RESPONSE"
          value={kpis.median_expert_response_hours != null ? `${kpis.median_expert_response_hours} hrs` : "—"}
          leftSub="Verified advisories"
          rightSub="Audit Logged"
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
              <h2 className="font-bold text-ink leading-tight">Real Field Satellite Map &amp; Risk Zoning</h2>
              <p className="text-xs text-muted">
                {fields.length} monitored plots across Pune, Nashik, Anand, Banaskantha, Rajkot &amp; Surat
              </p>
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
          <div className="pointer-events-none absolute bottom-3 right-3 z-20 bg-slate-900/85 text-white text-xs font-semibold px-3 py-1.5 rounded-xl shadow flex items-center gap-2">
            <Activity className="w-3.5 h-3.5 text-emerald-400" />
            <span>{mapLayerMode === "satellite" ? "SATELLITE HD" : "STREET MAP"} • {fields.length} Plots</span>
          </div>
        </div>
      </Card>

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
