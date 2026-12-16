import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { Download, Printer } from "lucide-react";
import { api, AlertItem, FieldItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { Button, Card, StatusPill } from "../components/ui/Primitives";
import { Link } from "react-router-dom";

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
  const [cropFilter, setCropFilter] = useState("");
  const [levelFilter, setLevelFilter] = useState("");
  const [blockFilter, setBlockFilter] = useState("");

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markersRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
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
  }, [includeSimulated, cropFilter, levelFilter, blockFilter]);

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current).setView([20.6, 73.1], 6);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);
    const layer = L.layerGroup().addTo(map);
    mapRef.current = map;
    markersRef.current = layer;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const layer = markersRef.current;
    if (!layer) return;
    layer.clearLayers();
    const visibleFields = fields.filter((f) => (!cropFilter || f.crop_id === cropFilter) && (!blockFilter || f.village_or_block === blockFilter));
    visibleFields.forEach((f) => {
      const col = LEVEL_COLORS[f.risk_level] || "#2F7D5B";
      const radius = f.risk_level === "high" || f.risk_level === "severe" ? 10 : 7;
      const circle = L.circleMarker([f.lat, f.lon], {
        color: col,
        fillColor: col,
        fillOpacity: 0.78,
        weight: 2,
        radius,
      });
      circle.bindPopup(
        `<strong>${f.name}</strong><br/>Crop: ${f.crop_id} (${f.risk_level.toUpperCase()})<br/>${f.district}, ${f.state}${f.simulated ? "<br/><em>SIMULATED DEMO DATA</em>" : ""}`
      );
      circle.addTo(layer);
    });
  }, [fields, cropFilter, blockFilter]);

  const exportCsv = () => {
    const hdr = ["id", "field_name", "district", "village_or_block", "crop_id", "threat_id", "level", "title", "simulated", "created_at"];
    const rows = alerts.map((a) => hdr.map((k) => `"${String((a as any)[k] ?? "").replace(/"/g, '""')}"`).join(","));
    const csv = [hdr.join(","), ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "khetraksha_alerts.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const uniqueBlocks = Array.from(new Set(fields.map((f) => f.village_or_block).filter(Boolean))) as string[];
  const uniqueCrops = Array.from(new Set(fields.map((f) => f.crop_id)));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink">Field-Level Early Warning Dashboard</h1>
          <p className="text-sm text-muted">
            Maharashtra &amp; Gujarat risk map •{" "}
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

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Card><div className="text-xs text-muted font-semibold">Scans This Week</div><div className="text-3xl font-bold text-ink mt-1">{kpis.scans_this_week ?? 0}</div></Card>
        <Card><div className="text-xs text-muted font-semibold">High-Risk Fields</div><div className="text-3xl font-bold text-status-red mt-1">{kpis.high_risk_fields ?? 0}</div></Card>
        <Card><div className="text-xs text-muted font-semibold">Pending Expert Cases</div><div className="text-3xl font-bold text-status-amber mt-1">{kpis.pending_expert_cases ?? 0}</div></Card>
        <Card><div className="text-xs text-muted font-semibold">Median Response (hrs)</div><div className="text-3xl font-bold text-accent mt-1">{kpis.median_expert_response_hours ?? "—"}</div></Card>
      </div>

      {/* Filters */}
      <Card className="no-print grid grid-cols-1 sm:grid-cols-3 gap-3">
        <select value={cropFilter} onChange={(e) => setCropFilter(e.target.value)} className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-sm">
          <option value="">All crops</option>
          {uniqueCrops.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select value={blockFilter} onChange={(e) => setBlockFilter(e.target.value)} className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-sm">
          <option value="">All blocks / clusters</option>
          {uniqueBlocks.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
        <select value={levelFilter} onChange={(e) => setLevelFilter(e.target.value)} className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-sm">
          <option value="">All severities</option>
          <option value="severe">Severe</option>
          <option value="high">High</option>
          <option value="watch">Watch</option>
          <option value="low">Low</option>
        </select>
      </Card>

      {/* Map */}
      <Card className="p-2 overflow-hidden">
        <div ref={mapContainerRef} className="w-full h-[360px] rounded-[14px] z-10" />
      </Card>

      {/* Alert Timeline */}
      <Card className="space-y-3">
        <h2 className="font-bold text-ink">Alert Timeline ({alerts.length})</h2>
        <div className="space-y-2.5">
          {alerts.slice(0, 25).map((a) => (
            <div key={a.id} className="p-3 rounded-xl bg-canvas border border-borderline flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <div className="font-bold text-ink">{a.title}</div>
                <div className="text-xs text-muted">
                  <Link to={`/fields/${a.field_id}`} className="underline text-accent min-h-0">{a.field_name}</Link> ({a.village_or_block || a.district}) • {(a.reasons || [])[0] || ""}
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
