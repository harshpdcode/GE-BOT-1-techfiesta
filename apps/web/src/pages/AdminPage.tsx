import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  Activity,
  Bot,
  CheckCircle2,
  ClipboardList,
  Copy,
  Download,
  ExternalLink,
  FileDown,
  FlaskConical,
  KeyRound,
  Languages,
  RefreshCw,
  Shield,
  ShieldAlert,
  Stethoscope,
  Users,
} from "lucide-react";
import { api, EscalationItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { Button, Card, MetricTile, ProvenanceBadge, StatusPill } from "../components/ui/Primitives";
import { FarmMapEditor } from "../components/map/FarmMapEditor";
import { PageSkeleton } from "../components/ui/PageSkeleton";

type AdminTab =
  | "overview"
  | "users"
  | "cases"
  | "robots"
  | "requests"
  | "products"
  | "knowledge"
  | "translations"
  | "audit";

export function AdminPage() {
  const { t } = useTranslation();
  const { user, includeSimulated } = useAppPrefs();
  const [tab, setTab] = useState<AdminTab>("overview");

  const [overview, setOverview] = useState<any>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [userSearch, setUserSearch] = useState("");
  const [selectedUser, setSelectedUser] = useState<any>(null);
  const [adminUserDraft, setAdminUserDraft] = useState({ name: "", email: "" });
  const [savingUserProfile, setSavingUserProfile] = useState(false);
  const [manualPassword, setManualPassword] = useState("");
  const [manualPasswordConfirm, setManualPasswordConfirm] = useState("");
  const [savingManualPassword, setSavingManualPassword] = useState(false);
  const [editingFarmId, setEditingFarmId] = useState<string>("");
  const [tempPwInfo, setTempPwInfo] = useState<string>("");

  const [cases, setCases] = useState<EscalationItem[]>([]);
  const [caseReply, setCaseReply] = useState<Record<string, string>>({});
  const [robots, setRobots] = useState<any[]>([]);
  const [robotFarms, setRobotFarms] = useState<any[]>([]);
  const [robotFarmDraft, setRobotFarmDraft] = useState<Record<string, string>>({});
  const [newBotName, setNewBotName] = useState("");
  const [newBotSerial, setNewBotSerial] = useState("");
  const [newBotFarmId, setNewBotFarmId] = useState("");
  const [robotProvisioning, setRobotProvisioning] = useState<{ serial: string; token: string } | null>(null);
  const [botTokenBanner, setBotTokenBanner] = useState("");
  const [robotCopyNotice, setRobotCopyNotice] = useState("");

  const copyRobotValue = async (label: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setRobotCopyNotice(`${label} copied.`);
    } catch {
      setRobotCopyNotice("");
      setBotTokenBanner(`${label}: ${value}`);
    }
  };

  const [requests, setRequests] = useState<any[]>([]);
  const [products, setProducts] = useState<any[]>([]);
  const [newProdName, setNewProdName] = useState("");
  const [newProdPrice, setNewProdPrice] = useState("450");

  const [knowledge, setKnowledge] = useState<any>(null);
  const [translations, setTranslations] = useState<any[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [notice, setNotice] = useState("");
  const [loadingInitial, setLoadingInitial] = useState(true);

  const loadAll = async () => {
    try {
      const [ov, us, cs, rb, rf, rq, pr, kb, tr, au] = await Promise.all([
        api.adminOverview(includeSimulated),
        api.adminUsers(userSearch),
        api.escalations(includeSimulated),
        api.adminRobots(),
        api.adminRobotFarms(),
        api.adminServiceRequests(),
        api.adminProducts(),
        api.adminKnowledge(),
        api.adminTranslations(),
        api.adminAuditLog(),
      ]);
      setOverview(ov);
      setUsers(us.users || []);
      setCases(cs.escalations || []);
      setRobots(rb.robots || []);
      setRobotFarms(rf.farms || []);
      setRequests(rq.service_requests || []);
      setProducts(pr.products || []);
      setKnowledge(kb);
      setTranslations(tr.translations || []);
      setAuditLogs(au.audit_log || []);
    } catch {
      // ignore if unauthorized
    } finally {
      setLoadingInitial(false);
    }
  };

  useEffect(() => {
    if (user?.role === "admin") {
      loadAll();
    }
  }, [user, includeSimulated]);

  if (user?.role !== "admin") {
    return (
      <Card className="max-w-lg mx-auto text-center space-y-3 my-8">
        <ShieldAlert className="w-10 h-10 text-status-red mx-auto" />
        <h1 className="text-xl font-bold text-ink">Admin Access Required</h1>
        <p className="text-sm text-muted">
          Only accounts with the <code>admin</code> role can view platform users, robots, products, and audit logs.
        </p>
      </Card>
    );
  }

  if (loadingInitial) return <PageSkeleton kind="admin" />;

  const tabs: { id: AdminTab; label: string; icon: JSX.Element }[] = [
    { id: "overview", label: t("admin.overview"), icon: <Activity className="w-4 h-4" /> },
    { id: "users", label: t("admin.users"), icon: <Users className="w-4 h-4" /> },
    { id: "cases", label: `${t("admin.cases")} (${cases.filter((c) => c.status !== "resolved").length})`, icon: <Stethoscope className="w-4 h-4" /> },
    { id: "robots", label: t("admin.robots"), icon: <Bot className="w-4 h-4" /> },
    { id: "requests", label: t("admin.requests"), icon: <ClipboardList className="w-4 h-4" /> },
    { id: "products", label: t("admin.products"), icon: <FlaskConical className="w-4 h-4" /> },
    { id: "knowledge", label: t("admin.knowledge"), icon: <Shield className="w-4 h-4" /> },
    { id: "translations", label: t("admin.translations"), icon: <Languages className="w-4 h-4" /> },
    { id: "audit", label: t("admin.audit"), icon: <CheckCircle2 className="w-4 h-4" /> },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink">{t("admin.title")}</h1>
          <p className="text-xs text-muted">All farmer record views and changes are logged in the immutable audit trail.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a
            href="/api/admin/export/users.xlsx"
            className="min-h-[42px] px-4 py-2 rounded-xl bg-accent text-white text-xs font-bold inline-flex items-center gap-1.5"
          >
            <Download className="w-4 h-4" />
            {t("admin.download_xlsx")}
          </a>
          <Button variant="secondary" onClick={loadAll} className="text-xs py-2 min-h-[42px]">
            <RefreshCw className="w-4 h-4" />
            Refresh
          </Button>
        </div>
      </div>

      {notice && <div className="rounded-xl bg-accent-soft border border-accent/30 px-3 py-2 text-xs font-semibold text-accent-deep">{notice}</div>}
      {tempPwInfo && <div className="rounded-xl bg-amber-50 border border-amber-300 px-3 py-2 text-xs font-bold text-amber-900">{tempPwInfo}</div>}
      {botTokenBanner && <div className="rounded-xl bg-blue-50 border border-blue-300 px-3 py-2 text-xs font-mono text-blue-900 break-all">{botTokenBanner}</div>}

      {/* Tab Navigation */}
      <div className="flex flex-wrap gap-1.5 bg-surface border border-borderline rounded-2xl p-1.5">
        {tabs.map((tb) => (
          <button
            key={tb.id}
            type="button"
            onClick={() => setTab(tb.id)}
            className={`px-3 py-2 rounded-xl text-xs font-bold min-h-[38px] inline-flex items-center gap-1.5 ${
              tab === tb.id ? "bg-accent text-white" : "text-muted hover:text-ink hover:bg-canvas"
            }`}
          >
            {tb.icon}
            <span>{tb.label}</span>
          </button>
        ))}
      </div>

      {/* Overview */}
      {tab === "overview" && overview && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
            <MetricTile accent="blue" label="Total Users" value={overview.kpis?.total_users ?? 0} leftSub={`${overview.kpis?.total_farms ?? 0} Farms`} rightSub={`${overview.kpis?.active_this_week ?? 0} Active`} />
            <MetricTile accent="green" label="Mapped Area" value={`${overview.kpis?.total_mapped_acres ?? 0} ac`} leftSub={`${overview.kpis?.robots_online ?? 0}/${overview.kpis?.robots_total ?? 0} Robots`} rightSub="Server Geodesic" />
            <MetricTile accent="amber" label="Scans Recorded" value={overview.kpis?.total_scans ?? 0} leftSub={`${overview.kpis?.patrols_this_week ?? 0} Patrols/wk`} rightSub={`No soil test: ${overview.data_quality?.plots_without_soil_test ?? 0}`} />
            <MetricTile accent="red" label="Open Cases" value={overview.kpis?.open_cases ?? 0} leftSub={`Visit Req: ${requests.length}`} rightSub="Escalation Queue" />
          </div>

          <Card className="space-y-2 text-xs">
            <div className="font-bold text-ink">System Health &amp; Verified Model Metrics (from metrics.json)</div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <div className="bg-canvas p-2.5 rounded-xl border border-borderline">Classifier: <strong>{overview.system_health?.classifier_loaded ? "ONNX Active" : "Fallback"}</strong></div>
              <div className="bg-canvas p-2.5 rounded-xl border border-borderline">Architecture: <strong>{overview.system_health?.metrics_arch || "mobilenetv3_large_100"}</strong></div>
              <div className="bg-canvas p-2.5 rounded-xl border border-borderline">Field Top-1: <strong>{overview.system_health?.field_top1_accuracy ?? "—"}</strong></div>
              <div className="bg-canvas p-2.5 rounded-xl border border-borderline">Gemini: <strong>{overview.system_health?.gemini_available ? "Connected" : "Fallback"}</strong></div>
            </div>
          </Card>
        </div>
      )}

      {/* Users */}
      {tab === "users" && (
        <div className="space-y-4">
          <div className="flex gap-2">
            <input
              value={userSearch}
              onChange={(e) => setUserSearch(e.target.value)}
              placeholder="Search name, phone, district..."
              className="flex-1 max-w-sm px-3 py-2 rounded-xl border border-borderline bg-surface text-sm"
            />
            <Button variant="secondary" onClick={() => api.adminUsers(userSearch).then((r) => setUsers(r.users || []))}>
              Search
            </Button>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <Card className="lg:col-span-7 overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-borderline text-muted uppercase">
                    <th className="py-2">Name / Phone</th>
                    <th className="py-2">Role</th>
                    <th className="py-2">District</th>
                    <th className="py-2">Farms</th>
                    <th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id} className="border-b border-borderline/60">
                      <td className="py-2 font-semibold">
                        {u.name}
                        <div className="text-[11px] font-normal text-muted">{u.phone}</div>
                      </td>
                      <td className="py-2 uppercase">{u.role}</td>
                      <td className="py-2">{u.district}, {u.state}</td>
                      <td className="py-2">{u.farms_count ?? u.farm_count ?? 0} ({u.scans_count ?? u.scan_count ?? 0} scans)</td>
                      <td className="py-2 min-w-[190px]">
                        <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => api.adminUserDetail(u.id).then((detail) => {
                            setSelectedUser(detail);
                            setAdminUserDraft({ name: detail.user?.name || "", email: detail.user?.email || "" });
                            setManualPassword("");
                            setManualPasswordConfirm("");
                          })}
                          className="px-2 py-1 rounded-lg bg-accent-soft text-accent-deep font-bold min-h-[30px]"
                        >
                          Inspect
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            const enabled = !u.demo_access_enabled;
                            await api.adminSetUserDemoAccess(u.id, enabled);
                            setUsers((current) => current.map((item) => item.id === u.id ? { ...item, demo_access_enabled: enabled } : item));
                            setNotice(`${enabled ? "Shared demo access enabled for" : "Shared demo access disabled for"} ${u.name}.`);
                          }}
                          className={`px-2.5 py-1.5 rounded-lg font-bold min-h-[34px] whitespace-nowrap ${u.demo_access_enabled ? "bg-sky-100 text-sky-900" : "bg-canvas text-muted border border-borderline"}`}
                        >
                          {u.demo_access_enabled ? "Demo access: on" : "Show demo to user"}
                        </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>

            <Card className="lg:col-span-5 space-y-3">
              {selectedUser ? (
                <>
                  <div className="flex items-start justify-between">
                    <div>
                      <h3 className="font-bold text-lg text-ink">{selectedUser.user.name}</h3>
                      <p className="text-xs text-muted">{selectedUser.user.phone} • {selectedUser.user.district} • {selectedUser.user.onboarding_status}</p>
                    </div>
                    <StatusPill tone={selectedUser.user.is_active ? "healthy" : "unknown"} label={selectedUser.user.is_active ? "Active" : "Disabled"} />
                  </div>
                  <form
                    className="grid gap-2 rounded-xl border border-borderline bg-canvas p-3 sm:grid-cols-2"
                    onSubmit={async (event) => {
                      event.preventDefault();
                      setSavingUserProfile(true);
                      try {
                        const result = await api.adminUpdateUser(selectedUser.user.id, { name: adminUserDraft.name.trim(), email: adminUserDraft.email.trim() || null });
                        setSelectedUser((current: any) => current ? { ...current, user: result.user } : current);
                        setUsers((current) => current.map((item) => item.id === result.user.id ? { ...item, ...result.user } : item));
                        setNotice(`Updated name and email for ${result.user.name}.`);
                      } catch (error: any) {
                        setNotice(error?.message || "Could not update this user.");
                      } finally {
                        setSavingUserProfile(false);
                      }
                    }}
                  >
                    <label className="text-xs font-semibold text-muted">Edit name<input required minLength={2} maxLength={120} value={adminUserDraft.name} onChange={(event) => setAdminUserDraft((draft) => ({ ...draft, name: event.target.value }))} className="mt-1 w-full rounded-lg border border-borderline bg-surface px-2.5 py-2 text-sm font-normal text-ink"/></label>
                    <label className="text-xs font-semibold text-muted">Edit email<input type="email" maxLength={160} value={adminUserDraft.email} onChange={(event) => setAdminUserDraft((draft) => ({ ...draft, email: event.target.value }))} placeholder="Optional email" className="mt-1 w-full rounded-lg border border-borderline bg-surface px-2.5 py-2 text-sm font-normal text-ink"/></label>
                    <Button type="submit" disabled={savingUserProfile || adminUserDraft.name.trim().length < 2} className="text-xs py-1.5 min-h-[36px] sm:col-span-2 sm:justify-self-start">{savingUserProfile ? "Saving…" : "Save name and email"}</Button>
                  </form>
                  <form
                    className="space-y-2 rounded-xl border border-borderline bg-canvas p-3"
                    onSubmit={async (event) => {
                      event.preventDefault();
                      if (manualPassword.length < 8 || manualPassword !== manualPasswordConfirm) return;
                      setSavingManualPassword(true);
                      try {
                        await api.adminSetUserPassword(selectedUser.user.id, manualPassword);
                        setManualPassword("");
                        setManualPasswordConfirm("");
                        setNotice(`Password updated for ${selectedUser.user.name}. Their existing sessions have been signed out.`);
                      } catch (error: any) {
                        setNotice(error?.message || "Could not update this user's password.");
                      } finally {
                        setSavingManualPassword(false);
                      }
                    }}
                  >
                    <div><h4 className="text-sm font-bold text-ink">Set a password for this user</h4><p className="text-xs text-muted">At least 8 characters. Changing it signs out their existing sessions.</p></div>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <label className="text-xs font-semibold text-muted">New password<input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={manualPassword} onChange={(event) => setManualPassword(event.target.value)} className="mt-1 w-full rounded-lg border border-borderline bg-surface px-2.5 py-2 text-sm font-normal text-ink"/></label>
                      <label className="text-xs font-semibold text-muted">Confirm password<input type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={manualPasswordConfirm} onChange={(event) => setManualPasswordConfirm(event.target.value)} className="mt-1 w-full rounded-lg border border-borderline bg-surface px-2.5 py-2 text-sm font-normal text-ink"/></label>
                    </div>
                    {manualPasswordConfirm && manualPassword !== manualPasswordConfirm && <p role="alert" className="text-xs font-semibold text-status-red">Passwords do not match.</p>}
                    <Button type="submit" disabled={savingManualPassword || manualPassword.length < 8 || manualPassword !== manualPasswordConfirm} className="text-xs py-1.5 min-h-[36px]">{savingManualPassword ? "Saving…" : "Set password"}</Button>
                  </form>
                  <div className="flex flex-wrap gap-2 text-xs">
                    <Button
                      variant="secondary"
                      onClick={async () => {
                        const res = await api.adminResetTempPassword(selectedUser.user.id);
                        setTempPwInfo(`Temporary password for ${selectedUser.user.phone}: ${res.temporary_password}`);
                      }}
                      className="text-xs py-1.5 min-h-[36px]"
                    >
                      <KeyRound className="w-3.5 h-3.5" /> Reset Temp Password
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={async () => {
                        await api.adminSetUserStatus(selectedUser.user.id, !selectedUser.user.is_active);
                        setNotice("Updated user active status.");
                        loadAll();
                      }}
                      className="text-xs py-1.5 min-h-[36px]"
                    >
                      {selectedUser.user.is_active ? "Deactivate" : "Reactivate"}
                    </Button>
                    <a
                      href={`/api/admin/users/${selectedUser.user.id}/export`}
                      className="px-3 py-1.5 rounded-xl border border-borderline bg-canvas font-bold inline-flex items-center gap-1"
                    >
                      <FileDown className="w-3.5 h-3.5" /> Export JSON
                    </a>
                  </div>
                  <div className="space-y-2 text-xs pt-2 border-t border-borderline">
                    <div className="font-bold text-ink">Farms ({selectedUser.farms?.length || 0})</div>
                    {(selectedUser.farms || []).map((f: any) => (
                      <div key={f.id} className="rounded-xl bg-canvas p-2.5 border border-borderline/60">
                        <div className="flex items-center justify-between gap-2">
                        <div>
                          <div className="font-bold text-ink">{f.name}</div>
                          <div className="text-muted">{f.area_conversions?.acres ?? 0} ac • {f.district}</div>
                        </div>
                        <div className="flex gap-2">
                        <button type="button" onClick={() => setEditingFarmId(editingFarmId === f.id ? "" : f.id)} className="px-2.5 py-1.5 rounded-lg border border-borderline bg-surface font-bold inline-flex items-center gap-1">
                          {editingFarmId === f.id ? "Close map" : "Edit map & coordinates"}
                        </button>
                        <a
                          href={`/api/admin/reports/farm/${f.id}?language=${selectedUser.user.language || "en"}`}
                          target="_blank"
                          rel="noreferrer"
                          className="px-2.5 py-1.5 rounded-lg bg-accent text-white font-bold inline-flex items-center gap-1"
                        >
                          <FileDown className="w-3.5 h-3.5" /> PDF
                        </a>
                        </div>
                        </div>
                        {editingFarmId === f.id && <div className="mt-3 space-y-2">
                          <p className="text-muted">Set the farm latitude and longitude to center the map, then draw or update its boundary.</p>
                          <FarmMapEditor
                            key={`${selectedUser.user.id}-${f.id}-${f.centroid_lat}-${f.centroid_lon}`}
                            mode="draw"
                            farm={f}
                            boundaryDrawingEnabled
                            plotDrawingEnabled={false}
                            draftKey={`gebot_admin_map_draft_${f.id}`}
                            onCoordinatesChange={async (lat, lon) => {
                              await api.updateFarm(f.id, { ...f, boundary_geojson: null, centroid_lat: lat, centroid_lon: lon });
                              const fresh = await api.adminUserDetail(selectedUser.user.id);
                              setSelectedUser(fresh);
                            }}
                            onSaveBoundary={async (boundary_geojson) => {
                              await api.updateFarm(f.id, { ...f, boundary_geojson });
                              const fresh = await api.adminUserDetail(selectedUser.user.id);
                              setSelectedUser(fresh);
                              setNotice(`Saved boundary for ${f.name}.`);
                            }}
                          />
                        </div>}
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <div className="text-sm text-muted py-12 text-center">Select a farmer on the left to inspect full records, reset passwords, or download farm PDF reports.</div>
              )}
            </Card>
          </div>
        </div>
      )}

      {/* Expert Escalation Cases */}
      {tab === "cases" && (
        <div className="space-y-3">
          {cases.map((c) => (
            <Card key={c.id} className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-xs font-bold uppercase text-muted">Case {c.id} • Urgency: {c.urgency}</span>
                  <div className="font-bold text-ink">{c.reason}</div>
                </div>
                <StatusPill tone={c.status === "resolved" ? "healthy" : "watch"} label={c.status} />
              </div>
              {c.status !== "resolved" ? (
                <div className="flex flex-wrap gap-2">
                  <input
                    value={caseReply[c.id] || ""}
                    onChange={(e) => setCaseReply((prev) => ({ ...prev, [c.id]: e.target.value }))}
                    placeholder="Write agronomy advice for the farmer..."
                    className="flex-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm"
                  />
                  <Button
                    onClick={async () => {
                      await api.resolveEscalation(c.id, {
                        status: "resolved",
                        expert_reply: caseReply[c.id] || "Confirmed by district agronomy officer. Follow Tier A guidance.",
                        reply_language: "en",
                      });
                      setNotice(`Escalation ${c.id} resolved.`);
                      loadAll();
                    }}
                  >
                    Resolve Case
                  </Button>
                </div>
              ) : (
                <div className="text-xs bg-accent-soft/60 rounded-xl p-2.5 text-accent-deep font-medium">
                  Reply: {c.expert_reply}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}

      {/* Robots */}
      {tab === "robots" && (
        <div className="space-y-4">
          <Card className="flex flex-wrap gap-2 items-end">
            <div>
              <label className="text-xs font-bold uppercase text-muted">Robot Name</label>
              <input value={newBotName} onChange={(e) => setNewBotName(e.target.value)} placeholder="GE-BOT-1 Unit 02" className="block mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm" />
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">Serial Number</label>
              <input value={newBotSerial} onChange={(e) => setNewBotSerial(e.target.value)} placeholder="GEBOT-2026-002" className="block mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm" />
            </div>
            <div className="min-w-56 flex-1">
              <label className="text-xs font-bold uppercase text-muted">Assign to farmer farm</label>
              <select value={newBotFarmId} onChange={(e) => setNewBotFarmId(e.target.value)} className="mt-1 block w-full rounded-xl border border-borderline bg-canvas px-3 py-2 text-sm">
                <option value="">Leave unassigned</option>
                {robotFarms.map((farm) => <option key={farm.id} value={farm.id}>{farm.owner_name} · {farm.name} ({farm.district})</option>)}
              </select>
            </div>
            <Button
              onClick={async () => {
                const res = await api.adminCreateRobot({ name: newBotName, serial: newBotSerial, farm_id: newBotFarmId || undefined });
                setBotTokenBanner(`Robot ${res.serial} registered. Save its device setup now; the token is shown only once.`);
                setRobotProvisioning({ serial: res.serial, token: res.one_time_token });
                setRobotCopyNotice("");
                setNewBotName("");
                setNewBotSerial("");
                setNewBotFarmId("");
                loadAll();
              }}
            >
              Register Robot
            </Button>
          </Card>

          <Card className="space-y-2 border-accent/20 bg-accent-soft/20">
            <h3 className="font-bold text-ink">How robot-to-account connection works</h3>
            <p className="text-sm text-muted">Select the farmer’s farm here. The robot’s Raspberry Pi uses its one-time device token to send readings to this live website. The farmer does not enter a serial number or pairing code.</p>
          </Card>

          {robotProvisioning && <Card className="space-y-3 border-status-amber/40 bg-amber-50/50">
            <div><h3 className="font-bold text-ink">One-time Pi setup for {robotProvisioning.serial}</h3><p className="mt-1 text-sm text-muted">Copy these values to the Raspberry Pi’s private environment file. Do not add the device token to Git or the farmer’s browser.</p></div>
            <pre className="overflow-x-auto rounded-xl border border-borderline bg-surface p-3 text-xs text-ink">{`GEBOT_API_URL=${window.location.origin}\nGEBOT_ROBOT_TOKEN=${robotProvisioning.token}`}</pre>
            <div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => void copyRobotValue("Pi setup values", `GEBOT_API_URL=${window.location.origin}\nGEBOT_ROBOT_TOKEN=${robotProvisioning.token}`)}><Copy className="h-4 w-4"/>Copy Pi setup</Button><Button variant="ghost" onClick={() => setRobotProvisioning(null)}>Hide token</Button></div>
          </Card>}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {robots.map((r) => (
              <Card key={r.id} className="space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-sm text-ink">{r.name}</span>
                  <StatusPill tone={r.status === "online" ? "healthy" : "unknown"} label={r.status} />
                </div>
                <div className="grid gap-2 rounded-xl border border-borderline bg-canvas p-3 sm:grid-cols-2">
                  <div>
                    <div className="font-bold uppercase tracking-wide text-muted">Robot serial number</div>
                    <div className="mt-1 flex items-center justify-between gap-2"><code className="break-all text-sm font-bold text-ink">{r.serial}</code><button type="button" onClick={() => void copyRobotValue("Serial number", r.serial)} className="inline-flex min-h-8 shrink-0 items-center gap-1 rounded-lg border border-borderline bg-surface px-2 font-bold text-ink" aria-label={`Copy serial number ${r.serial}`}><Copy className="h-3.5 w-3.5"/>Copy</button></div>
                  </div>
                  <div>
                    <div className="font-bold uppercase tracking-wide text-muted">Assigned account / farm</div>
                    <div className="mt-1 text-sm font-semibold text-ink">{r.owner_name || "Not assigned"} · {r.farm_name || "No farm"}</div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select value={robotFarmDraft[r.id] ?? r.farm_id ?? ""} onChange={(e) => setRobotFarmDraft((prev) => ({ ...prev, [r.id]: e.target.value }))} className="min-h-10 min-w-56 flex-1 rounded-xl border border-borderline bg-canvas px-3 text-sm">
                    <option value="">Unassign robot</option>
                    {robotFarms.map((farm) => <option key={farm.id} value={farm.id}>{farm.owner_name} · {farm.name} ({farm.district})</option>)}
                  </select>
                  <Button variant="secondary" onClick={async () => { await api.adminAssignRobot(r.id, { farm_id: robotFarmDraft[r.id] || undefined }); setNotice(`Robot ${r.serial} assignment updated.`); loadAll(); }} className="text-xs py-1.5 min-h-10">Save assignment</Button>
                </div>
                <div className="text-muted">Firmware: {r.firmware} • Last contact: {r.last_seen_at ? new Date(r.last_seen_at).toLocaleString() : "Never"}</div>
                <Button
                  variant="secondary"
                  onClick={async () => {
                    const res = await api.adminRotateRobotToken(r.id);
                    setBotTokenBanner(`Device token rotated for ${r.serial}. Update the Pi setup now; the old token has been revoked.`);
                    setRobotProvisioning({ serial: r.serial, token: res.one_time_token });
                  }}
                  className="text-xs py-1.5 min-h-[36px]"
                >
                  Rotate Device Bearer Token
                </Button>
              </Card>
            ))}
          </div>
          {robotCopyNotice && <p role="status" className="text-xs font-semibold text-accent">{robotCopyNotice}</p>}
        </div>
      )}

      {/* Service Requests */}
      {tab === "requests" && (
        <div className="space-y-3">
          {requests.map((reqItem) => (
            <Card key={reqItem.id} className="flex flex-wrap items-center justify-between gap-3 text-xs">
              <div>
                <div className="font-bold text-sm text-ink">{reqItem.request_type} • Status: {reqItem.status}</div>
                <div className="text-muted">User: {reqItem.user_id} • Farm: {reqItem.farm_id || "—"} • {reqItem.notes}</div>
              </div>
              <div className="flex gap-2">
                {reqItem.status === "requested" && (
                  <Button
                    variant="secondary"
                    onClick={async () => {
                      await api.adminUpdateServiceRequest(reqItem.id, { status: "scheduled" });
                      loadAll();
                    }}
                    className="text-xs py-1.5 min-h-[36px]"
                  >
                    Mark Scheduled
                  </Button>
                )}
                {reqItem.status !== "completed" && (
                  <Button
                    onClick={async () => {
                      await api.adminUpdateServiceRequest(reqItem.id, { status: "completed" });
                      loadAll();
                    }}
                    className="text-xs py-1.5 min-h-[36px]"
                  >
                    Complete
                  </Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Products */}
      {tab === "products" && (
        <div className="space-y-4">
          <Card className="flex flex-wrap gap-2 items-end">
            <div>
              <label className="text-xs font-bold uppercase text-muted">New Organic Product</label>
              <input value={newProdName} onChange={(e) => setNewProdName(e.target.value)} placeholder="Go Earth Neem Pellets" className="block mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm" />
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">Price per Bag (INR)</label>
              <input type="number" value={newProdPrice} onChange={(e) => setNewProdPrice(e.target.value)} className="block mt-1 px-3 py-2 rounded-xl border border-borderline bg-canvas text-sm w-32" />
            </div>
            <Button
              onClick={async () => {
                if (!newProdName) return;
                await api.adminCreateProduct({
                  name: newProdName,
                  source_type: "crop_waste",
                  n_pct: 2.5,
                  p_pct: 1.0,
                  k_pct: 1.5,
                  c_n_ratio: 15,
                  bag_kg: 50,
                  price_per_bag: Number(newProdPrice) || 400,
                  status: "team_provided_unverified",
                });
                setNewProdName("");
                loadAll();
              }}
            >
              Add Product
            </Button>
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {products.map((p) => (
              <Card key={p.id} className="space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-sm text-ink">{p.name}</span>
                  <ProvenanceBadge source={p.status} />
                </div>
                <div>Type: {p.source_type} • NPK: {p.n_pct}-{p.p_pct}-{p.k_pct}% • Bag: {p.bag_kg} kg • ₹{p.price_per_bag}</div>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Knowledge Base */}
      {tab === "knowledge" && knowledge && (
        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <div className="text-xs text-muted">Interventions require a verified `source_url`.</div>
            <Button
              variant="secondary"
              onClick={async () => {
                const res = await api.adminVerifyKnowledge();
                setNotice(`KB Verification exited ${res.exit_code}`);
              }}
              className="text-xs py-1.5 min-h-[38px]"
            >
              Run verify_knowledge.py
            </Button>
          </div>
          <Card className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead>
                <tr className="border-b border-borderline text-muted uppercase">
                  <th className="py-2">Crop / Threat</th>
                  <th className="py-2">Practice / Active</th>
                  <th className="py-2">Tier</th>
                  <th className="py-2">Status</th>
                  <th className="py-2">Source</th>
                </tr>
              </thead>
              <tbody>
                {(knowledge.interventions || []).slice(0, 25).map((row: any, idx: number) => (
                  <tr key={idx} className="border-b border-borderline/60">
                    <td className="py-2 font-semibold">{row.crop_id} • {row.threat_id}</td>
                    <td className="py-2">{row.active_ingredient_or_practice}</td>
                    <td className="py-2">{row.evidence_tier}</td>
                    <td className="py-2">{row.status}</td>
                    <td className="py-2">
                      <a href={row.source_url} target="_blank" rel="noreferrer" className="text-accent hover:underline inline-flex items-center gap-1">
                        {row.source_name} <ExternalLink className="w-3 h-3" />
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </div>
      )}

      {/* Translations */}
      {tab === "translations" && (
        <Card className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-borderline text-muted uppercase">
                <th className="py-2">Language</th>
                <th className="py-2">Key Group</th>
                <th className="py-2">Status</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {translations.map((tr) => (
                <tr key={tr.id} className="border-b border-borderline/60">
                  <td className="py-2 font-bold uppercase">{tr.language}</td>
                  <td className="py-2">{tr.key}</td>
                  <td className="py-2">{tr.status}</td>
                  <td className="py-2">
                    <button
                      type="button"
                      onClick={async () => {
                        await api.adminUpdateTranslation(tr.id, tr.status === "reviewed" ? "draft" : "reviewed");
                        loadAll();
                      }}
                      className="px-2.5 py-1 rounded-lg bg-accent-soft text-accent-deep font-bold"
                    >
                      Toggle Reviewed
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      {/* Audit Log */}
      {tab === "audit" && (
        <Card className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead>
              <tr className="border-b border-borderline text-muted uppercase">
                <th className="py-2">Time</th>
                <th className="py-2">Actor</th>
                <th className="py-2">Action</th>
                <th className="py-2">Target</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.slice(0, 50).map((log) => (
                <tr key={log.id} className="border-b border-borderline/60">
                  <td className="py-2">{log.created_at?.slice(0, 19).replace("T", " ")}</td>
                  <td className="py-2">{log.actor_id || log.actor_role}</td>
                  <td className="py-2 font-semibold">{log.action}</td>
                  <td className="py-2">{log.target_type}:{log.target_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
