import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api, AlertItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { Card, StatusPill } from "../components/ui/Primitives";

export function AlertsPage() {
  const { t } = useTranslation();
  const { includeSimulated } = useAppPrefs();
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [level, setLevel] = useState("");

  useEffect(() => {
    api.alerts({ include_simulated: includeSimulated, level: level || undefined })
      .then((r) => setAlerts(r.alerts))
      .catch(() => {});
  }, [includeSimulated, level]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-ink">{t("nav.alerts")}</h1>
        <select
          value={level}
          onChange={(e) => setLevel(e.target.value)}
          className="rounded-[14px] border border-borderline bg-surface px-3 py-2 text-sm font-semibold"
        >
          <option value="">All levels</option>
          <option value="severe">Severe</option>
          <option value="high">High</option>
          <option value="watch">Watch</option>
          <option value="low">Low</option>
        </select>
      </div>

      {alerts.length === 0 ? (
        <Card className="text-muted">No alerts matching this filter.</Card>
      ) : (
        <div className="space-y-3">
          {alerts.map((al) => (
            <Card key={al.id} className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <StatusPill tone={al.level} label={al.level.toUpperCase()} />
                  {al.is_outbreak_alert && <StatusPill tone="high" label="NEARBY OUTBREAK" />}
                  {al.simulated && <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-900 font-bold">SIMULATED</span>}
                </div>
                <span className="text-xs text-muted">{al.created_at?.slice(0, 10)}</span>
              </div>
              <h3 className="font-bold text-ink">{al.title}</h3>
              <p className="text-sm text-muted">
                <Link to={`/fields/${al.field_id}`} className="underline text-accent font-semibold min-h-0">
                  {al.field_name}
                </Link>{" "}
                • {al.village_or_block ? `${al.village_or_block}, ` : ""}{al.district} • Crop: {al.crop_id}
              </p>
              {al.reasons?.length > 0 && (
                <ul className="list-disc pl-5 text-sm text-ink">
                  {al.reasons.map((r, idx) => <li key={idx}>{r}</li>)}
                </ul>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
