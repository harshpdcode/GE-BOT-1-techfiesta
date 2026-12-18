import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, ChevronDown, ExternalLink, HelpCircle, ShieldAlert, ShieldCheck, Sprout } from "lucide-react";
import { useTranslation } from "react-i18next";
import { InterventionItem } from "../../lib/api";

export function Button({
  variant = "primary",
  className = "",
  children,
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
}) {
  const styles: Record<string, string> = {
    primary: "bg-accent text-white hover:bg-accent-deep active:scale-[0.98] shadow-sm",
    secondary: "bg-surface text-ink border border-borderline hover:bg-accent-soft/40 active:scale-[0.98]",
    danger: "bg-status-red text-white hover:opacity-90 active:scale-[0.98]",
    ghost: "bg-transparent text-ink hover:bg-borderline/40",
  };
  return (
    <button
      {...rest}
      className={`min-h-[48px] px-5 py-3 rounded-[16px] font-semibold inline-flex items-center justify-center gap-2 transition-all duration-200 hover:-translate-y-0.5 active:translate-y-0 active:scale-[0.98] disabled:opacity-50 disabled:cursor-not-allowed ${styles[variant]} ${className}`}
    >
      {children}
    </button>
  );
}

export function Card({ className = "", children }: { className?: string; children: React.ReactNode }) {
  return (
    <motion.div whileHover={{ y: -2 }} transition={{ duration: 0.18 }} className={`bg-surface border border-borderline rounded-[22px] shadow-[0_8px_26px_rgba(31,42,36,0.06)] p-4 sm:p-5 ${className}`}>
      {children}
    </motion.div>
  );
}

export function ExpandableCard({ title, value, icon, children, open, onToggle, className = "" }: { title: string; value: React.ReactNode; icon?: React.ReactNode; children?: React.ReactNode; open: boolean; onToggle: () => void; className?: string }) {
  return <motion.section layout whileHover={{ y: -2 }} transition={{ duration: 0.18 }} className={`self-start overflow-hidden rounded-[20px] border border-borderline bg-surface shadow-sm ${className}`}>
    <button type="button" aria-expanded={open} onClick={onToggle} className="flex min-h-[76px] w-full items-center justify-between gap-3 p-4 text-left">
      <span className="flex min-w-0 items-center gap-3">{icon}<span className="min-w-0"><span className="block text-xs font-semibold text-muted">{title}</span><span className="block truncate text-lg font-bold text-ink">{value}</span></span></span>
      <ChevronDown className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden="true" />
    </button>
    <AnimatePresence initial={false}>{open && <motion.div key="body" initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.22 }} className="overflow-hidden"><div className="border-t border-borderline px-4 py-3 text-sm text-muted">{children}</div></motion.div>}</AnimatePresence>
  </motion.section>;
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`animate-pulse rounded-xl bg-borderline/70 ${className}`} />;
}

export function MetricTile({
  label,
  value,
  leftSub,
  rightSub,
  accent = "green",
  icon,
}: {
  label: string;
  value: string | number;
  leftSub?: string;
  rightSub?: string;
  accent?: "green" | "amber" | "red" | "blue";
  icon?: React.ReactNode;
}) {
  const topBar: Record<string, string> = {
    green: "border-t-[3px] border-t-accent",
    amber: "border-t-[3px] border-t-status-amber",
    red: "border-t-[3px] border-t-status-red",
    blue: "border-t-[3px] border-t-status-blue",
  };
  const iconBg: Record<string, string> = {
    green: "bg-accent-soft text-accent-deep",
    amber: "bg-amber-50 text-status-amber",
    red: "bg-red-50 text-status-red",
    blue: "bg-blue-50 text-status-blue",
  };
  return (
    <div className={`bg-surface border border-borderline ${topBar[accent]} rounded-[16px] shadow-[0_2px_10px_rgba(31,42,36,0.04)] p-4 flex flex-col justify-between gap-3`}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-muted">{label}</span>
        {icon && <span className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${iconBg[accent]}`}>{icon}</span>}
      </div>
      <div className="text-2xl sm:text-3xl font-bold text-ink tracking-tight">{value}</div>
      {(leftSub || rightSub) && (
        <div className="flex items-center justify-between gap-2 text-xs pt-2 border-t border-borderline/60">
          <span className="font-semibold text-accent-deep truncate">{leftSub}</span>
          <span className="text-muted font-medium shrink-0">{rightSub}</span>
        </div>
      )}
    </div>
  );
}

export function StatusPill({
  tone,
  label,
}: {
  tone: "healthy" | "low" | "watch" | "possible" | "high" | "severe" | "likely" | "info" | "healthy_at_risk" | "unknown" | "uncertain" | "advisory_only" | "retake_required";
  label: string;
}) {
  const map: Record<string, { bg: string; icon: React.ReactNode }> = {
    healthy: { bg: "bg-accent-soft text-accent-deep border-accent/25", icon: <CheckCircle2 className="w-4 h-4 shrink-0" /> },
    low: { bg: "bg-accent-soft text-accent-deep border-accent/25", icon: <CheckCircle2 className="w-4 h-4 shrink-0" /> },
    watch: { bg: "bg-amber-50 text-amber-900 border-status-amber/40", icon: <AlertTriangle className="w-4 h-4 text-status-amber shrink-0" /> },
    possible: { bg: "bg-amber-50 text-amber-900 border-status-amber/40", icon: <AlertTriangle className="w-4 h-4 text-status-amber shrink-0" /> },
    high: { bg: "bg-red-50 text-red-900 border-status-red/40", icon: <ShieldAlert className="w-4 h-4 text-status-red shrink-0" /> },
    severe: { bg: "bg-red-50 text-red-900 border-status-red/50", icon: <ShieldAlert className="w-4 h-4 text-status-red shrink-0" /> },
    likely: { bg: "bg-red-50 text-red-900 border-status-red/40", icon: <ShieldAlert className="w-4 h-4 text-status-red shrink-0" /> },
    info: { bg: "bg-blue-50 text-blue-900 border-status-blue/40", icon: <Sprout className="w-4 h-4 text-status-blue shrink-0" /> },
    healthy_at_risk: { bg: "bg-blue-50 text-blue-900 border-status-blue/40", icon: <AlertTriangle className="w-4 h-4 text-status-blue shrink-0" /> },
    advisory_only: { bg: "bg-amber-50 text-amber-900 border-status-amber/40", icon: <HelpCircle className="w-4 h-4 text-status-amber shrink-0" /> },
    uncertain: { bg: "bg-stone-100 text-stone-800 border-stone-300", icon: <HelpCircle className="w-4 h-4 text-stone-600 shrink-0" /> },
    unknown: { bg: "bg-stone-100 text-stone-800 border-stone-300", icon: <HelpCircle className="w-4 h-4 text-stone-600 shrink-0" /> },
    retake_required: { bg: "bg-stone-100 text-stone-800 border-stone-300", icon: <HelpCircle className="w-4 h-4 text-stone-600 shrink-0" /> },
  };
  const cfg = map[tone] || map.unknown;
  return (
    <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border text-sm font-semibold ${cfg.bg}`}>
      {cfg.icon}
      <span>{label}</span>
    </span>
  );
}

export function Gauge({ valuePct, label, sublabel }: { valuePct: number; label: string; sublabel?: string }) {
  const clamped = Math.max(0, Math.min(100, Math.round(valuePct)));
  const r = 36;
  const circ = 2 * Math.PI * r;
  const color = clamped >= 50 ? "#C8453B" : clamped >= 20 ? "#D98E04" : "#2F7D5B";

  return (
    <div className="flex items-center gap-4">
      <div className="relative w-24 h-24 shrink-0">
        <svg viewBox="0 0 96 96" className="w-24 h-24 -rotate-90">
          <circle cx="48" cy="48" r={r} fill="none" stroke="#E7E4DC" strokeWidth="9" />
          <motion.circle
            cx="48"
            cy="48"
            r={r}
            fill="none"
            stroke={color}
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={circ}
            initial={{ strokeDashoffset: circ }}
            animate={{ strokeDashoffset: circ * (1 - clamped / 100) }}
            transition={{ duration: 0.55, ease: "easeOut" }}
          />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center font-bold text-lg text-ink">
          {clamped}%
        </div>
      </div>
      <div>
        <div className="font-bold text-ink">{label}</div>
        {sublabel && <div className="text-sm text-muted">{sublabel}</div>}
      </div>
    </div>
  );
}

export function SourceChip({
  tier,
  sourceName,
  sourceUrl,
  retrievedAt,
}: {
  tier: "A" | "B" | "C" | string;
  sourceName: string;
  sourceUrl: string;
  retrievedAt?: string;
}) {
  const { t } = useTranslation();
  const tierColors: Record<string, string> = {
    A: "bg-accent-soft text-accent-deep",
    B: "bg-blue-50 text-status-blue",
    C: "bg-amber-50 text-amber-800",
  };
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted pt-2 border-t border-borderline/70">
      <span className={`px-2 py-0.5 rounded-md font-bold ${tierColors[tier] || "bg-stone-100 text-stone-700"}`}>
        Tier {tier}
      </span>
      <span className="font-medium text-ink">{sourceName}</span>
      {retrievedAt && <span>• {t("result.last_checked")}: {retrievedAt}</span>}
      {sourceUrl && (
        <a
          href={sourceUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-accent font-semibold underline min-h-0 py-0.5"
        >
          {t("result.source_open")} <ExternalLink className="w-3.5 h-3.5" />
        </a>
      )}
    </div>
  );
}

export function ActionCard({ index, item }: { index: number; item: InterventionItem }) {
  const { t } = useTranslation();
  const stepTag = index === 1 ? "Now" : index === 2 ? "This week" : "Follow-up";
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, delay: Math.min(index * 0.08, 0.32) }}
    >
      <Card className="space-y-2">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded-full bg-accent text-white font-bold flex items-center justify-center shrink-0">
              {index}
            </span>
            <div>
              <span className="text-xs uppercase tracking-wide text-accent font-bold">{stepTag} • {item.type}</span>
              <h4 className="font-bold text-ink leading-snug">{item.active_ingredient_or_practice}</h4>
            </div>
          </div>
          {item.formulation && item.formulation !== "N/A" && (
            <span className="text-xs px-2 py-1 rounded-lg bg-canvas border border-borderline text-muted font-medium">
              {item.formulation}
            </span>
          )}
        </div>

        <p className="text-ink leading-relaxed">
          {item.localized_summary?.text || item.application_notes}
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-sm bg-canvas rounded-xl p-2.5 border border-borderline/60">
          <div><span className="text-muted">Dose:</span> <strong className="text-ink">{item.dose}</strong></div>
          <div><span className="text-muted">Water:</span> <strong className="text-ink">{item.water_volume}</strong></div>
          <div><span className="text-muted">{t("result.waiting_period")}:</span> <strong className="text-ink">{item.waiting_period_days} {t("result.days")}</strong></div>
        </div>

        <div className="flex items-start gap-2 text-xs text-muted bg-amber-50/70 border border-amber-200/80 rounded-xl p-2.5">
          <ShieldCheck className="w-4 h-4 text-status-amber shrink-0 mt-0.5" />
          <span>{item.safety_notes} {item.type === "chemical" ? t("result.read_label") : ""}</span>
        </div>

        <SourceChip
          tier={item.evidence_tier}
          sourceName={item.source_name}
          sourceUrl={item.source_url}
          retrievedAt={item.retrieved_at}
        />
      </Card>
    </motion.div>
  );
}

export type ProvenanceSource =
  | "measured_by_robot"
  | "robot"
  | "entered_by_user"
  | "computed"
  | "external_api"
  | "knowledge_base"
  | "simulator"
  | "simulated"
  | "team_provided_unverified"
  | string;

export function ProvenanceBadge({
  source,
  timestamp,
  className = "",
}: {
  source: ProvenanceSource;
  timestamp?: string | null;
  className?: string;
}) {
  const { t } = useTranslation();
  const s = (source || "computed").toLowerCase();
  const styles: Record<string, { bg: string; label: string }> = {
    measured_by_robot: { bg: "bg-emerald-50 text-emerald-800 border-emerald-200", label: t("provenance.measured_by_robot") },
    robot: { bg: "bg-emerald-50 text-emerald-800 border-emerald-200", label: t("provenance.measured_by_robot") },
    entered_by_user: { bg: "bg-blue-50 text-blue-800 border-blue-200", label: t("provenance.entered_by_user") },
    computed: { bg: "bg-slate-100 text-slate-700 border-slate-200", label: t("provenance.computed") },
    external_api: { bg: "bg-sky-50 text-sky-800 border-sky-200", label: t("provenance.external_api") },
    knowledge_base: { bg: "bg-accent-soft text-accent-deep border-accent/25", label: t("provenance.knowledge_base") },
    simulator: { bg: "bg-amber-100 text-amber-900 border-amber-300", label: t("provenance.simulator") },
    simulated: { bg: "bg-amber-100 text-amber-900 border-amber-300", label: t("provenance.simulator") },
    team_provided_unverified: { bg: "bg-amber-50 text-amber-900 border-amber-200", label: t("provenance.team_provided_unverified") },
  };
  const cfg = styles[s] || { bg: "bg-canvas text-muted border-borderline", label: source };
  const shortTime = timestamp ? String(timestamp).slice(0, 16).replace("T", " ") : "";

  return (
    <span
      title={shortTime ? `${cfg.label} (${shortTime})` : cfg.label}
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border ${cfg.bg} ${className}`}
    >
      <span>{cfg.label}</span>
      {shortTime && <span className="opacity-75 hidden sm:inline">• {shortTime}</span>}
    </span>
  );
}

export function EmptyStateIllustration({
  title,
  description,
  action,
  icon = "field",
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  icon?: "field" | "robot" | "soil" | "healthy";
}) {
  return (
    <div className="rounded-[16px] border border-dashed border-borderline bg-canvas/60 p-6 text-center flex flex-col items-center justify-center gap-3">
      <svg width="64" height="56" viewBox="0 0 64 56" fill="none" aria-hidden="true">
        <rect x="4" y="8" width="56" height="40" rx="12" fill="#E6F1EA" stroke="#2F7D5B" strokeOpacity="0.35" />
        {icon === "robot" ? (
          <>
            <rect x="20" y="20" width="24" height="16" rx="4" fill="#2F7D5B" />
            <circle cx="27" cy="28" r="2.5" fill="#FFFFFF" />
            <circle cx="37" cy="28" r="2.5" fill="#FFFFFF" />
            <line x1="32" y1="14" x2="32" y2="20" stroke="#1F5A41" strokeWidth="2.5" />
          </>
        ) : icon === "soil" ? (
          <>
            <path d="M16 36 C24 28, 40 28, 48 36" stroke="#8B5E3C" strokeWidth="3" strokeLinecap="round" />
            <path d="M32 32 V18 M32 24 C26 24, 24 18, 29 16 M32 22 C38 22, 40 16, 35 14" stroke="#2F7D5B" strokeWidth="2.5" strokeLinecap="round" />
          </>
        ) : (
          <>
            <path d="M16 38 L28 24 L38 32 L48 20" stroke="#2F7D5B" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
            <circle cx="48" cy="20" r="3" fill="#D98E04" />
          </>
        )}
      </svg>
      <div className="space-y-1 max-w-md">
        <div className="font-bold text-ink">{title}</div>
        <p className="text-sm text-muted">{description}</p>
      </div>
      {action}
    </div>
  );
}

