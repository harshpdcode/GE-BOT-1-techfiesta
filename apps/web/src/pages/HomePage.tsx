import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  Bot,
  Calculator,
  Calendar,
  Camera,
  CloudRain,
  Droplets,
  FlaskConical,
  LogIn,
  MapPin,
  Navigation,
  Play,
  RefreshCw,
  ShieldAlert,
  Sprout,
  UserPlus,
  Volume2,
} from "lucide-react";
import { api } from "../lib/api";
import { listQueuedScans, syncQueuedScans } from "../lib/offlineQueue";
import { speakText } from "../lib/voice";
import { useAppPrefs } from "../AppContext";
import { getLocalCropName } from "../lib/cropNames";
import { Button, Card, EmptyStateIllustration, ExpandableCard, ProvenanceBadge, Skeleton, StatusPill } from "../components/ui/Primitives";
import { LanguagePicker } from "../components/ui/LanguagePicker";
import { FarmMapEditor } from "../components/map/FarmMapEditor";

export function HomePage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const {
    user,
    loadingUser,
    languagePicked,
    markLanguagePicked,
    lang,
    includeSimulated,
    sharedDemo,
    activeFarmId,
    setActiveFarmId,
    activePlotId,
    setActivePlotId,
  } = useAppPrefs();

  const [queueCount, setQueueCount] = useState(0);
  const [syncing, setSyncing] = useState(false);
  const [dash, setDash] = useState<any>(null);
  const [asOfDate, setAsOfDate] = useState("");
  const [cells, setCells] = useState<any[]>([]);
  const [loadingDash, setLoadingDash] = useState(false);
  const [patrolMsg, setPatrolMsg] = useState("");
  const [expandedGlance, setExpandedGlance] = useState<string | null>(null);

  useEffect(() => {
    listQueuedScans().then((items) => setQueueCount(items.length)).catch(() => {});
  }, []);

  const loadDashboard = async () => {
    if (!user) return;
    setLoadingDash(true);
    try {
      const data = await api.farmerDashboard({
        farm_id: activeFarmId || undefined,
        plot_id: activePlotId || undefined,
        language: lang,
        include_simulated: includeSimulated,
      });
      setDash(data);
      if (data?.active_farm?.id && data.active_farm.id !== activeFarmId) {
        setActiveFarmId(data.active_farm.id);
      }
      const chosenPlotId = activePlotId || data?.active_plot_id || data?.plots?.[0]?.id || "";
      if (chosenPlotId && chosenPlotId !== activePlotId) {
        setActivePlotId(chosenPlotId);
      }
      if (chosenPlotId) {
        const cRes = await api.plotCells(chosenPlotId, asOfDate || undefined).catch(() => null);
        if (cRes?.cells) setCells(cRes.cells);
      } else {
        setCells([]);
      }
    } catch {
      // ignore
    } finally {
      setLoadingDash(false);
    }
  };

  useEffect(() => {
    if (user) {
      loadDashboard();
    }
  }, [user, activeFarmId, activePlotId, lang, includeSimulated, asOfDate, sharedDemo.enabled]);

  useEffect(() => {
    const refresh = () => { void loadDashboard(); };
    window.addEventListener("gebot-refresh", refresh);
    return () => window.removeEventListener("gebot-refresh", refresh);
  }, [user, activeFarmId, activePlotId, lang, includeSimulated, asOfDate, sharedDemo.enabled]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const { synced, remaining } = await syncQueuedScans();
      setQueueCount(remaining);
      if (synced.length > 0) {
        nav(`/result/${synced[0].id}`, { state: { result: synced[0] } });
      }
    } finally {
      setSyncing(false);
    }
  };

  const handleStartPatrol = async () => {
    if (!dash?.active_farm?.id) return;
    try {
      const res = await api.startPatrol(dash.active_farm.id);
      setPatrolMsg(`Patrol planned (${res.planned_points?.length || 0} inspection points).`);
      loadDashboard();
    } catch (e: any) {
      setPatrolMsg(e.message || "Could not start patrol");
    }
  };

  const handleRequestVisit = async () => {
    try {
      await api.createServiceRequest({
        farm_id: dash?.active_farm?.id || null,
        request_type: "robot_visit",
        notes: "Requested from farmer dashboard",
      });
      setPatrolMsg("GE-BOT-1 visit request submitted to your district operator.");
    } catch (e: any) {
      setPatrolMsg(e.message || "Request failed");
    }
  };

  if (!languagePicked) {
    return (
      <div className="max-w-3xl mx-auto py-4 space-y-6">
        <div className="space-y-1">
          <h1 className="text-3xl font-bold text-ink">{t("lang_picker.title")}</h1>
          <p className="text-muted">{t("lang_picker.subtitle")}</p>
        </div>
        <LanguagePicker onPicked={() => markLanguagePicked()} />
        <Button className="w-full text-lg" onClick={markLanguagePicked}>
          {t("lang_picker.continue")} <ArrowRight className="w-5 h-5" />
        </Button>
      </div>
    );
  }

  if (!loadingUser && !user) {
    return (
      <div className="max-w-3xl mx-auto py-6 space-y-6">
        <Card className="space-y-5 bg-surface">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-accent-soft text-accent-deep text-xs font-bold">
            <Sprout className="w-4 h-4" />
            GE-BOT-1 • Go Earth Smart Robotics
          </div>
          <h1 className="text-3xl font-bold text-ink leading-tight">{t("home.hero_title")}</h1>
          <p className="text-muted">{t("home.hero_sub")}</p>
          <div className="flex flex-wrap gap-3">
            <Button onClick={() => nav("/login")}>
              <LogIn className="w-5 h-5" />
              {t("auth.login_btn")}
            </Button>
            <Button variant="secondary" onClick={() => nav("/register")}>
              <UserPlus className="w-5 h-5" />
              {t("auth.register_btn")}
            </Button>
            <Button variant="secondary" onClick={() => nav("/scan")}>
              <Camera className="w-5 h-5" />
              {t("home.start_scan")}
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  if (loadingDash && !dash) {
    return <section className="space-y-4" role="status" aria-label="Loading farm dashboard">
      <Skeleton className="h-20 rounded-2xl" />
      <div className="grid grid-cols-2 items-start gap-3 xl:grid-cols-4">{[0, 1, 2, 3].map((item) => <Skeleton key={item} className="h-24 rounded-2xl" />)}</div>
      <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr]"><Skeleton className="h-80 rounded-2xl" /><Skeleton className="h-80 rounded-2xl" /></div>
      <div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-52 rounded-2xl" /><Skeleton className="h-52 rounded-2xl" /></div>
    </section>;
  }

  const farms = dash?.farms || [];
  const activeFarm = dash?.active_farm || null;
  const plots = dash?.plots || [];
  const activePlot = plots.find((p: any) => p.id === (activePlotId || dash?.active_plot_id)) || plots[0] || null;
  const robot = dash?.robot || null;
  const patrolSummary = dash?.patrol_summary || {};
  const weather = dash?.weather_and_wind || null;
  const soil = dash?.soil_snapshot || {};
  const shc = soil.soil_health_card || null;
  const needsAttention = dash?.needs_attention || [];
  const cropCalendar = dash?.crop_calendar || null;
  const nearbyOutbreaks = dash?.nearby_anonymized_outbreaks || [];
  const expertCases = dash?.expert_cases || [];
  const nextCropTop = dash?.latest_next_crop?.top_3?.[0] || null;
  const latestPlan = dash?.latest_fertilizer_plan || null;
  const activity = [
    ...(dash?.patrol_history || []).map((item: any) => ({ ...item, kind: "patrol", at: item.started_at })),
    ...(dash?.recent_scans || []).map((item: any) => ({ ...item, kind: "scan", at: item.created_at })),
  ].filter((item: any) => item.at).sort((a: any, b: any) => new Date(b.at).getTime() - new Date(a.at).getTime()).slice(0, 8);

  const locationLine = activeFarm
    ? [activeFarm.village, activeFarm.taluka, activeFarm.district].filter(Boolean).join(", ")
    : "";

  const glanceDetails = {
    robot: robot ? <div className="space-y-1">{robot.name} · {robot.serial}<br/>Firmware: {robot.firmware || "—"}<br/>Mode: {robot.mode || "—"}<br/>Last seen: {robot.last_seen_at || "—"}</div> : <Button variant="secondary" onClick={handleRequestVisit}>{t("dashboard.request_visit")}</Button>,
    weather: <div className="space-y-3"><ProvenanceBadge source={weather?.source || "external_api"} timestamp={weather?.fetched_at}/><div className="grid grid-cols-2 gap-2 text-center text-xs sm:grid-cols-5">{(weather?.forecast_5d || []).slice(0,5).map((d:any)=><div key={d.date} className="rounded-xl bg-canvas p-2"><div>{d.date.slice(5)}</div><strong>{d.temp_max_c}°</strong><div>{d.rain_prob_pct ?? 0}% rain</div></div>)}</div><div className="flex items-center gap-2"><Navigation className="h-4 w-4 shrink-0 text-status-blue" style={{transform:`rotate(${weather?.current?.wind_dir_deg || 0}deg)`}}/> Wind direction {weather?.current?.wind_dir_deg ?? "—"}° · Crop risk: {weather?.disease_weather_risk?.risk_level || "not evaluated"}</div><a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className="underline">Weather data by Open-Meteo.com</a></div>,
    health: <div>Unknown cells: {dash?.demo_farm_health && sharedDemo.enabled ? dash.demo_farm_health.unknown : cells.filter(c=>c.status==="grey").length} · Last patrol: {patrolSummary.last_patrol_at?.slice(0,10) || "—"}</div>,
    attention: needsAttention[0] ? <div className="space-y-1"><strong className="block text-ink">{needsAttention[0].top_threat_id || needsAttention[0].decision_state || "Needs review"}</strong><span>{getLocalCropName(needsAttention[0].crop_id, lang) || "Crop not recorded"}</span><span className="block text-xs">{needsAttention[0].created_at?.slice(0, 10) || ""}</span></div> : <div>No current items</div>,
    stage: <div>Days since sowing: {cropCalendar?.days_since_sowing ?? "—"} · Estimated harvest: {cropCalendar?.estimated_harvest_date || "—"}</div>,
    soil: <div>Soil Health Card: {shc ? `Updated ${shc.sample_date}` : "Not entered"}</div>,
  };
  const glanceTitle: Record<string, string> = {
    robot: t("dashboard.robot_status"),
    health: "Farm health",
    weather: t("dashboard.weather_wind"),
    attention: "Needs attention",
    stage: "Crop stage",
    soil: "Soil snapshot",
  };

  return (
    <div className="space-y-5">
      {queueCount > 0 && (
        <Card className="border-status-amber/60 bg-amber-50 flex flex-wrap items-center justify-between gap-3">
          <div className="font-semibold text-amber-950">
            {queueCount} {t("home.offline_queued")}
          </div>
          <Button variant="secondary" onClick={handleSync} disabled={syncing}>
            <RefreshCw className={`w-4 h-4 ${syncing ? "animate-spin" : ""}`} />
            {t("home.sync_now")}
          </Button>
        </Card>
      )}

      {/* Top Farm & Plot Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-surface border border-borderline rounded-[16px] p-3.5 shadow-sm overflow-hidden">
        <div className="flex flex-wrap items-center gap-2.5 w-full lg:w-auto min-w-0">
          <div className="w-full sm:w-auto min-w-0">
            <div className="text-[10px] font-bold uppercase text-muted">{t("dashboard.farm_switcher")}</div>
            <select
              value={activeFarm?.id || ""}
              onChange={(e) => {
                setActiveFarmId(e.target.value);
                setActivePlotId("");
              }}
              className="mt-0.5 w-full sm:w-auto max-w-full px-3 py-1.5 rounded-xl border border-borderline bg-canvas text-sm font-bold min-h-[40px] truncate"
            >
              {farms.map((f: any) => (
                <option key={f.id} value={f.id}>
                  {f.name} ({f.district})
                </option>
              ))}
            </select>
          </div>
          {plots.length > 0 && (
            <div className="w-full sm:w-auto min-w-0">
              <div className="text-[10px] font-bold uppercase text-muted">{t("dashboard.plot_switcher")}</div>
              <select
                value={activePlot?.id || ""}
                onChange={(e) => setActivePlotId(e.target.value)}
                className="mt-0.5 w-full sm:w-auto max-w-full px-3 py-1.5 rounded-xl border border-borderline bg-canvas text-sm font-semibold min-h-[40px] truncate"
              >
                {plots.map((p: any) => (
                  <option key={p.id} value={p.id}>
                    {p.name} — {getLocalCropName(p.crop_id, lang)} ({p.area_conversions?.acres ?? ""} {t("map.acres")})
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" onClick={() => nav("/scan")} className="text-xs py-2 min-h-[42px]">
            <Camera className="w-4 h-4 text-accent" />
            {t("dashboard.scan_leaf")}
          </Button>
          {activeFarm && (
            <Button onClick={handleStartPatrol} className="text-xs py-2 min-h-[42px]">
              <Play className="w-4 h-4" />
              {t("dashboard.start_patrol")}
            </Button>
          )}
        </div>
      </div>

      {patrolMsg && (
        <div className="rounded-xl bg-accent-soft border border-accent/30 px-3.5 py-2 text-xs font-semibold text-accent-deep">
          {patrolMsg}
        </div>
      )}

      <section aria-label="Farm at a glance" className="grid grid-cols-2 items-start gap-3 xl:grid-cols-4">
        <ExpandableCard title={t("dashboard.robot_status")} className="order-1" icon={<Bot className="h-5 w-5 text-accent"/>} open={expandedGlance === "robot"} onToggle={() => setExpandedGlance(expandedGlance === "robot" ? null : "robot")} value={robot ? `${robot.battery_pct != null ? `${robot.battery_pct}%` : robot.battery_v != null && robot.battery_min_v != null && robot.battery_max_v > robot.battery_min_v ? `${Math.max(0,Math.min(100,Math.round((robot.battery_v-robot.battery_min_v)/(robot.battery_max_v-robot.battery_min_v)*100)))}%` : "—"} · ${robot.status || "offline"}` : t("dashboard.no_robot")} />
        <ExpandableCard title={t("dashboard.weather_wind")} className="order-3" icon={<CloudRain className="h-5 w-5 text-status-blue"/>} open={expandedGlance === "weather"} onToggle={() => setExpandedGlance(expandedGlance === "weather" ? null : "weather")} value={weather?.current ? `${weather.current.temp_c}°C, RH ${weather.current.humidity_pct ?? "—"}% | Rain ${weather.current.precip_mm ?? 0} mm | Wind ${weather.current.wind_speed_kmh ?? "—"} km/h, Gusts ${weather.current.wind_gusts_kmh ?? "—"} km/h` : "—"} />
        <ExpandableCard title="Farm health" className="order-2" icon={<MapPin className="h-5 w-5 text-accent"/>} open={expandedGlance === "health"} onToggle={() => setExpandedGlance(expandedGlance === "health" ? null : "health")} value={dash?.demo_farm_health && sharedDemo.enabled ? `${dash.demo_farm_health.healthy} healthy · ${dash.demo_farm_health.watch} to watch` : `${cells.filter(c=>c.status==="green").length} healthy · ${cells.filter(c=>c.status==="yellow"||c.status==="red").length} to watch`} />
        <ExpandableCard title="Needs attention" className="order-4" icon={<AlertTriangle className="h-5 w-5 text-status-amber"/>} open={expandedGlance === "attention"} onToggle={() => setExpandedGlance(expandedGlance === "attention" ? null : "attention")} value={`${needsAttention.length} items`} />
        <ExpandableCard title="Crop stage" className="order-5" icon={<Sprout className="h-5 w-5 text-accent"/>} open={expandedGlance === "stage"} onToggle={() => setExpandedGlance(expandedGlance === "stage" ? null : "stage")} value={cropCalendar?.stage || "—"} />
        <ExpandableCard title="Soil snapshot" className="order-6" icon={<Droplets className="h-5 w-5 text-status-blue"/>} open={expandedGlance === "soil"} onToggle={() => setExpandedGlance(expandedGlance === "soil" ? null : "soil")} value={soil.robot_reading?.soil_moisture_pct != null ? `${soil.robot_reading.soil_moisture_pct}% moisture` : "No recent reading"} />
      </section>
      <AnimatePresence initial={false} mode="wait">
        {expandedGlance && <motion.div key={expandedGlance} initial={{ opacity: 0, y: -8, height: 0 }} animate={{ opacity: 1, y: 0, height: "auto" }} exit={{ opacity: 0, y: -6, height: 0 }} transition={{ duration: 0.2 }} className="overflow-hidden rounded-[20px] border border-borderline bg-surface px-4 py-3 text-sm text-muted shadow-sm sm:px-5">
          <div className="mb-2 text-xs font-bold uppercase tracking-wide text-muted">{glanceTitle[expandedGlance]}</div>
          {glanceDetails[expandedGlance as keyof typeof glanceDetails]}
        </motion.div>}
      </AnimatePresence>

      {/* Row 1 (12-col): 8-col Hero Map + 4-col Robot & Patrol Stack */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Card className="lg:col-span-8 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-bold text-lg text-ink flex items-center gap-2">
                <MapPin className="w-5 h-5 text-accent" />
                {activeFarm ? `${activeFarm.name} — ${t("dashboard.zone_map_title")}` : t("dashboard.zone_map_title")}
              </h2>
              {activeFarm && (
                <p className="text-xs text-muted">
                  {locationLine} • {activeFarm.area_conversions?.acres ?? ""} {t("map.acres")}
                </p>
              )}
            </div>
            <div className="flex items-center gap-2">
              {patrolSummary.last_source && <ProvenanceBadge source={patrolSummary.last_source} />}
              <Link to="/fields" className="text-xs font-bold text-accent hover:underline">
                {t("map.edit_map_link")}
              </Link>
            </div>
          </div>

          {!activeFarm?.boundary_geojson ? (
            <EmptyStateIllustration
              title={t("dashboard.empty_map")}
              description="Draw your boundary rectangle or polygon on satellite imagery to start monitoring."
              action={
                <Button onClick={() => nav("/fields")} className="text-xs">
                  Open Map Editor
                </Button>
              }
            />
          ) : (
            <FarmMapEditor
              mode="view"
              farm={activeFarm}
              plots={plots}
              cells={cells}
              asOfDate={asOfDate}
              onAsOfDateChange={setAsOfDate}
              heightClass="h-[360px]"
            />
          )}
        </Card>

        <div className="lg:col-span-4 space-y-4">
          {/* Card 2: Robot Status */}
          <Card className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-ink flex items-center gap-2">
                <Bot className="w-5 h-5 text-accent" />
                {t("dashboard.robot_status")}
              </h3>
              {robot ? (
                <StatusPill
                  tone={robot.status === "online" ? "healthy" : "unknown"}
                  label={robot.status === "online" ? t("dashboard.robot_online") : t("dashboard.robot_offline")}
                />
              ) : (
                <ProvenanceBadge source="computed" />
              )}
            </div>
            {robot ? (
              <div className="space-y-2 text-xs">
                <div className="flex justify-between"><span className="text-muted">{t("dashboard.unit_label")}</span><strong>{robot.name} ({robot.serial})</strong></div>
                <div className="flex justify-between"><span className="text-muted">{t("dashboard.firmware_label")}</span><strong>{robot.firmware || "v2.4.1"}</strong></div>
                <div className="flex justify-between"><span className="text-muted">{t("dashboard.battery_label")}</span><strong>{robot.battery_v ? `${robot.battery_v} V` : "—"}</strong></div>
                <div className="flex justify-between"><span className="text-muted">{t("dashboard.mode_label")}</span><strong>{robot.mode || "IDLE"}</strong></div>
                <div className="flex justify-between"><span className="text-muted">{t("dashboard.last_seen_label")}</span><span>{robot.last_seen_at ? robot.last_seen_at.slice(0, 16).replace("T", " ") : "—"}</span></div>
              </div>
            ) : (
              <EmptyStateIllustration
                icon="robot"
                title={t("dashboard.no_robot")}
                description={t("dashboard.request_visit")}
                action={<Button variant="secondary" onClick={handleRequestVisit} className="text-xs py-2">{t("dashboard.request_visit")}</Button>}
              />
            )}
          </Card>

          {/* Card 3: Patrol Summary */}
          <Card className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-ink">{t("dashboard.patrol_summary")}</h3>
              {patrolSummary.last_source && <ProvenanceBadge source={patrolSummary.last_source} />}
            </div>
            {patrolSummary.last_patrol_at ? (
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="rounded-xl bg-canvas p-2.5 border border-borderline/60">
                  <div className="text-muted">{t("dashboard.last_patrol")}</div>
                  <div className="font-bold text-ink">{patrolSummary.last_patrol_at.slice(0, 10)}</div>
                </div>
                <div className="rounded-xl bg-canvas p-2.5 border border-borderline/60">
                  <div className="text-muted">{t("dashboard.cells_covered")}</div>
                  <div className="font-bold text-ink">{patrolSummary.last_cells_covered || 0}</div>
                </div>
                <div className="rounded-xl bg-canvas p-2.5 border border-borderline/60">
                  <div className="text-muted">{t("dashboard.distance_label")}</div>
                  <div className="font-bold text-ink">{Math.round(patrolSummary.last_distance_m || 0)} m</div>
                </div>
                <div className="rounded-xl bg-canvas p-2.5 border border-borderline/60">
                  <div className="text-muted">{t("dashboard.total_patrols")}</div>
                  <div className="font-bold text-ink">{patrolSummary.patrols_count || 0}</div>
                </div>
              </div>
            ) : (
              <p className="text-xs text-muted">{t("dashboard.empty_patrol")}</p>
            )}
          </Card>
        </div>
      </div>

      <Card className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-bold text-ink"><Calendar className="h-5 w-5 text-accent" />{t("dashboard.activity_title")}</h2>
          <span className="text-xs text-muted">{activePlot?.name || activeFarm?.name || ""}</span>
        </div>
        {activity.length === 0 ? <p className="text-sm text-muted">{t("dashboard.no_activity")}</p> : <ol className="relative space-y-2 border-l border-borderline pl-4">
          {activity.map((item: any) => <li key={`${item.kind}-${item.id}`} className="relative rounded-xl bg-canvas p-3">
            <span className="absolute -left-[1.34rem] top-4 h-2.5 w-2.5 rounded-full border-2 border-surface bg-accent" />
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0"><div className="text-xs font-bold uppercase tracking-wide text-accent">{item.kind === "patrol" ? t("dashboard.patrol_event") : t("dashboard.scan_event")}</div>
                <div className="mt-1 font-semibold text-ink">{item.kind === "patrol" ? `${item.status || "completed"} · ${Math.round(item.distance_m || 0)} m · ${item.cells_covered || 0} cells` : `${getLocalCropName(item.crop_id, lang) || item.crop_id || "Crop"} · ${item.top_threat_id || item.decision_state}`}</div>
                <div className="mt-1 text-xs text-muted">{new Date(item.at).toLocaleString()}</div></div>
              <ProvenanceBadge source={item.source || (item.kind === "patrol" ? "robot" : "computed")} timestamp={item.at} />
            </div>
          </li>)}
        </ol>}
      </Card>

      {/* Soil and alerts follow the compact, expandable glance strip. */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-ink flex items-center gap-2">
              <FlaskConical className="w-5 h-5 text-accent" />
              {t("dashboard.soil_snapshot")}
            </h3>
            <Link to="/soil" className="text-xs font-bold text-accent hover:underline">
              {t("dashboard.edit_shc")} →
            </Link>
          </div>
          {soil.robot_reading ? (
            <div className="rounded-xl bg-canvas p-2.5 border border-borderline/60 flex items-center justify-between text-xs">
              <div>
                <div className="font-bold text-ink">
                  Moisture: {soil.robot_reading.soil_moisture_pct ? `${soil.robot_reading.soil_moisture_pct}%` : `Raw ${soil.robot_reading.soil_moisture_raw} (uncalibrated)`}
                </div>
                <div className="text-muted">Air {soil.robot_reading.air_temp_c}°C • RH {soil.robot_reading.humidity_pct}%</div>
              </div>
              <ProvenanceBadge source={soil.robot_reading.provenance || "measured_by_robot"} />
            </div>
          ) : (
            <div className="text-xs text-muted flex items-center gap-1.5">
              <Droplets className="w-4 h-4 text-status-blue" />
              {t("dashboard.no_moisture_yet")}
            </div>
          )}

          {shc ? (
            <div className="space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-muted">{t("dashboard.shc_date")}: {shc.sample_date}</span>
                <ProvenanceBadge source="entered_by_user" />
              </div>
              <div className="grid grid-cols-3 gap-1.5">
                <div className="rounded-lg bg-canvas px-2 py-1 border border-borderline">N: <strong>{shc.n_kg_ha}</strong></div>
                <div className="rounded-lg bg-canvas px-2 py-1 border border-borderline">P: <strong>{shc.p_kg_ha}</strong></div>
                <div className="rounded-lg bg-canvas px-2 py-1 border border-borderline">K: <strong>{shc.k_kg_ha}</strong></div>
                <div className="rounded-lg bg-canvas px-2 py-1 border border-borderline">pH: <strong>{shc.ph}</strong></div>
                <div className="rounded-lg bg-canvas px-2 py-1 border border-borderline">EC: <strong>{shc.ec_dsm}</strong></div>
                <div className="rounded-lg bg-canvas px-2 py-1 border border-borderline">OC: <strong>{shc.oc_pct}%</strong></div>
              </div>
            </div>
          ) : (
            <div className="text-xs text-muted">Enter your Soil Health Card to unlock calibrated NPK & organic plans.</div>
          )}
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-ink flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-status-red" />
              {t("dashboard.needs_attention")}
            </h3>
            <Button
              variant="ghost"
              onClick={() =>
                speakText(
                  needsAttention.length
                    ? `${needsAttention.length} issues found. ${needsAttention[0].top_threat_id || needsAttention[0].decision_state}`
                    : t("dashboard.empty_attention"),
                  lang
                )
              }
              className="px-2 py-1 min-h-[34px] text-xs"
            >
              <Volume2 className="w-4 h-4" />
            </Button>
          </div>
          {needsAttention.length === 0 ? (
            <EmptyStateIllustration icon="healthy" title={t("dashboard.all_clear")} description={t("dashboard.empty_attention")} />
          ) : (
            <div className="space-y-2.5 max-h-60 overflow-y-auto">
              {needsAttention.map((item: any) => (
                <div key={item.scan_id} className="rounded-xl bg-canvas border border-borderline p-3 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-ink uppercase">{item.top_threat_id || item.decision_state}</span>
                    <StatusPill tone={item.decision_state} label={item.severity?.bucket || item.decision_state} />
                  </div>
                  <div className="text-muted">{getLocalCropName(item.crop_id, lang) || "—"}</div>
                  <div className="flex items-center justify-between pt-1">
                    <ProvenanceBadge source={item.source || "phone"} />
                    <Link to={`/result/${item.scan_id}`} className="font-bold text-accent hover:underline">
                      {t("dashboard.open_full")} →
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Row 3 (12-col): Next Crop + Organic Plan + Crop Calendar + Alerts */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-sm text-ink">{t("dashboard.next_crop_card")}</h3>
            <ProvenanceBadge source="computed" />
          </div>
          {nextCropTop ? (
            <div className="space-y-1.5 text-xs">
              <div className="text-lg font-bold text-accent">{nextCropTop.name}</div>
              <div className="text-muted">Score: <strong>{nextCropTop.score}/100</strong> • {nextCropTop.sowing_window}</div>
              <p className="text-muted line-clamp-2">{nextCropTop.why?.[0]}</p>
              <Link to="/rotation" className="inline-block font-bold text-accent hover:underline pt-1">
                {t("dashboard.open_full")} →
              </Link>
            </div>
          ) : (
            <div className="text-xs text-muted">
              Add a plot to view rule-based rotation choices.{" "}
              <Link to="/rotation" className="font-bold text-accent hover:underline">Open →</Link>
            </div>
          )}
        </Card>

        <Card className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-sm text-ink flex items-center gap-1.5">
              <Calculator className="w-4 h-4 text-accent" />
              {t("dashboard.fertilizer_card")}
            </h3>
            <ProvenanceBadge source="computed" />
          </div>
          {latestPlan?.totals ? (
            <div className="space-y-1.5 text-xs">
              <div className="text-lg font-bold text-ink">{latestPlan.totals.cost_formatted}</div>
              <div className="text-muted">{latestPlan.totals.bags} • {latestPlan.totals.kg} kg</div>
            </div>
          ) : (
            <p className="text-xs text-muted">{t("dashboard.fertilizer_empty")}</p>
          )}
          <Link to="/fertilizer" className="inline-block text-xs font-bold text-accent hover:underline pt-1">
            {t("dashboard.open_full")} →
          </Link>
        </Card>

        <Card className="space-y-2.5">
          <h3 className="font-bold text-sm text-ink flex items-center gap-1.5">
            <Calendar className="w-4 h-4 text-status-amber" />
            {t("dashboard.crop_calendar")}
          </h3>
          {cropCalendar ? (
            <div className="space-y-1 text-xs">
              <div className="text-base font-bold text-ink">{getLocalCropName(cropCalendar.crop_id, lang)}</div>
              <div>{t("dashboard.stage_label")}: <strong className="text-accent">{t(`scan.stages.${cropCalendar.stage}`, { defaultValue: cropCalendar.stage })}</strong></div>
              <div className="text-muted">{t("dashboard.days_sown")}: {cropCalendar.days_since_sowing ?? "—"} / {cropCalendar.expected_duration_days}d</div>
              <div className="text-muted">{t("dashboard.est_harvest")}: {cropCalendar.expected_harvest_date || "—"}</div>
            </div>
          ) : (
            <p className="text-xs text-muted">{t("dashboard.plot_switcher")}</p>
          )}
        </Card>

        <Card className="space-y-2.5">
          <h3 className="font-bold text-sm text-ink flex items-center gap-1.5">
            <Bell className="w-4 h-4 text-status-red" />
            {t("dashboard.alerts_nearby")}
          </h3>
          {nearbyOutbreaks.length === 0 && expertCases.length === 0 ? (
            <p className="text-xs text-muted">{t("dashboard.no_alerts")}</p>
          ) : (
            <div className="space-y-1.5 text-xs">
              {nearbyOutbreaks.map((ob: any, i: number) => (
                <div key={i} className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1.5 text-amber-900 flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                  <span>{ob.count} anonymised cases of {ob.threat_id} ({ob.distance_band})</span>
                </div>
              ))}
              {expertCases.slice(0, 2).map((ec: any) => (
                <div key={ec.id} className="rounded-lg bg-canvas border border-borderline px-2.5 py-1.5">
                  <strong className="text-ink">Case {ec.status}:</strong> {ec.expert_reply || "Awaiting KVK agronomist review"}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
