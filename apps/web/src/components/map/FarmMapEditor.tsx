import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "@geoman-io/leaflet-geoman-free";
import * as turf from "@turf/turf";
import { useTranslation } from "react-i18next";
import {
  Check,
  Compass,
  Grid2x2,
  Layers,
  LocateFixed,
  MousePointerClick,
  Save,
  Search,
  Sparkles,
  Square,
  Trash2,
  Undo2,
  WifiOff,
  X,
} from "lucide-react";
import { api, CropItem, FarmItem, PlotCellItem, PlotItem } from "../../lib/api";
import { getLocalCropName } from "../../lib/cropNames";
import { useAppPrefs } from "../../AppContext";
import { Button, Card, ProvenanceBadge } from "../ui/Primitives";

const ESRI_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const OSM_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const DEFAULT_MAP_CENTER: [number, number] = [18.5204, 73.8567];

const CROP_COLORS: Record<string, string> = {
  tomato: "#D9534F",
  potato: "#8C6D46",
  onion: "#9B59B6",
  grape: "#6C3483",
  pomegranate: "#C0392B",
  cotton: "#2980B9",
  soybean: "#27AE60",
  groundnut: "#D4AC0D",
  wheat: "#E67E22",
  maize: "#F1C40F",
  sugarcane: "#16A085",
  chilli: "#E74C3C",
  brinjal: "#5B2C6F",
  lemon: "#7DCEA0",
  castor: "#5499C7",
};

const ZONE_COLORS: Record<string, string> = {
  green: "#2F7D5B",
  yellow: "#D98E04",
  red: "#C8453B",
  grey: "#9CA3AF",
};

export interface FarmMapEditorProps {
  mode?: "draw" | "view";
  initialCenter?: [number, number];
  onCoordinatesChange?: (lat: number, lon: number) => Promise<void> | void;
  farm?: FarmItem | null;
  plots?: PlotItem[];
  cells?: PlotCellItem[];
  crops?: CropItem[];
  robotPath?: { lat: number; lon: number; battery_v?: number; ts?: string }[];
  diseasePins?: { id: string; lat: number; lon: number; label: string; severity?: string; decision_state?: string }[];
  onSaveBoundary?: (boundaryGeojson: any) => Promise<void> | void;
  onCreatePlot?: (geometryGeojson: any, cropId: string, name: string, sowingDate?: string) => Promise<void> | void;
  onSplitPlot?: (plotId: string, rows: number, cols: number, lineGeojson?: any) => Promise<void> | void;
  onDeletePlot?: (plotId: string) => Promise<void> | void;
  onUpdatePlot?: (plotId: string, payload: any) => Promise<void> | void;
  boundaryDrawingEnabled?: boolean;
  plotDrawingEnabled?: boolean;
  asOfDate?: string;
  onAsOfDateChange?: (d: string) => void;
  heightClass?: string;
  draftKey?: string;
}

export function FarmMapEditor({
  mode = "view",
  initialCenter,
  onCoordinatesChange,
  farm,
  plots = [],
  cells = [],
  crops = [],
  robotPath = [],
  diseasePins = [],
  onSaveBoundary,
  onCreatePlot,
  onSplitPlot,
  onDeletePlot,
  onUpdatePlot,
  boundaryDrawingEnabled = true,
  plotDrawingEnabled = true,
  asOfDate = "",
  onAsOfDateChange,
  heightClass = "h-[400px] sm:h-[460px]",
  draftKey = "gebot_map_draft",
}: FarmMapEditorProps) {
  const mapCenter = initialCenter || DEFAULT_MAP_CENTER;
  const { t } = useTranslation();
  const { lang } = useAppPrefs();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const baseLayerRef = useRef<L.TileLayer | null>(null);
  const overlayGroupRef = useRef<L.FeatureGroup | null>(null);
  const drawDraftGroupRef = useRef<L.FeatureGroup | null>(null);

  const [baseStyle, setBaseStyle] = useState<"satellite" | "street">("satellite");
  const [drawTarget, setDrawTarget] = useState<"boundary" | "plot">(farm?.boundary_geojson && plotDrawingEnabled ? "plot" : "boundary");
  const [pointDrawActive, setPointDrawActive] = useState(false);

  useEffect(() => {
    setDrawTarget(farm?.boundary_geojson && plotDrawingEnabled ? "plot" : "boundary");
  }, [farm?.id, farm?.boundary_geojson, plotDrawingEnabled]);
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([]);
  const pointDrawActiveRef = useRef(false);
  pointDrawActiveRef.current = pointDrawActive;

  const [pendingGeojson, setPendingGeojson] = useState<any>(() => {
    try {
      const saved = localStorage.getItem(draftKey);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [searchQuery, setSearchQuery] = useState("");
  const [coordinateQuery, setCoordinateQuery] = useState("");
  const [savingCoordinates, setSavingCoordinates] = useState(false);
  const [searching, setSearching] = useState(false);
  const [selectedPlotId, setSelectedPlotId] = useState<string>("");
  const [plotCrop, setPlotCrop] = useState<string>("tomato");
  const [plotName, setPlotName] = useState<string>("Plot A");
  const [plotSowing, setPlotSowing] = useState<string>("");
  const [splitRows, setSplitRows] = useState(1);
  const [splitCols, setSplitCols] = useState(2);
  const [splitLineMode, setSplitLineMode] = useState(false);
  const splitLineModeRef = useRef(false);
  splitLineModeRef.current = splitLineMode;
  const [pendingSplitLine, setPendingSplitLine] = useState<any>(null);
  const [showZones, setShowZones] = useState(true);
  const [showPins, setShowPins] = useState(true);
  const [showRobotPath, setShowRobotPath] = useState(true);
  const [selectedCell, setSelectedCell] = useState<any | null>(null);
  const [cellLoading, setCellLoading] = useState(false);
  const [offline, setOffline] = useState(typeof navigator !== "undefined" ? !navigator.onLine : false);
  const [errorMsg, setErrorMsg] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const onOnline = () => setOffline(false);
    const onOffline = () => setOffline(true);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  const draftGeoPreview = useMemo(() => {
    if (draftPoints.length >= 3) {
      const ring = [...draftPoints.map(([lat, lon]) => [lon, lat]), [draftPoints[0][1], draftPoints[0][0]]];
      return { type: "Polygon", coordinates: [ring] };
    }
    return null;
  }, [draftPoints]);

  const previewArea = useMemo(() => {
    const geo = pendingGeojson || draftGeoPreview || farm?.boundary_geojson;
    if (!geo) return null;
    try {
      const feature = geo.type === "Feature" ? geo : turf.feature(geo);
      const m2 = turf.area(feature);
      const hectares = m2 / 10000;
      const acres = hectares * 2.4710538147;
      const guntha = acres * 40;
      return {
        m2: Math.round(m2),
        hectares: hectares.toFixed(2),
        acres: acres.toFixed(2),
        guntha: guntha.toFixed(1),
      };
    } catch {
      return null;
    }
  }, [pendingGeojson, draftGeoPreview, farm]);

  // Initialize Leaflet map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const center: [number, number] =
      farm?.centroid_lat != null && farm?.centroid_lon != null ? [farm.centroid_lat, farm.centroid_lon] : mapCenter;
    const map = L.map(containerRef.current, {
      center,
      zoom: 17,
      maxZoom: 21,
      zoomControl: true,
    });
    const tile = L.tileLayer(ESRI_URL, {
      maxNativeZoom: 17,
      maxZoom: 21,
      attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
    }).addTo(map);
    baseLayerRef.current = tile;

    const group = L.featureGroup().addTo(map);
    overlayGroupRef.current = group;

    const draftGroup = L.featureGroup().addTo(map);
    drawDraftGroupRef.current = draftGroup;

    // Point-by-point interactive click handler
    map.on("click", (e: L.LeafletMouseEvent) => {
      if (!pointDrawActiveRef.current) return;
      setErrorMsg("");
      setDraftPoints((prev) => [...prev, [e.latlng.lat, e.latlng.lng]]);
    });

    if (mode === "draw" && (map as any).pm) {
      (map as any).pm.setGlobalOptions({
        allowSelfIntersection: false,
        snappable: true,
        snapDistance: 15,
      });
      map.on("pm:create", (e: any) => {
        const layer = e.layer;
        const gj = layer.toGeoJSON();
        if (splitLineModeRef.current && gj.geometry?.type === "LineString") {
          setPendingSplitLine(gj.geometry);
          setSplitLineMode(false);
          group.addLayer(layer);
          return;
        }
        setPendingGeojson(gj.geometry);
        try {
          localStorage.setItem(draftKey, JSON.stringify(gj.geometry));
        } catch {
          // ignore
        }
        group.addLayer(layer);
      });
    }

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      baseLayerRef.current = null;
      overlayGroupRef.current = null;
      drawDraftGroupRef.current = null;
    };
  }, [draftKey, mode]);

  useEffect(() => {
    const lat = farm?.centroid_lat ?? mapCenter[0];
    const lon = farm?.centroid_lon ?? mapCenter[1];
    if (Number.isFinite(lat) && Number.isFinite(lon)) {
      mapRef.current?.setView([lat, lon], Math.max(mapRef.current.getZoom(), 16), { animate: true });
    }
  }, [farm?.centroid_lat, farm?.centroid_lon, mapCenter[0], mapCenter[1]]);

  // Switch tile layer cleanly with maxNativeZoom so high zooms over-scale crisp tiles instead of showing "Map data not yet available"
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (baseLayerRef.current) {
      map.removeLayer(baseLayerRef.current);
    }
    const tile = L.tileLayer(baseStyle === "satellite" ? ESRI_URL : OSM_URL, {
      maxNativeZoom: baseStyle === "satellite" ? 17 : 19,
      maxZoom: 21,
      attribution:
        baseStyle === "satellite"
          ? "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics"
          : "&copy; OpenStreetMap contributors",
    }).addTo(map);
    tile.bringToBack();
    baseLayerRef.current = tile;
  }, [baseStyle]);

  // Render live point-by-point drawing lines, pins & polygon preview
  useEffect(() => {
    const map = mapRef.current;
    const dGroup = drawDraftGroupRef.current;
    if (!map || !dGroup) return;
    dGroup.clearLayers();

    if (containerRef.current) {
      containerRef.current.style.cursor = pointDrawActive ? "crosshair" : "";
    }

    if (draftPoints.length === 0) return;

    if (draftPoints.length >= 2) {
      const line = L.polyline(draftPoints, {
        color: "#F59E0B",
        weight: 3,
        dashArray: "6 5",
      });
      dGroup.addLayer(line);
    }

    if (draftPoints.length >= 3) {
      const poly = L.polygon(draftPoints, {
        color: "#1565D8",
        weight: 2.5,
        fillColor: "#1565D8",
        fillOpacity: 0.22,
      });
      dGroup.addLayer(poly);
    }

    draftPoints.forEach((pt, idx) => {
      const isFirst = idx === 0;
      const pin = L.circleMarker(pt, {
        radius: isFirst ? 8 : 6,
        color: "#FFFFFF",
        weight: 2,
        fillColor: isFirst ? "#2F7D5B" : "#F59E0B",
        fillOpacity: 1,
      }).bindTooltip(isFirst && draftPoints.length >= 3 ? "Point 1 (Click to close)" : `Point ${idx + 1}`);
      if (isFirst) {
        pin.on("click", (ev: any) => {
          L.DomEvent.stopPropagation(ev);
          if (draftPoints.length >= 3) {
            completePointDraw();
          }
        });
      }
      dGroup.addLayer(pin);
    });
  }, [draftPoints, pointDrawActive]);

  // Render farm boundary, plots, cells, robot path, disease pins
  useEffect(() => {
    const map = mapRef.current;
    const group = overlayGroupRef.current;
    if (!map || !group) return;
    group.clearLayers();

    for (const p of plots) {
      const color = CROP_COLORS[p.crop_id] || "#2F7D5B";
      const isSelected = p.id === selectedPlotId;
      const pLayer = L.geoJSON(p.geometry_geojson, {
        style: {
          color: isSelected ? "#111827" : color,
          weight: isSelected ? 3.5 : 2,
          fillColor: color,
          fillOpacity: showZones && cells.length > 0 ? 0.08 : 0.25,
        },
      });
      pLayer.on("click", (ev: any) => {
        if (pointDrawActiveRef.current) return; // let click drop boundary corner instead
        L.DomEvent.stopPropagation(ev);
        setSelectedPlotId(p.id);
        setPlotCrop(p.crop_id);
        setPlotName(p.name);
        setPlotSowing(p.sowing_date || "");
      });
      pLayer.bindTooltip(`${p.name} (${getLocalCropName(p.crop_id, lang)}) • ${p.area_conversions?.acres ?? ""} ${t("map.acres")}`, {
        sticky: true,
      });
      group.addLayer(pLayer);
    }

    if (showZones) {
      for (const c of cells) {
        const zColor = ZONE_COLORS[c.status] || ZONE_COLORS.grey;
        const cLayer = L.geoJSON(c.geometry_geojson, {
          style: {
            color: zColor,
            weight: 1,
            fillColor: zColor,
            fillOpacity: c.status === "grey" ? 0.28 : 0.52,
          },
        });
        cLayer.on("click", async (ev: any) => {
          if (pointDrawActiveRef.current) return;
          L.DomEvent.stopPropagation(ev);
          setCellLoading(true);
          try {
            const detail = await api.cellDetail(c.id);
            setSelectedCell(detail);
          } catch {
            setSelectedCell({ cell: c, status: { status: c.status, reasons: c.reasons }, readings: [], scans: [] });
          } finally {
            setCellLoading(false);
          }
        });
        group.addLayer(cLayer);
      }
    }

    if (pendingGeojson) {
      const pend = L.geoJSON(pendingGeojson, {
        style: { color: "#1565D8", weight: 3, fillColor: "#1565D8", fillOpacity: 0.2, dashArray: "4 4" },
      });
      group.addLayer(pend);
    }

    if (showRobotPath && robotPath.length > 1) {
      const latlngs = robotPath.map((pt) => [pt.lat, pt.lon] as [number, number]);
      const line = L.polyline(latlngs, { color: "#1565D8", weight: 3, dashArray: "5 5" });
      group.addLayer(line);
      const last = latlngs[latlngs.length - 1];
      const botMarker = L.circleMarker(last, {
        radius: 8,
        color: "#FFFFFF",
        weight: 2.5,
        fillColor: "#1565D8",
        fillOpacity: 1,
      }).bindTooltip("GE-BOT-1 Latest Position");
      group.addLayer(botMarker);
    }

    if (showPins) {
      for (const pin of diseasePins) {
        const marker = L.circleMarker([pin.lat, pin.lon], {
          radius: 7,
          color: "#FFFFFF",
          weight: 2,
          fillColor: pin.decision_state === "likely" ? "#C8453B" : "#D98E04",
          fillOpacity: 0.95,
        }).bindTooltip(`${pin.label}${pin.severity ? ` (${pin.severity})` : ""}`);
        group.addLayer(marker);
      }

    if (farm?.boundary_geojson) {
      const outline = L.geoJSON(farm.boundary_geojson, {
        style: { color: "#ffffff", weight: 8, opacity: 0.95, fillOpacity: 0, lineCap: "round", lineJoin: "round" },
        interactive: false,
      });
      const boundary = L.geoJSON(farm.boundary_geojson, {
        style: { color: "#11643f", weight: 5, opacity: 1, fillColor: "#33a36a", fillOpacity: 0.12, lineCap: "round", lineJoin: "round" },
      });
      boundary.bindTooltip("Farm boundary", { sticky: true });
      group.addLayer(outline);
      group.addLayer(boundary);
      outline.bringToFront();
      boundary.bringToFront();
    }
    }

    // Preserve the farmer's chosen zoom while tracing a boundary or plot.
    if (pointDrawActiveRef.current) return;
    try {
      const bounds = group.getBounds();
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [24, 24], maxZoom: 17 });
      } else if (farm?.centroid_lat && farm?.centroid_lon) {
        map.setView([farm.centroid_lat, farm.centroid_lon], 17);
      } else {
        map.setView(mapCenter, 17);
      }
    } catch {
      if (farm?.centroid_lat && farm?.centroid_lon) {
        map.setView([farm.centroid_lat, farm.centroid_lon], 17);
      }
    }
  }, [farm, plots, cells, pendingGeojson, robotPath, diseasePins, showZones, showPins, showRobotPath, selectedPlotId, lang, mapCenter]);

  const startPointByPoint = () => {
    setErrorMsg("");
    setPendingGeojson(null);
    setDraftPoints([]);
    setPointDrawActive(true);
  };

  const completePointDraw = () => {
    if (draftPoints.length < 3) {
      setErrorMsg("Drop at least 3 corner points on the map before completing.");
      return;
    }
    const ring = [...draftPoints.map(([lat, lon]) => [lon, lat]), [draftPoints[0][1], draftPoints[0][0]]];
    const gj = { type: "Polygon", coordinates: [ring] };
    setPendingGeojson(gj);
    setDraftPoints([]);
    setPointDrawActive(false);
    try {
      localStorage.setItem(draftKey, JSON.stringify(gj));
    } catch {
      // ignore
    }
  };

  const startShape = (shape: "Rectangle" | "Polygon") => {
    const map = mapRef.current as any;
    if (!map?.pm) return;
    setPointDrawActive(false);
    setDraftPoints([]);
    setErrorMsg("");
    map.pm.enableDraw(shape, { snappable: true, finishOn: "dblclick" });
  };

  const locateMe = () => {
    if (!navigator.geolocation || !mapRef.current) return;
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        mapRef.current?.setView([pos.coords.latitude, pos.coords.longitude], 17);
      },
      () => setErrorMsg("Unable to read device GPS permission."),
      { enableHighAccuracy: true, timeout: 7000 }
    );
  };

  const handleSearch = async () => {
    if (!searchQuery.trim() || !mapRef.current) return;
    setSearching(true);
    setErrorMsg("");
    try {
      const res = await api.geocode(searchQuery.trim());
      if (res.results.length > 0) {
        const top = res.results[0];
        mapRef.current.setView([top.lat, top.lon], 16);
      } else {
        setErrorMsg("Place not found — try a nearby town or district name.");
      }
    } catch (e: any) {
      setErrorMsg(e.message || "Search failed");
    } finally {
      setSearching(false);
    }
  };

  const handleCoordinateJump = async () => {
    const match = coordinateQuery.trim().match(/^\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*$/);
    if (!match || !mapRef.current) {
      setErrorMsg("Enter coordinates as latitude, longitude (for example 19.1200, 73.9750).");
      return;
    }
    const lat = Number(match[1]);
    const lon = Number(match[2]);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || lat < -90 || lat > 90 || lon < -180 || lon > 180) {
      setErrorMsg("Latitude must be between -90 and 90 and longitude between -180 and 180.");
      return;
    }
    setErrorMsg("");
    mapRef.current.setView([lat, lon], Math.max(mapRef.current.getZoom(), 16), { animate: true });
    setSavingCoordinates(true);
    try {
      await onCoordinatesChange?.(lat, lon);
      setCoordinateQuery(`${lat.toFixed(6)}, ${lon.toFixed(6)}`);
    } catch (e: any) {
      setErrorMsg(e?.message || "Map moved, but the farm coordinates could not be saved.");
    } finally {
      setSavingCoordinates(false);
    }
  };

  const handleSave = async () => {
    if (!pendingGeojson) return;
    setSaving(true);
    setErrorMsg("");
    try {
      if (drawTarget === "boundary" && onSaveBoundary) {
        await onSaveBoundary(pendingGeojson);
      } else if (drawTarget === "plot" && onCreatePlot) {
        await onCreatePlot(pendingGeojson, plotCrop, plotName || "Plot", plotSowing || undefined);
      }
      setPendingGeojson(null);
      localStorage.removeItem(draftKey);
    } catch (e: any) {
      setErrorMsg(e.message || "Could not save geometry — ensure plots stay inside your farm boundary and do not overlap.");
    } finally {
      setSaving(false);
    }
  };

  const selectedPlot = plots.find((p) => p.id === selectedPlotId);

  return (
    <div className="space-y-3">
      {offline && (
        <div className="flex items-center gap-2 rounded-xl bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-900">
          <WifiOff className="w-4 h-4 shrink-0" />
          <span>{t("map.offline_notice")}</span>
        </div>
      )}

      {/* Top Map Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-borderline bg-surface p-1">
            <button
              type="button"
              onClick={() => setBaseStyle("satellite")}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold min-h-[36px] flex items-center gap-1.5 ${
                baseStyle === "satellite" ? "bg-accent text-white" : "text-muted hover:text-ink"
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              {t("map.satellite")}
            </button>
            <button
              type="button"
              onClick={() => setBaseStyle("street")}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold min-h-[36px] flex items-center gap-1.5 ${
                baseStyle === "street" ? "bg-accent text-white" : "text-muted hover:text-ink"
              }`}
            >
              <Compass className="w-3.5 h-3.5" />
              {t("map.street")}
            </button>
          </div>

          <button
            type="button"
            onClick={locateMe}
            className="px-3 py-1.5 rounded-xl border border-borderline bg-surface text-xs font-semibold min-h-[40px] flex items-center gap-1.5 hover:bg-canvas"
          >
            <LocateFixed className="w-4 h-4 text-accent" />
            <span>GPS</span>
          </button>
        </div>

        <div className="flex items-center gap-1.5 w-full sm:w-auto">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            placeholder={t("map.search_place")}
            className="flex-1 sm:w-52 px-3 py-1.5 rounded-xl border border-borderline bg-surface text-sm min-h-[40px]"
          />
          <button
            type="button"
            onClick={handleSearch}
            disabled={searching}
            className="px-3 py-1.5 rounded-xl bg-accent text-white text-xs font-semibold min-h-[40px] flex items-center gap-1"
          >
            <Search className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-2 rounded-xl border border-borderline bg-surface px-3 py-2.5">
        <label className="min-w-[220px] flex-1 text-[11px] font-bold uppercase tracking-wide text-muted">
          Farm coordinates (latitude, longitude)
          <input
            type="text"
            inputMode="decimal"
            value={coordinateQuery}
            onChange={(e) => setCoordinateQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && void handleCoordinateJump()}
            placeholder={`${(farm?.centroid_lat ?? mapCenter[0]).toFixed(5)}, ${(farm?.centroid_lon ?? mapCenter[1]).toFixed(5)}`}
            aria-label="Farm latitude and longitude"
            className="mt-1 block w-full rounded-lg border border-borderline bg-canvas px-3 py-2 text-sm font-medium normal-case"
          />
        </label>
        <button type="button" onClick={() => void handleCoordinateJump()} disabled={savingCoordinates} className="inline-flex min-h-10 items-center gap-2 rounded-xl bg-accent px-3 py-2 text-xs font-bold text-white disabled:opacity-60">
          <LocateFixed className="h-4 w-4" />
          {savingCoordinates ? "Saving…" : "Go to coordinates"}
        </button>
        <span className="basis-full text-xs text-muted">Enter coordinates to center the map; save the boundary to store its exact outline.</span>
      </div>

      {/* Draw Toolbar (Draw mode) */}
      {mode === "draw" && (boundaryDrawingEnabled || plotDrawingEnabled) && (
        <div className="space-y-2 rounded-2xl bg-canvas border border-borderline p-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1.5">
              {boundaryDrawingEnabled && <button
                type="button"
                onClick={() => setDrawTarget("boundary")}
                className={`px-3 py-2 rounded-xl text-xs font-bold min-h-[42px] ${
                  drawTarget === "boundary" ? "bg-ink text-white" : "bg-surface border border-borderline text-ink"
                }`}
              >
                {t("map.draw_target_boundary")}
              </button>}
              {farm?.boundary_geojson && plotDrawingEnabled && (
                <button
                  type="button"
                  onClick={() => setDrawTarget("plot")}
                  className={`px-3 py-2 rounded-xl text-xs font-bold min-h-[42px] ${
                    drawTarget === "plot" ? "bg-ink text-white" : "bg-surface border border-borderline text-ink"
                  }`}
                >
                  {t("map.draw_target_plot")}
                </button>
              )}
            </div>

            <button
              type="button"
              onClick={startPointByPoint}
              className={`px-3 py-2 rounded-xl text-xs font-bold min-h-[44px] inline-flex items-center gap-1.5 ${
                pointDrawActive ? "bg-amber-500 text-white shadow-sm" : "bg-accent text-white"
              }`}
            >
              <MousePointerClick className="w-4 h-4" />
              {t("map.draw_points")}
            </button>

            <button
              type="button"
              onClick={() => startShape("Rectangle")}
              className="px-3 py-2 rounded-xl bg-surface border border-borderline text-ink text-xs font-bold min-h-[44px] inline-flex items-center gap-1.5"
            >
              <Square className="w-4 h-4 text-accent" />
              {t("map.draw_rect")}
            </button>

            {pendingGeojson && (
              <>
                {drawTarget === "plot" && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <input
                      value={plotName}
                      onChange={(e) => setPlotName(e.target.value)}
                      placeholder="Plot Name"
                      className="px-2.5 py-1.5 rounded-xl border border-borderline bg-surface text-xs min-h-[40px] w-28"
                    />
                    <select
                      value={plotCrop}
                      onChange={(e) => setPlotCrop(e.target.value)}
                      className="px-2.5 py-1.5 rounded-xl border border-borderline bg-surface text-xs min-h-[40px]"
                    >
                      {(crops.length ? crops : [{ crop_id: "tomato", display_name: "Tomato" }, { crop_id: "wheat", display_name: "Wheat" }, { crop_id: "cotton", display_name: "Cotton" }, { crop_id: "groundnut", display_name: "Groundnut" }]).map((c) => (
                        <option key={c.crop_id} value={c.crop_id}>
                          {getLocalCropName(c.crop_id, lang) || c.display_name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                <Button onClick={handleSave} disabled={saving} className="text-xs py-2 px-3 min-h-[42px]">
                  <Save className="w-4 h-4" />
                  {saving ? "..." : drawTarget === "boundary" ? t("map.save_boundary") : t("map.assign_crop")}
                </Button>
                <button
                  type="button"
                  onClick={() => {
                    setPendingGeojson(null);
                    localStorage.removeItem(draftKey);
                  }}
                  className="p-2 rounded-xl border border-borderline text-muted hover:text-status-red min-h-[40px]"
                  title="Discard draft shape"
                >
                  <X className="w-4 h-4" />
                </button>
              </>
            )}
          </div>

          {/* Active Point-by-Point Guidance Bar */}
          {pointDrawActive && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-amber-50 border border-amber-300 px-3 py-2 text-xs">
              <span className="font-semibold text-amber-950">
                {t("map.points_hint", { count: draftPoints.length })}
              </span>
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  type="button"
                  disabled={draftPoints.length === 0}
                  onClick={() => setDraftPoints((p) => p.slice(0, -1))}
                  className="px-2.5 py-1.5 rounded-lg bg-surface border border-borderline font-bold text-ink disabled:opacity-40 inline-flex items-center gap-1 min-h-[36px]"
                >
                  <Undo2 className="w-3.5 h-3.5" />
                  {t("map.undo_point")}
                </button>
                <button
                  type="button"
                  disabled={draftPoints.length < 3}
                  onClick={completePointDraw}
                  className="px-3 py-1.5 rounded-lg bg-accent text-white font-bold disabled:opacity-40 inline-flex items-center gap-1 min-h-[36px]"
                >
                  <Check className="w-3.5 h-3.5" />
                  {t("map.finish_shape")}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPointDrawActive(false);
                    setDraftPoints([]);
                  }}
                  className="px-2.5 py-1.5 rounded-lg bg-surface border border-borderline text-muted hover:text-status-red font-bold min-h-[36px]"
                >
                  {t("map.cancel_draw")}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* View Layer Toggles & Patrol Date Slider */}
      {mode === "view" && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-surface border border-borderline cursor-pointer">
              <input type="checkbox" checked={showZones} onChange={(e) => setShowZones(e.target.checked)} className="w-4 h-4 min-h-0 accent-accent" />
              <span>{t("map.health_grid")}</span>
            </label>
            <label className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-surface border border-borderline cursor-pointer">
              <input type="checkbox" checked={showPins} onChange={(e) => setShowPins(e.target.checked)} className="w-4 h-4 min-h-0 accent-accent" />
              <span>{t("map.disease_pins")}</span>
            </label>
            <label className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-surface border border-borderline cursor-pointer">
              <input type="checkbox" checked={showRobotPath} onChange={(e) => setShowRobotPath(e.target.checked)} className="w-4 h-4 min-h-0 accent-accent" />
              <span>{t("map.robot_path")}</span>
            </label>
          </div>
          {onAsOfDateChange && (
            <div className="flex items-center gap-2">
              <span className="text-muted font-medium">{t("zones.date_slider")}:</span>
              <input
                type="date"
                value={asOfDate}
                onChange={(e) => onAsOfDateChange(e.target.value)}
                className="px-2 py-1 rounded-xl border border-borderline bg-surface text-xs min-h-[36px]"
              />
            </div>
          )}
        </div>
      )}

      {errorMsg && (
        <div className="rounded-xl bg-red-50 border border-status-red/30 px-3 py-2 text-xs text-red-900 font-medium">
          {errorMsg}
        </div>
      )}

      {/* Main Leaflet Canvas + Side Cell Inspector */}
      <div className="relative rounded-[18px] overflow-hidden border border-borderline bg-slate-900">
        <div ref={containerRef} className={`w-full ${heightClass} z-0`} />

        {/* Area Live Overlay Pill */}
        {previewArea && (
          <div className="absolute bottom-3 left-3 z-[400] rounded-xl bg-ink/85 text-white backdrop-blur-sm px-3 py-2 text-xs space-y-0.5 pointer-events-none">
            <div className="font-bold">
              {previewArea.acres} {t("map.acres")} • {previewArea.hectares} {t("map.hectares")} • {previewArea.guntha} {t("map.guntha")}
            </div>
            <div className="text-[10px] text-white/75">{t("map.satellite_caveat")}</div>
          </div>
        )}

        {/* Selected Cell Side Drawer */}
        {(selectedCell || cellLoading) && (
          <div className="absolute top-3 right-3 bottom-3 w-72 max-w-[88%] z-[450] rounded-2xl bg-surface/95 backdrop-blur-md border border-borderline shadow-xl p-4 overflow-y-auto space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-muted">{t("zones.cell_inspector")}</span>
              <button
                type="button"
                onClick={() => setSelectedCell(null)}
                className="p-1 rounded-lg hover:bg-canvas min-h-[32px]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            {cellLoading ? (
              <div className="text-sm text-muted py-6 text-center">...</div>
            ) : (
              selectedCell && (
                <>
                  <div className="flex items-center justify-between">
                    <span
                      className="px-2.5 py-1 rounded-full text-xs font-bold text-white uppercase"
                      style={{ backgroundColor: ZONE_COLORS[selectedCell.status?.status || "grey"] }}
                    >
                      {t(`zones.${selectedCell.status?.status || "grey"}`)}
                    </span>
                    <ProvenanceBadge source={selectedCell.status?.source || "computed"} timestamp={selectedCell.status?.last_observed_at} />
                  </div>
                  <div className="text-xs text-muted">
                    ({selectedCell.cell?.row}, {selectedCell.cell?.col}) • {selectedCell.status?.leaf_state} • {selectedCell.status?.soil_state}
                  </div>
                  <div className="space-y-1">
                    <div className="text-xs font-bold text-ink">{t("zones.reasons")}</div>
                    <ul className="text-xs text-muted space-y-1 list-disc pl-4">
                      {(selectedCell.status?.reasons || []).map((r: string, idx: number) => (
                        <li key={idx}>{r}</li>
                      ))}
                    </ul>
                  </div>
                  {selectedCell.readings?.length > 0 && (
                    <div className="space-y-1 pt-2 border-t border-borderline">
                      <div className="text-xs font-bold text-ink">{t("zones.readings")}</div>
                      {selectedCell.readings.slice(0, 3).map((rd: any, i: number) => (
                        <div key={i} className="text-[11px] bg-canvas rounded-lg p-2 border border-borderline/60">
                          {rd.soil_moisture_raw} • {rd.air_temp_c}°C • {rd.humidity_pct}%
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )
            )}
          </div>
        )}
      </div>

      {/* Selected Plot Actions (Split, Update Crop, Delete) */}
      {mode === "draw" && selectedPlot && (
        <Card className="bg-canvas/70 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="font-bold text-ink">
                {selectedPlot.name} ({selectedPlot.area_conversions?.acres ?? ""} {t("map.acres")})
              </div>
            </div>
            {onDeletePlot && (
              <button
                type="button"
                onClick={async () => {
                  await onDeletePlot(selectedPlot.id);
                  setSelectedPlotId("");
                }}
                className="px-3 py-1.5 rounded-xl bg-red-50 text-status-red border border-status-red/30 text-xs font-bold min-h-[38px] inline-flex items-center gap-1"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Delete
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
            <select
              value={plotCrop}
              onChange={(e) => setPlotCrop(e.target.value)}
              className="px-3 py-2 rounded-xl border border-borderline bg-surface text-sm min-h-[42px]"
            >
              {crops.map((c) => (
                <option key={c.crop_id} value={c.crop_id}>
                  {getLocalCropName(c.crop_id, lang) || c.display_name}
                </option>
              ))}
            </select>
            <input
              type="date"
              value={plotSowing}
              onChange={(e) => setPlotSowing(e.target.value)}
              className="px-3 py-2 rounded-xl border border-borderline bg-surface text-sm min-h-[42px]"
            />
            {onUpdatePlot && (
              <Button
                variant="secondary"
                onClick={() => onUpdatePlot(selectedPlot.id, { crop_id: plotCrop, sowing_date: plotSowing || null, name: plotName })}
                className="text-xs py-2 min-h-[42px]"
              >
                <Sparkles className="w-4 h-4" />
                {t("map.assign_crop")}
              </Button>
            )}
            {onSplitPlot && (
              <div className="flex items-center gap-1.5">
                <button type="button" onClick={() => { setPendingSplitLine(null); setSplitLineMode(true); (mapRef.current as any)?.pm?.enableDraw("Line", { snappable: true }); }} className="px-3 py-2 rounded-xl border border-borderline bg-surface text-xs font-bold min-h-[42px]">Cut with line</button>
                {pendingSplitLine && <button type="button" onClick={async () => { await onSplitPlot(selectedPlot.id, 0, 0, pendingSplitLine); setPendingSplitLine(null); }} className="px-3 py-2 rounded-xl bg-accent text-white text-xs font-bold min-h-[42px]">Apply cut</button>}
                <input
                  type="number"
                  min={1}
                  max={4}
                  value={splitRows}
                  onChange={(e) => setSplitRows(Number(e.target.value))}
                  className="w-12 px-2 py-2 rounded-xl border border-borderline bg-surface text-xs min-h-[42px]"
                />
                <span className="text-xs text-muted">x</span>
                <input
                  type="number"
                  min={1}
                  max={4}
                  value={splitCols}
                  onChange={(e) => setSplitCols(Number(e.target.value))}
                  className="w-12 px-2 py-2 rounded-xl border border-borderline bg-surface text-xs min-h-[42px]"
                />
                <button
                  type="button"
                  onClick={() => onSplitPlot(selectedPlot.id, splitRows, splitCols)}
                  className="px-3 py-2 rounded-xl bg-ink text-white text-xs font-bold min-h-[42px] inline-flex items-center gap-1"
                >
                  <Grid2x2 className="w-3.5 h-3.5" />
                  Split
                </button>
              </div>
            )}
          </div>
        </Card>
      )}

      {/* Legend Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <div className="flex flex-wrap items-center gap-3">
          {(["green", "yellow", "red", "grey"] as const).map((st) => (
            <span key={st} className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-sm inline-block" style={{ backgroundColor: ZONE_COLORS[st] }} />
              <span>{t(`zones.${st}`)}</span>
            </span>
          ))}
        </div>
        <span className="text-[11px]">{t("map.satellite_caveat")}</span>
      </div>
    </div>
  );
}
