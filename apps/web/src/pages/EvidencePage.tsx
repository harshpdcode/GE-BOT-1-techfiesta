import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import { Card, StatusPill } from "../components/ui/Primitives";
import { PageSkeleton } from "../components/ui/PageSkeleton";

export function EvidencePage() {
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    api.evidence().then(setData).catch(() => {});
  }, []);

  if (!data) return <PageSkeleton kind="evidence" />;

  const m = data.metrics || {};
  const lab = m.lab_test;
  const fld = m.field_test;

  const chartData = lab && fld
    ? [
        { metric: "Top-1 Acc (%)", Lab: +(lab.top1_accuracy * 100).toFixed(1), Field: +(fld.top1_accuracy * 100).toFixed(1) },
        { metric: "Crop-Aware (%)", Lab: +(lab.crop_aware_top1_accuracy * 100).toFixed(1), Field: +(fld.crop_aware_top1_accuracy * 100).toFixed(1) },
        { metric: "Top-3 Acc (%)", Lab: +(lab.top3_accuracy * 100).toFixed(1), Field: +(fld.top3_accuracy * 100).toFixed(1) },
        { metric: "Accepted @ Threshold (%)", Lab: +(lab.accepted_accuracy_at_threshold * 100).toFixed(1), Field: +(fld.accepted_accuracy_at_threshold * 100).toFixed(1) },
      ]
    : [];

  const datasetLines = String(data.datasets_markdown || "")
    .split("\n")
    .filter((ln) => ln.startsWith("| **"))
    .map((ln) => ln.split("|").map((c) => c.trim()).filter(Boolean));

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold text-ink">How It Works, Measured Evidence &amp; Limitations</h1>
        <p className="text-sm text-muted">
          All numbers below are loaded dynamically from <code>ml/reports/metrics.json</code>, <code>knowledge/verification_report.md</code>, and <code>ml/DATASETS.md</code>.
        </p>
      </div>

      {/* Model Card & Metrics */}
      {lab && fld ? (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-xl font-bold text-ink">Model Card: {m.architecture}</h2>
              <p className="text-xs text-muted">
                {m.num_classes} classes • Temperature T = {m.temperature_scaling} • FP32 ONNX: {m.latency?.fp32?.mean_ms} ms ({m.latency?.fp32?.size_mb} MB)
              </p>
            </div>
            <StatusPill tone="info" label={`Expert-Confirmed Cases: ${m.cases_confirmed_by_experts ?? 0}`} />
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="p-3 rounded-xl bg-canvas border border-borderline">
              <div className="text-xs text-muted">Lab Top-1 (n={lab.samples})</div>
              <div className="text-2xl font-bold text-ink">{(lab.top1_accuracy * 100).toFixed(1)}%</div>
            </div>
            <div className="p-3 rounded-xl bg-canvas border border-borderline">
              <div className="text-xs text-muted">Field Top-1 (n={fld.samples})</div>
              <div className="text-2xl font-bold text-ink">{(fld.top1_accuracy * 100).toFixed(1)}%</div>
            </div>
            <div className="p-3 rounded-xl bg-canvas border border-borderline">
              <div className="text-xs text-muted">Field Accepted Acc</div>
              <div className="text-2xl font-bold text-accent">{(fld.accepted_accuracy_at_threshold * 100).toFixed(1)}%</div>
            </div>
            <div className="p-3 rounded-xl bg-canvas border border-borderline">
              <div className="text-xs text-muted">Field Abstain -&gt; Expert</div>
              <div className="text-2xl font-bold text-status-amber">{(fld.abstain_rate * 100).toFixed(1)}%</div>
            </div>
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E7E4DC" />
                <XAxis dataKey="metric" />
                <YAxis domain={[0, 100]} />
                <Tooltip />
                <Legend />
                <Bar dataKey="Lab" fill="#3B6EA5" radius={[6, 6, 0, 0]} />
                <Bar dataKey="Field" fill="#2F7D5B" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="text-xs text-muted">
            Honest Lab-vs-Field Top-1 Gap: <strong>{m.lab_vs_field_top1_gap_pct}%</strong>. Own-field phone test status: <strong>{m.own_field_test?.status}</strong>.
          </p>
        </Card>
      ) : (
        <Card className="text-status-amber font-semibold">Model not trained yet — metrics.json unavailable.</Card>
      )}

      {/* Knowledge Verification Summary */}
      <Card className="space-y-2">
        <h2 className="text-lg font-bold text-ink">Knowledge Base Source Verification</h2>
        <div className="flex flex-wrap gap-3 text-sm">
          <StatusPill tone="healthy" label={`Passed: ${data.knowledge_verification?.passed ?? 0}`} />
          <StatusPill tone="high" label={`Failed: ${data.knowledge_verification?.failed ?? 0}`} />
          <StatusPill tone="watch" label={`UNVERIFIED (Blocked from UI): ${data.knowledge_verification?.unverified ?? 0}`} />
        </div>
      </Card>

      {/* Dataset Licences */}
      <Card className="space-y-3 overflow-x-auto">
        <h2 className="text-lg font-bold text-ink">Dataset Registry &amp; Licence Audit</h2>
        <table className="w-full text-left text-xs sm:text-sm border-collapse">
          <thead>
            <tr className="border-b border-borderline text-muted">
              <th className="py-2 pr-3">Dataset</th>
              <th className="py-2 pr-3">Licence</th>
              <th className="py-2 pr-3">Setting</th>
              <th className="py-2">Status</th>
            </tr>
          </thead>
          <tbody>
            {datasetLines.map((cols, idx) => (
              <tr key={idx} className="border-b border-borderline/60">
                <td className="py-2 pr-3 font-semibold text-ink">{cols[0]?.replace(/\*\*/g, "")}</td>
                <td className="py-2 pr-3">{cols[2]}</td>
                <td className="py-2 pr-3">{cols[4]}</td>
                <td className="py-2">{cols[6]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {/* Weather Rules */}
      <Card className="space-y-2">
        <h2 className="text-lg font-bold text-ink">Weather Risk Rules &amp; Validation Scope</h2>
        <div className="space-y-2 text-sm">
          {(data.weather_rules || []).map((r: any) => (
            <div key={r.rule_id} className="p-3 rounded-xl bg-canvas border border-borderline">
              <div className="font-bold text-ink">{r.rule_name}</div>
              <div className="text-xs text-muted">{r.published_accuracy} • {r.applicability_note}</div>
            </div>
          ))}
        </div>
      </Card>

      {/* Assumptions, Limitations, Intended Users */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="space-y-2">
          <h3 className="font-bold text-ink">Assumptions</h3>
          <ul className="list-disc pl-5 text-sm text-muted space-y-1">
            {(data.assumptions || []).map((x: string, i: number) => <li key={i}>{x}</li>)}
          </ul>
        </Card>
        <Card className="space-y-2">
          <h3 className="font-bold text-ink">Limitations</h3>
          <ul className="list-disc pl-5 text-sm text-muted space-y-1">
            {(data.limitations || []).map((x: string, i: number) => <li key={i}>{x}</li>)}
          </ul>
        </Card>
        <Card className="space-y-2">
          <h3 className="font-bold text-ink">Intended Users</h3>
          <ul className="list-disc pl-5 text-sm text-muted space-y-1">
            {(data.intended_users || []).map((x: string, i: number) => <li key={i}>{x}</li>)}
          </ul>
        </Card>
      </div>
    </div>
  );
}
