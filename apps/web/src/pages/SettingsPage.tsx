import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useAppPrefs } from "../AppContext";
import { LanguagePicker } from "../components/ui/LanguagePicker";
import { Button, Card, Skeleton } from "../components/ui/Primitives";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { Bot, RefreshCw, Send, Wifi } from "lucide-react";

const ROBOT_COMMANDS = [
  ["start_patrol", "Start patrol"],
  ["pause_patrol", "Pause patrol"],
  ["resume_patrol", "Resume patrol"],
  ["return_to_base", "Return to base"],
  ["stop_patrol", "Stop patrol"],
  ["fetch_status", "Fetch status"],
] as const;

export function SettingsPage() {
  const { t } = useTranslation();
  const { simpleMode, setSimpleMode, largeText, setLargeText, darkMode, setDarkMode, includeSimulated, setIncludeSimulated } = useAppPrefs();
  const [robot, setRobot] = useState<any>(null);
  const [telemetry, setTelemetry] = useState<any[]>([]);
  const [commands, setCommands] = useState<any[]>([]);
  const [pairCode, setPairCode] = useState("");
  const [robotIp, setRobotIp] = useState("");
  const [commandType, setCommandType] = useState<string>("fetch_status");
  const [loadingRobot, setLoadingRobot] = useState(true);
  const [busy, setBusy] = useState(false);
  const [robotMessage, setRobotMessage] = useState("");
  const [robotError, setRobotError] = useState("");

  const loadRobot = async () => {
    setLoadingRobot(true);
    setRobotError("");
    try {
      const result = await api.myRobot();
      setRobot(result.robot);
      setRobotIp(result.robot?.ip_address || "");
      setTelemetry(result.telemetry || []);
      setCommands(result.commands || []);
    } catch (error: any) {
      setRobotError(error?.message || "Could not load robot status.");
    } finally {
      setLoadingRobot(false);
    }
  };

  useEffect(() => { void loadRobot(); }, []);

  const pairRobot = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true); setRobotError(""); setRobotMessage("");
    try {
      const result = await api.pairMyRobot(pairCode);
      setPairCode("");
      setRobotMessage(result.message || "Robot paired.");
      await loadRobot();
    } catch (error: any) {
      setRobotError(error?.message || "Could not pair this robot.");
    } finally { setBusy(false); }
  };

  const saveIp = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true); setRobotError(""); setRobotMessage("");
    try {
      await api.saveRobotConnection(robotIp);
      setRobotMessage("Robot IP address saved.");
      await loadRobot();
    } catch (error: any) {
      setRobotError(error?.message || "Could not save the robot IP address.");
    } finally { setBusy(false); }
  };

  const sendCommand = async () => {
    const commandLabel = ROBOT_COMMANDS.find(([value]) => value === commandType)?.[1] || commandType;
    if (commandType !== "fetch_status" && !robot?.connected) {
      setRobotError("The robot is offline or its status is stale. Fetch a fresh status before sending a command.");
      return;
    }
    if (["start_patrol", "resume_patrol", "return_to_base", "stop_patrol"].includes(commandType) && !window.confirm(`Confirm “${commandLabel}”? Check that the robot can move safely and its path is clear.`)) return;
    setBusy(true); setRobotError(""); setRobotMessage("");
    try {
      const result = await api.queueRobotCommand(commandType);
      setRobotMessage(`Command added to the robot queue (${result.id}). It will run when the robot checks in.`);
      await loadRobot();
    } catch (error: any) {
      setRobotError(error?.message || "Could not queue the command.");
    } finally { setBusy(false); }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-5">
      <h1 className="text-2xl font-bold text-ink">{t("settings.title")}</h1>

      <Card className="space-y-3">
        <h2 className="font-bold text-ink">{t("settings.language")}</h2>
        <LanguagePicker />
      </Card>

      <Card className="space-y-4">
        <label className="flex items-center justify-between gap-4 cursor-pointer"><span className="font-semibold text-ink">{t("settings.simple_mode")}</span><input type="checkbox" checked={simpleMode} onChange={(e) => setSimpleMode(e.target.checked)} className="w-6 h-6 accent-accent min-h-0" /></label>
        <label className="flex items-center justify-between gap-4 cursor-pointer"><span className="font-semibold text-ink">{t("settings.large_text")}</span><input type="checkbox" checked={largeText} onChange={(e) => setLargeText(e.target.checked)} className="w-6 h-6 accent-accent min-h-0" /></label>
        <label className="flex items-center justify-between gap-4 cursor-pointer"><span className="font-semibold text-ink">{t("settings.dark_mode")}</span><input type="checkbox" checked={darkMode} onChange={(e) => setDarkMode(e.target.checked)} className="w-6 h-6 accent-accent min-h-0" /></label>
        <label className="flex items-center justify-between gap-4 cursor-pointer"><span className="font-semibold text-ink">{t("toggle_simulated")}</span><input type="checkbox" checked={includeSimulated} onChange={(e) => setIncludeSimulated(e.target.checked)} className="w-6 h-6 accent-accent min-h-0" /></label>
      </Card>

      <Card className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div><h2 className="flex items-center gap-2 font-bold text-ink"><Bot className="h-5 w-5 text-accent"/>Robot connection</h2><p className="mt-1 text-sm text-muted">Pair a robot you received, save its network IP, view readings, and queue commands.</p></div>
          <button type="button" onClick={() => void loadRobot()} disabled={loadingRobot} className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-borderline px-3 text-sm font-semibold disabled:opacity-50"><RefreshCw className={`h-4 w-4 ${loadingRobot ? "animate-spin" : ""}`}/>Fetch status</button>
        </div>

        {loadingRobot ? <div className="space-y-3 rounded-xl border border-borderline bg-canvas p-4" role="status" aria-label="Loading robot details"><div className="flex items-center gap-3"><Skeleton className="h-10 w-10 rounded-xl"/><div className="flex-1 space-y-2"><Skeleton className="h-4 w-40"/><Skeleton className="h-3 w-64 max-w-full"/></div></div><Skeleton className="h-16"/><Skeleton className="h-10 w-36"/></div> : !robot ? (
          <form onSubmit={pairRobot} className="space-y-3 rounded-xl border border-borderline bg-canvas p-4">
            <div><h3 className="font-bold text-ink">Connect a robot you received</h3><p className="mt-1 text-sm text-muted">Enter its serial number or the pairing code supplied by your administrator. This is available after setup too, including if you previously requested a robot visit.</p></div>
            <label className="block text-sm font-semibold text-ink">Robot serial number or pairing code<input required value={pairCode} onChange={(e) => setPairCode(e.target.value)} autoCapitalize="characters" autoComplete="off" placeholder="GEBOT-2026-002 or pairing code" className="mt-1 w-full rounded-xl border border-borderline bg-surface px-3 py-2.5"/></label>
            <Button type="submit" disabled={busy || !pairCode.trim()}><Wifi className="h-4 w-4"/>{busy ? "Connecting…" : "Pair robot"}</Button>
          </form>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-borderline bg-canvas p-4">
              <div><div className="font-bold text-ink">{robot.name}</div><div className="mt-1 text-sm text-muted">Serial: <code className="font-bold text-ink">{robot.serial}</code></div><div className="mt-1 text-xs text-muted">Farm: {robot.farm_id || "Not assigned"} • Last check-in: {robot.last_seen_at ? new Date(robot.last_seen_at).toLocaleString() : "No check-in yet"}</div></div>
              <span className={`rounded-full px-3 py-1 text-xs font-bold ${robot.connected ? "bg-emerald-100 text-emerald-900" : "bg-amber-100 text-amber-950"}`}>{robot.connected ? "Connected" : "Waiting for robot check-in"}</span>
            </div>

            {!robot.connected && <div className="rounded-xl border border-status-amber/35 bg-amber-50 px-3 py-2.5 text-sm text-amber-950" role="status"><strong>Robot status is offline or stale.</strong> Refresh the status and wait for a recent check-in before sending movement commands. Only “Fetch status” can be queued while disconnected.</div>}

            <form onSubmit={saveIp} className="space-y-2 rounded-xl border border-borderline p-4">
              <label className="block text-sm font-semibold text-ink">Robot IP address<input value={robotIp} onChange={(e) => setRobotIp(e.target.value)} inputMode="decimal" placeholder="192.168.1.25" className="mt-1 w-full rounded-xl border border-borderline bg-canvas px-3 py-2.5"/></label>
              <p className="text-xs leading-5 text-muted">Save the robot’s IPv4 or IPv6 address for your connection record. Live status and command delivery use the robot’s authenticated check-in to GE-BOT-1; this hosted website cannot reach a private Wi-Fi address directly.</p>
              <Button type="submit" variant="secondary" disabled={busy || !robotIp.trim()}>{busy ? "Saving…" : "Save IP address"}</Button>
            </form>

            <div className="space-y-3 rounded-xl border border-borderline p-4">
              <div><h3 className="font-bold text-ink">Send a robot command</h3><p className="mt-1 text-xs text-muted">Commands are queued and delivered when the robot agent checks in using its device token.</p></div>
              <div className="flex flex-wrap gap-2"><select value={commandType} onChange={(e) => setCommandType(e.target.value)} className="min-h-11 flex-1 rounded-xl border border-borderline bg-canvas px-3 text-sm">{ROBOT_COMMANDS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select><Button onClick={() => void sendCommand()} disabled={busy || (!robot.connected && commandType !== "fetch_status")}><Send className="h-4 w-4"/>{busy ? "Sending…" : "Queue command"}</Button></div>
              {commands.length > 0 && <div className="space-y-2"><h4 className="text-xs font-bold uppercase tracking-wide text-muted">Recent command history</h4>{commands.slice(0, 6).map((item) => <div key={item.id} className="flex flex-wrap justify-between gap-2 rounded-lg bg-canvas px-3 py-2 text-xs"><span className="font-semibold text-ink">{ROBOT_COMMANDS.find(([value]) => value === item.command_type)?.[1] || item.command_type}</span><span className="text-muted">{item.status} · {new Date(item.created_at).toLocaleString()}</span></div>)}</div>}
              {telemetry.length > 0 && <div className="text-xs text-muted">Latest reading: {new Date(telemetry[0].ts).toLocaleString()} · {telemetry[0].battery_v ?? robot.battery_v ?? "—"} V · {telemetry[0].mode || robot.mode || "unknown"}</div>}
            </div>
            <details className="rounded-xl border border-borderline px-4 py-3 text-xs text-muted">
              <summary className="cursor-pointer font-bold text-ink">Robot controller connection details</summary>
              <p className="mt-2 leading-5">The controller must check <code>/api/robot/commands/next</code> with its device bearer token, execute the returned command, and acknowledge it at <code>/api/robot/commands/&lt;id&gt;/ack</code>. It should send heartbeats and telemetry to this service to keep status and readings current.</p>
            </details>
          </div>
        )}

        {robotMessage && <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-900">{robotMessage}</p>}
        {robotError && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm font-semibold text-red-900">{robotError}</p>}
      </Card>

      <Card className="text-sm text-muted flex items-center justify-between"><span>Component Library Preview</span><Link to="/design" className="text-accent font-bold underline min-h-0">Open /design</Link></Card>
    </div>
  );
}
