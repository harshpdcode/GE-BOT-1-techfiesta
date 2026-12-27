export type LangCode =
  | "en"
  | "hi"
  | "mr"
  | "gu"
  | "pa"
  | "bn"
  | "ta"
  | "te"
  | "kn"
  | "ml"
  | "or";

export interface AuthUser {
  id: string;
  name: string;
  phone: string;
  email?: string | null;
  role: "farmer" | "admin";
  is_agronomist: boolean;
  is_active: boolean;
  language: string;
  district: string;
  state: string;
  taluka?: string | null;
  village?: string | null;
  onboarding_status: string;
  consents?: Record<string, any>;
  last_login_at?: string | null;
}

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
  plot_id?: string | null;
  cell_id?: string | null;
  source?: string;
  image_url?: string | null;
  exif_stripped: boolean;
  crop_id?: string | null;
  crop_local_name?: string | null;
  stage: string;
  language: string;
  tier: "trained" | "advisory";
  tier_notice?: string | null;
  quality: {
    ok: boolean;
    reason: string;
    tip?: string;
    blur_score?: number;
    brightness?: number;
    leaf_coverage_pct?: number;
    detected_plant?: string | null;
    scope_confidence?: "high" | "medium" | "low";
  };
  predictions: {
    class_id: string;
    crop_id: string;
    threat_id: string | null;
    is_healthy: boolean;
    probability: number;
  }[];
  severity: {
    lesion_pct: number;
    bucket: string;
    leaf_coverage_pct: number;
    note: string;
  };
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
  decision_state:
    | "likely"
    | "possible"
    | "uncertain"
    | "healthy"
    | "healthy_at_risk"
    | "advisory_only"
    | "retake_required";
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
    crop_mismatch?: boolean;
    observed_crop?: string | null;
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
  geometry_geojson?: any;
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

export interface FarmItem {
  id: string;
  user_id: string;
  name: string;
  state: string;
  district: string;
  taluka: string;
  village: string;
  boundary_geojson: any;
  area_m2: number;
  area_conversions?: {
    area_m2: number;
    hectares: number;
    acres: number;
    guntha: number;
    bigha?: number | null;
  };
  centroid_lat: number;
  centroid_lon: number;
  land_type: string;
  water_source: string;
  irrigation_method: string;
  soil_type: string;
  practice: string;
  plots?: PlotItem[];
}

export interface PlotItem {
  id: string;
  farm_id: string;
  name: string;
  geometry_geojson: any;
  area_m2: number;
  area_conversions?: {
    area_m2: number;
    hectares: number;
    acres: number;
    guntha: number;
  };
  crop_id: string;
  variety?: string | null;
  sowing_date?: string | null;
  expected_harvest_date?: string | null;
  previous_crop_id?: string | null;
  irrigation_method?: string | null;
  stage: string;
  centroid_lat: number;
  centroid_lon: number;
  cell_size_m?: number;
  notes?: string | null;
  cell_summary?: {
    green: number;
    yellow: number;
    red: number;
    grey: number;
    total: number;
  };
}

export interface PlotCellItem {
  id: string;
  plot_id: string;
  row: number;
  col: number;
  geometry_geojson: any;
  centroid_lat: number;
  centroid_lon: number;
  status: "green" | "yellow" | "red" | "grey";
  leaf_state: string;
  soil_state: string;
  plant_state: string;
  reasons: string[];
  last_observed_at?: string | null;
  confidence?: number | null;
  source?: string | null;
  computed_at?: string | null;
}

export function getCookie(name: string): string {
  if (typeof document === "undefined") return "";
  const m = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
  return m ? decodeURIComponent(m[2]) : "";
}

async function fetchWithTimeout(url: string, init: RequestInit, timeoutMs = 60_000): Promise<Response> {
  const controller = new AbortController();
  const parentSignal = init.signal;
  const abortFromCaller = () => controller.abort(parentSignal?.reason);
  if (parentSignal?.aborted) abortFromCaller();
  else parentSignal?.addEventListener("abort", abortFromCaller, { once: true });
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    return await fetch(url, { credentials: "include", ...init, signal: controller.signal });
  } catch (error) {
    if (controller.signal.aborted && !parentSignal?.aborted) {
      throw new Error("The server took too long to respond. Please retry in a moment.");
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
    parentSignal?.removeEventListener("abort", abortFromCaller);
  }
}

async function performRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const headers = new Headers(init?.headers || {});
  if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
    const csrf = getCookie("gebot_csrf");
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }
  const resp = await fetchWithTimeout(url, { ...init, headers });
  if (resp.status === 401 && !url.includes("/api/auth/")) {
    // Try silent refresh once
    const refResp = await fetchWithTimeout("/api/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: getCookie("gebot_csrf") ? { "X-CSRF-Token": getCookie("gebot_csrf") } : {},
    });
    if (refResp.ok) {
      const retryHeaders = new Headers(init?.headers || {});
      if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
        const csrf2 = getCookie("gebot_csrf");
        if (csrf2) retryHeaders.set("X-CSRF-Token", csrf2);
      }
      const retry = await fetchWithTimeout(url, { ...init, headers: retryHeaders });
      if (retry.ok) return (await retry.json()) as T;
    }
  }
  if (!resp.ok) {
    const txt = await resp.text();
    let msg = txt || `HTTP ${resp.status}`;
    try {
      const parsed = JSON.parse(txt);
      if (parsed.detail) {
        msg = typeof parsed.detail === "string" ? parsed.detail : JSON.stringify(parsed.detail);
      }
    } catch {
      // keep raw text
    }
    throw new Error(msg);
  }
  return (await resp.json()) as T;
}

let activeApiRequests = 0;
async function req<T>(url: string, init?: RequestInit): Promise<T> {
  activeApiRequests += 1;
  window.dispatchEvent(new CustomEvent("gebot:network", { detail: { pending: activeApiRequests > 0 } }));
  try {
    return await performRequest<T>(url, init);
  } finally {
    activeApiRequests = Math.max(0, activeApiRequests - 1);
    window.dispatchEvent(new CustomEvent("gebot:network", { detail: { pending: activeApiRequests > 0 } }));
  }
}

export const api = {
  // Auth
  privacyNotice: (lang: string) =>
    req<{ language: string; title: string; points: string[]; kcc_toll_free: string }>(
      `/api/auth/privacy-notice?language=${lang}`
    ),
  csrf: () => req<{ csrf_token: string }>("/api/auth/csrf"),
  me: () => req<{ user: AuthUser }>("/api/auth/me"),
  updateProfile: (body: { name: string; email: string | null }) =>
    req<{ user: AuthUser }>("/api/auth/profile", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  login: (body: { identifier: string; password: string }) =>
    req<{ user: AuthUser; csrf_token: string }>("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  register: (body: {
    name: string;
    phone: string;
    email?: string;
    password: string;
    language: string;
    consent_data_use: boolean;
    consent_photo_use: boolean;
    consent_exif_location: boolean;
  }) =>
    req<{ user: AuthUser; csrf_token: string }>("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  logout: () => req<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  changePassword: (body: { current_password: string; new_password: string }) =>
    req<{ ok: boolean }>("/api/auth/change-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  // Onboarding
  onboardingLgd: (params?: { state?: string; district?: string; taluka?: string }) => {
    const qs = new URLSearchParams();
    if (params?.state) qs.set("state", params.state);
    if (params?.district) qs.set("district", params.district);
    if (params?.taluka) qs.set("taluka", params.taluka);
    return req<any>(`/api/onboarding/lgd?${qs.toString()}`);
  },
  getOnboarding: () => req<any>("/api/onboarding"),
  saveOnboardingStep: (step: number, body: any) =>
    req<any>(`/api/onboarding/step/${step}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  // Farms, Plots & Map
  geocode: (q: string) => req<{ results: { display_name: string; lat: number; lon: number }[] }>(`/api/geocode?q=${encodeURIComponent(q)}`),
  farms: () => req<{ farms: FarmItem[] }>("/api/farms"),
  getFarm: (farmId: string) => req<any>(`/api/farms/${farmId}`),
  createFarm: (body: any) =>
    req<any>("/api/farms", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  updateFarm: (farmId: string, body: any) =>
    req<any>(`/api/farms/${farmId}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  createPlot: (farmId: string, body: any) =>
    req<any>(`/api/farms/${farmId}/plots`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  updatePlot: (plotId: string, body: any) =>
    req<any>(`/api/plots/${plotId}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  deletePlot: (plotId: string) => req<any>(`/api/plots/${plotId}`, { method: "DELETE" }),
  splitPlot: (plotId: string, body: { mode?: "grid" | "line"; rows?: number; cols?: number; line_coords?: number[][] }) =>
    req<any>(`/api/plots/${plotId}/split`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  plotCells: (plotId: string, asOfDate?: string) =>
    req<{ plot_id: string; cells: PlotCellItem[]; zone_rules_meta?: any }>(
      `/api/plots/${plotId}/cells${asOfDate ? `?as_of_date=${encodeURIComponent(asOfDate)}` : ""}`
    ),
  cellDetail: (cellId: string) => req<any>(`/api/cells/${cellId}`),
  startPatrol: (farmId: string) => req<any>(`/api/farms/${farmId}/patrols/start`, { method: "POST" }),
  serviceRequests: () => req<{ service_requests: any[] }>("/api/service-requests"),
  createServiceRequest: (body: { farm_id?: string | null; request_type?: string; preferred_date?: string; notes?: string }) =>
    req<any>("/api/service-requests", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),

  // Soil Health Card
  soilRatings: () => req<any>("/api/knowledge/soil-ratings"),
  plotSoilTests: (plotId: string) => req<{ plot_id: string; soil_tests: any[] }>(`/api/plots/${plotId}/soil-tests`),
  addPlotSoilTest: (plotId: string, body: any) =>
    req<any>(`/api/plots/${plotId}/soil-tests`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),

  // Farmer Agronomy & Dashboard
  myRobot: () => req<{ robot: any | null; patrols: any[]; patrols_this_month: number; telemetry: any[]; commands: any[] }>("/api/my-robot"),
  pairMyRobot: (code: string) => req<any>("/api/my-robot/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) }),
  saveRobotConnection: (ip_address: string) => req<any>("/api/my-robot/connection", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ip_address }) }),
  queueRobotCommand: (command_type: string) => req<any>("/api/my-robot/commands", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ command_type }) }),
  products: () => req<{ products: any[] }>("/api/products"),
  farmerDashboard: (params?: { farm_id?: string; plot_id?: string; language?: string; include_simulated?: boolean }) => {
    const qs = new URLSearchParams();
    if (params?.farm_id) qs.set("farm_id", params.farm_id);
    if (params?.plot_id) qs.set("plot_id", params.plot_id);
    if (params?.language) qs.set("language", params.language);
    if (params?.include_simulated !== undefined) qs.set("include_simulated", String(params.include_simulated));
    return req<any>(`/api/dashboard/farmer?${qs.toString()}`);
  },
  nextCrop: (plotId: string, body?: { water_available?: string; include_simulated?: boolean }) =>
    req<any>(`/api/plots/${plotId}/next-crop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    }),
  calculateFertilizerPlan: (plotId: string, body: any) =>
    req<any>(`/api/plots/${plotId}/fertilizer-plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  fertilizerPlans: (plotId: string) => req<{ plans: any[] }>(`/api/plots/${plotId}/fertilizer-plans`),

  // Core Knowledge, Scans, Fields & Alerts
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
  resolveEscalation: (id: string, body: any) =>
    req<any>(`/api/escalations/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  chat: (body: { question: string; crop_id?: string | null; language: string }) =>
    req<{
      answer: string;
      sources: { title: string; source_name: string; url: string }[];
      offer_escalation: boolean;
      used_ai: boolean;
      kcc_helpline: string;
    }>("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),

  // Admin Control Center
  adminOverview: (includeSimulated = true) => req<any>(`/api/admin/overview?include_simulated=${includeSimulated}`),
  adminRegionalMap: () => req<any>("/api/admin/regional-map"),
  adminRegionalMapForUser: (userId?: string) => req<any>(`/api/admin/regional-map${userId ? `?user_id=${encodeURIComponent(userId)}` : ""}`),
  adminUsers: (q = "", role = "") => {
    const qs = new URLSearchParams();
    if (q) qs.set("q", q);
    if (role) qs.set("role", role);
    return req<{ users: any[] }>(`/api/admin/users?${qs.toString()}`);
  },
  adminUserDetail: (userId: string) => req<any>(`/api/admin/users/${userId}`),
  adminUpdateUser: (userId: string, body: { name: string; email: string | null }) =>
    req<{ user: AuthUser }>(`/api/admin/users/${userId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  adminSetUserPassword: (userId: string, password: string) =>
    req<{ user_id: string; password_updated: boolean }>(`/api/admin/users/${userId}/password`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    }),
  adminSetUserDemoAccess: (userId: string, enabled: boolean) => req<any>(`/api/admin/users/${userId}/demo-access?enabled=${enabled}`, { method: "PATCH" }),
  demoAccess: () => req<{ enabled: boolean; robot_count: number; robots: any[]; fields: any[] }>("/api/auth/demo-access"),
  adminSetUserStatus: (userId: string, isActive: boolean) =>
    req<any>(`/api/admin/users/${userId}/status?is_active=${isActive}`, {
      method: "PATCH",
    }),
  adminResetTempPassword: (userId: string) =>
    req<{ user_id: string; temporary_password: string; note: string }>(`/api/admin/users/${userId}/temp-password`, {
      method: "POST",
    }),
  adminDeleteUser: (userId: string) => req<any>(`/api/admin/users/${userId}`, { method: "DELETE" }),
  adminRobots: () => req<{ robots: any[] }>("/api/admin/robots"),
  adminRobotFarms: () => req<{ farms: { id: string; user_id: string; owner_name: string; name: string; district: string; state: string }[] }>("/api/admin/robot-farms"),
  adminCreateRobot: (body: { name: string; serial: string; owner_user_id?: string; farm_id?: string; firmware?: string }) =>
    req<any>("/api/admin/robots", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  adminRotateRobotToken: (robotId: string) => req<any>(`/api/admin/robots/${robotId}/rotate-token`, { method: "POST" }),
  adminAssignRobot: (robotId: string, body: { owner_user_id?: string; farm_id?: string }) =>
    req<any>(`/api/admin/robots/${robotId}/assign`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ farm_id: body.farm_id || null }) }),
  adminServiceRequests: () => req<{ service_requests: any[] }>("/api/admin/service-requests"),
  adminUpdateServiceRequest: (id: string, body: { status: string; assigned_robot_id?: string | null; notes?: string }) =>
    req<any>(`/api/admin/service-requests/${id}?status=${encodeURIComponent(body.status)}${body.assigned_robot_id ? `&assigned_robot_id=${encodeURIComponent(body.assigned_robot_id)}` : ""}`, { method: "PATCH" }),
  adminProducts: () => req<{ products: any[] }>("/api/products"),
  adminCreateProduct: (body: any) =>
    req<any>("/api/admin/products", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  adminUpdateProduct: (id: string, body: any) =>
    req<any>(`/api/admin/products/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  adminKnowledge: () => req<any>("/api/admin/knowledge"),
  adminAddIntervention: (body: any) =>
    req<any>("/api/admin/knowledge/interventions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  adminVerifyKnowledge: () => req<any>("/api/admin/knowledge/verify", { method: "POST" }),
  adminTranslations: () => req<{ translations: any[] }>("/api/admin/translations"),
  adminUpdateTranslation: (id: number, status: string) =>
    req<any>(`/api/admin/translations/${id}?status=${encodeURIComponent(status)}`, { method: "PATCH" }),
  adminAuditLog: () => req<{ audit_log: any[] }>("/api/admin/audit-log"),
};
