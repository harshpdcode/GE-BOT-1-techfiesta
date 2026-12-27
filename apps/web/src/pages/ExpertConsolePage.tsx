import { useEffect, useState } from "react";
import { Stethoscope, CheckCircle2 } from "lucide-react";
import { api, EscalationItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { Button, Card, StatusPill } from "../components/ui/Primitives";
import { PageSkeleton } from "../components/ui/PageSkeleton";

export function ExpertConsolePage() {
  const { includeSimulated } = useAppPrefs();
  const [cases, setCases] = useState<EscalationItem[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [detail, setDetail] = useState<any>(null);
  const [expertAccount, setExpertAccount] = useState("expert_kvk_pune");
  const [confirmedThreatId, setConfirmedThreatId] = useState("");
  const [replyText, setReplyText] = useState("");
  const [replyLang, setReplyLang] = useState("mr");
  const [saving, setSaving] = useState(false);
  const [loadingCases, setLoadingCases] = useState(true);

  const loadQueue = () => {
    api.escalations(includeSimulated)
      .then((r) => {
        setCases(r.escalations);
        if (r.escalations.length > 0 && !selectedId) {
          setSelectedId(r.escalations[0].id);
        }
      })
      .catch(() => {})
      .finally(() => setLoadingCases(false));
  };

  useEffect(() => {
    loadQueue();
  }, [includeSimulated]);

  if (loadingCases) return <PageSkeleton kind="expert" />;

  useEffect(() => {
    if (!selectedId) return;
    api.getEscalation(selectedId)
      .then((d) => {
        setDetail(d);
        setConfirmedThreatId(d.confirmed_threat_id || d.scan?.top_threat?.threat_id || "");
        setReplyText(d.expert_reply || "");
        setReplyLang(d.reply_language || d.scan?.language || "en");
      })
      .catch(() => {});
  }, [selectedId]);

  const handleResolve = async () => {
    if (!detail) return;
    setSaving(true);
    try {
      await api.resolveEscalation(
        detail.id,
        {
          status: "resolved",
          confirmed_threat_id: confirmedThreatId || null,
          confirmed_label: detail.scan?.predictions?.[0]?.class_id || null,
          expert_reply: replyText,
          reply_language: replyLang,
        }
      );
      loadQueue();
      const updated = await api.getEscalation(detail.id);
      setDetail(updated);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-ink flex items-center gap-2">
            <Stethoscope className="w-6 h-6 text-accent" /> Agricultural Expert Console
          </h1>
          <p className="text-sm text-muted">Demo KVK / SAU extension accounts — confirm uncertain scans &amp; send farmer advice.</p>
        </div>
        <select
          value={expertAccount}
          onChange={(e) => setExpertAccount(e.target.value)}
          className="rounded-[12px] border border-borderline bg-surface px-3 py-2 text-sm font-semibold"
        >
          <option value="expert_kvk_pune">Demo KVK Agronomist (Pune)</option>
          <option value="expert_sau_anand">Demo SAU Plant Pathologist (Anand)</option>
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 space-y-3">
          {cases.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => setSelectedId(c.id)}
              className={`w-full text-left rounded-[16px] p-4 border-2 transition-all space-y-1.5 ${
                selectedId === c.id ? "border-accent bg-accent-soft/40" : "border-borderline bg-surface"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <StatusPill
                  tone={c.status === "resolved" ? "healthy" : c.urgency === "critical" || c.urgency === "high" ? "high" : "watch"}
                  label={`${c.status.toUpperCase()} • ${c.urgency}`}
                />
                {c.simulated && <span className="text-[11px] font-bold bg-amber-100 text-amber-900 px-2 py-0.5 rounded">SIMULATED</span>}
              </div>
              <div className="font-bold text-ink text-sm">{c.reason}</div>
              <div className="text-xs text-muted">
                Crop: {c.scan_preview?.crop_id || "unknown"} • Lang: {c.scan_preview?.language || "en"}
              </div>
            </button>
          ))}
          {cases.length === 0 && <Card className="text-muted">No escalated cases in queue.</Card>}
        </div>

        <div className="lg:col-span-7">
          {detail ? (
            <Card className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-xl font-bold text-ink">Case {detail.id}</h2>
                <StatusPill tone={detail.status === "resolved" ? "healthy" : "watch"} label={detail.status.toUpperCase()} />
              </div>

              {detail.scan?.image_url && (
                <img src={detail.scan.image_url} alt="Escalated leaf" className="w-full max-h-64 object-contain rounded-xl bg-black/5 border border-borderline" />
              )}

              <div className="grid grid-cols-2 gap-3 text-sm bg-canvas p-3 rounded-xl border border-borderline">
                <div><span className="text-muted block text-xs">Crop / Stage</span><strong>{detail.scan?.crop_id || "unknown"} ({detail.scan?.stage})</strong></div>
                <div><span className="text-muted block text-xs">Severity Estimate</span><strong>{detail.scan?.severity?.bucket} ({detail.scan?.severity?.lesion_pct}%)</strong></div>
                <div className="col-span-2">
                  <span className="text-muted block text-xs">Model Top Predictions</span>
                  <span className="font-medium">
                    {(detail.scan?.predictions || []).map((p: any) => `${p.class_id} (${Math.round(p.probability * 100)}%)`).join(" | ") || "Advisory / unavailable"}
                  </span>
                </div>
              </div>

              <div className="space-y-3 pt-2 border-t border-borderline">
                <div>
                  <label className="block text-sm font-semibold mb-1">Confirmed Diagnosis ID (from Knowledge Base)</label>
                  <input
                    value={confirmedThreatId}
                    onChange={(e) => setConfirmedThreatId(e.target.value)}
                    placeholder="e.g. tomato_early_blight, potato_late_blight"
                    className="w-full rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-ink"
                  />
                </div>
                <div>
                  <label className="block text-sm font-semibold mb-1">Reply Language</label>
                  <select
                    value={replyLang}
                    onChange={(e) => setReplyLang(e.target.value)}
                    className="w-full rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-ink"
                  >
                    <option value="gu">Gujarati</option>
                    <option value="mr">Marathi</option>
                    <option value="hi">Hindi</option>
                    <option value="en">English</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-semibold mb-1">Actionable Advice for Farmer</label>
                  <textarea
                    rows={3}
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    placeholder="Write clear field instructions verified by KVK/SAU practice..."
                    className="w-full rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-ink"
                  />
                </div>
                <Button onClick={handleResolve} disabled={saving || !replyText.trim()} className="w-full">
                  <CheckCircle2 className="w-5 h-5" /> {saving ? "Saving..." : "Confirm Diagnosis & Mark Resolved"}
                </Button>
              </div>
            </Card>
          ) : (
            <Card className="text-muted">Select an escalation from the left queue to inspect evidence.</Card>
          )}
        </div>
      </div>
    </div>
  );
}
