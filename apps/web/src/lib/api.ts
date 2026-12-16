export type LangCode = "en" | "hi" | "mr" | "gu";

export interface CropItem {
  crop_id: string;
  common_name_en: string;
  scientific_name: string;
  tier: "trained" | "advisory";
  display_name: string;
  local_name_en: string;
  local_name_hi: string;
  local_name_mr: string;
  local_name_gu: string;
  advisory_note: string;
  source_name: string;
  source_url: string;
}

export interface InterventionItem {
  threat_id: string;
  crop_id: string;
  type: "cultural" | "biological" | "organic" | "chemical";
  active_ingredient_or_practice: string;
  formulation: string;
  dose: string;
  water_volume: string;
  waiting_period_days: string;
  application_notes: string;
  safety_notes: string;
  evidence_tier: "A" | "B" | "C";
  source_name: string;
  source_url: string;
  source_type: string;
  retrieved_at: string;
  status: string;
  localized_summary?: {
    text: string;
    used_ai: boolean;
    numeric_guard: string;
    fallback_used: boolean;
  };
}

export interface ScanResult {
  id: string;
  field_id?: string | null;
  image_url?: string | null;
  exif_stripped: boolean;
  crop_id?: string | null;
  crop_local_name?: string | null;
  stage: string;
  language: string;
  tier: "trained" | "advisory";
  tier_notice?: string | null;
  quality: { ok: boolean; reason: string; tip?: string; blur_score?: number; brightness?: number; leaf_coverage_pct?: number };
  predictions: { class_id: string; crop_id: string; threat_id: string | null; is_healthy: boolean; probability: number }[];
  severity: { lesion_pct: number; bucket: string; leaf_coverage_pct: number; note: string };
  risk: {
    image_evidence: number;
    weather_favourability: number;
    stage_susceptibility: number;
    season_fit: number;
    neighbour_signal: number;
    combined_risk_score: number;
    reasons: string[];
    weather?: {
      rule_id: string;
      rule_name: string;
      validation_status: string;
      published_accuracy: string;
      citation_url: string;
      applicability_note: string;
      attribution: string;
      summary?: Record<string, any>;
    };
  };
  decision_state: "likely" | "possible" | "uncertain" | "healthy" | "healthy_at_risk" | "advisory_only" | "retake_required";
  top_threat?: Record<string, any> | null;
  top_threat_local_name?: string | null;
  interventions: InterventionItem[];
  should_escalate: boolean;
  escalation_reason?: string | null;
  escalation_id?: string | null;
  gemini_second_opinion?: {
    used_ai: boolean;
    label: string;
    crop_guess: string;
    candidate_threats: string[];
    visible_symptoms: string;
    confidence_words: string;
  } | null;
  kcc_helpline?: {
    toll_free_number?: string;
    advisory_disclaimer?: string;
  };
  simulated: boolean;
  created_at?: string;
  escalation?: {
    id: string;
    status: string;
    urgency: string;
    reason: string;
    confirmed_threat_id?: string | null;
    expert_reply?: string | null;
    reply_language?: string | null;
    resolved_at?: string | null;
  } | null;
}

export interface FieldItem {
  id: string;
  name: string;
  crop_id: string;
  stage: string;
  sowing_date?: string | null;
  state: string;
  district: string;
  village_or_block?: string | null;
  lat: number;
  lon: number;
  simulated: boolean;
  risk_level: "low" | "watch" | "high" | "severe";
  active_alert_count: number;
  latest_scan_id?: string | null;
  latest_decision_state?: string | null;
}

export interface AlertItem {
  id: string;
  field_id: string;
  field_name: string;
  district: string;
  village_or_block?: string | null;
  lat: number;
  lon: number;
  crop_id: string;
  threat_id: string;
  level: "low" | "watch" | "high" | "severe";
  title: string;
  reasons: string[];
  status: string;
  is_outbreak_alert: boolean;
  simulated: boolean;
  created_at?: string | null;
}

export interface EscalationItem {
  id: string;
  scan_id: string;
  field_id?: string | null;
  farmer_id: string;
  status: "pending" | "in_review" | "resolved";
  urgency: "low" | "medium" | "high" | "critical";
  reason: string;
  confirmed_threat_id?: string | null;
  confirmed_label?: string | null;
  expert_id?: string | null;
  expert_reply?: string | null;
  reply_language?: string | null;
  farmer_consent_retrain: boolean;
  simulated: boolean;
  created_at?: string | null;
  resolved_at?: string | null;
  scan_preview?: ScanResult | null;
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    const txt = await resp.text();
    throw new Error(txt || `HTTP ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export const api = {
  health: () => req<any>("/api/health"),
  crops: (lang: string) => req<{ crops: CropItem[] }>(`/api/knowledge/crops?language=${lang}`),
  regions: () => req<{ regions: any[]; crop_seasons: any[] }>("/api/knowledge/regions"),
  threatDetail: (id: string, lang: string) => req<any>(`/api/knowledge/threat/${id}?language=${lang}`),
  metrics: () => req<any>("/api/metrics"),
  evidence: () => req<any>("/api/evidence"),
  scan: (formData: FormData) => req<ScanResult>("/api/scan", { method: "POST", body: formData }),
  getScan: (id: string) => req<ScanResult>(`/api/scan/${id}`),
  fields: (includeSimulated = true) => req<{ fields: FieldItem[] }>(`/api/fields?include_simulated=${includeSimulated}`),
  createField: (body: any) =>
    req<any>("/api/fields", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  fieldDetail: (id: string) => req<any>(`/api/fields/${id}`),
  fieldRisk: (fieldId: string) => req<any>(`/api/risk?field_id=${fieldId}`),
  alerts: (params: Record<string, string | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return req<{ alerts: AlertItem[]; kpis: any; simulated_present: boolean }>(`/api/alerts?${qs.toString()}`);
  },
  escalations: (includeSimulated = true) => req<{ escalations: EscalationItem[] }>(`/api/escalations?include_simulated=${includeSimulated}`),
  getEscalation: (id: string) => req<any>(`/api/escalations/${id}`),
  createEscalation: (body: { scan_id: string; reason: string; urgency?: string; farmer_consent_retrain?: boolean }) =>
    req<any>("/api/escalations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  resolveEscalation: (id: string, body: any, role = "expert", expertId = "expert_kvk_pune") =>
    req<any>(`/api/escalations/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", "X-Role": role, "X-User-Id": expertId },
      body: JSON.stringify(body),
    }),
  chat: (body: { question: string; crop_id?: string | null; language: string }) =>
    req<{ answer: string; sources: { title: string; source_name: string; url: string }[]; offer_escalation: boolean; used_ai: boolean; kcc_helpline: string }>(
      "/api/chat",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    ),
};
