import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CloudRain, ArrowLeft } from "lucide-react";
import { api } from "../lib/api";
import { Button, Card, Skeleton, StatusPill } from "../components/ui/Primitives";

export function FieldDetailPage() {
  const { id } = useParams();
  const [detail, setDetail] = useState<any>(null);
  const [risk, setRisk] = useState<any>(null);

  useEffect(() => {
    if (!id) return;
    api.fieldDetail(id).then(setDetail).catch(() => {});
    api.fieldRisk(id).then(setRisk).catch(() => {});
  }, [id]);

  if (!detail) return <div className="space-y-4" role="status" aria-label="Loading field details"><Skeleton className="h-7 w-32"/><Skeleton className="h-28 rounded-2xl"/><Skeleton className="h-40 rounded-2xl"/><Skeleton className="h-64 rounded-2xl"/></div>;
  const { field, scans, alerts, escalations } = detail;

  return (
    <div className="space-y-5">
      <Link to="/fields" className="inline-flex items-center gap-1.5 text-sm font-semibold text-accent min-h-0">
        <ArrowLeft className="w-4 h-4" /> Back to fields
      </Link>

      <Card className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-2xl font-bold text-ink">{field.name}</h1>
            <p className="text-sm text-muted">
              {field.crop_id} • Stage: {field.stage} • {field.district}, {field.state}
            </p>
          </div>
          {field.simulated && <span className="text-xs px-2.5 py-1 rounded bg-amber-100 text-amber-900 font-bold">SIMULATED DEMO DATA</span>}
        </div>
      </Card>

      {risk && (
        <Card className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-ink flex items-center gap-2">
              <CloudRain className="w-5 h-5 text-accent" /> Current Weather & Disease Risk
            </h2>
            <StatusPill
              tone={risk.risk_score >= 0.7 ? "high" : risk.risk_score >= 0.45 ? "watch" : "low"}
              label={`Risk ${Math.round(risk.risk_score * 100)}%`}
            />
          </div>
          <p className="text-sm text-ink">
            Rule: <strong>{risk.weather?.rule_name}</strong> ({risk.weather?.published_accuracy})
          </p>
          {risk.reasons?.length > 0 && (
            <ul className="list-disc pl-5 text-sm text-muted">
              {risk.reasons.map((r: string, i: number) => <li key={i}>{r}</li>)}
            </ul>
          )}
          <p className="text-xs text-muted">
            <a href="https://open-meteo.com/en/docs" target="_blank" rel="noopener noreferrer" className="underline text-accent min-h-0">
              {risk.attribution || "Weather data by Open-Meteo.com"}
            </a>
          </p>
        </Card>
      )}

      {alerts.length > 0 && (
        <Card className="space-y-2">
          <h2 className="font-bold text-ink">Active & Recent Alerts</h2>
          {alerts.map((a: any) => (
            <div key={a.id} className="p-3 rounded-xl bg-canvas border border-borderline flex items-center justify-between gap-2">
              <div>
                <div className="font-semibold text-ink">{a.title}</div>
                <div className="text-xs text-muted">{(a.reasons || []).join(" • ")}</div>
              </div>
              <StatusPill tone={a.level} label={a.level} />
            </div>
          ))}
        </Card>
      )}

      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-bold text-ink">Recent Scans ({scans.length})</h2>
          <Link to="/scan"><Button variant="secondary">New Scan</Button></Link>
        </div>
        {scans.length === 0 ? (
          <p className="text-sm text-muted">No scans uploaded for this field yet.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {scans.map((s: any) => (
              <Link key={s.id} to={`/result/${s.id}`} className="p-3 rounded-xl border border-borderline flex items-center gap-3 hover:border-accent/60">
                {s.image_url && <img src={s.image_url} alt="" className="w-16 h-16 rounded-lg object-cover shrink-0" />}
                <div className="min-w-0">
                  <div className="font-bold text-ink truncate">{s.top_threat_local_name || s.decision_state}</div>
                  <div className="text-xs text-muted">{s.created_at?.slice(0, 10)} • Severity: {s.severity?.bucket}</div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </Card>

      {escalations.length > 0 && (
        <Card className="space-y-2">
          <h2 className="font-bold text-ink">Expert Escalations</h2>
          {escalations.map((e: any) => (
            <div key={e.id} className="p-3 rounded-xl bg-canvas border border-borderline text-sm">
              <strong>{e.status.toUpperCase()}</strong> ({e.urgency}): {e.expert_reply || e.reason}
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
