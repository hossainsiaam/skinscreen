/** Shapes of the Backend API responses (see backend-api/app/main.py). */

export type RedFlag = { id: string; label: string };

export type ModelCard = {
  version: string | null;
  is_standin: boolean | null;
  backbone: string | null;
  feature_processing: string | null;
  classifier: string | null;
  final_model?: string | null;
  classes?: string[] | null;
  test_metrics?: {
    accuracy?: number | null;
    macro_f1?: number | null;
    roc_auc?: number | null;
    per_class?: { class: string; sensitivity: number; specificity: number; precision: number; f1: number }[];
  } | null;
};

export type AppInfo = {
  app_name: string;
  inference_online: boolean;
  classes: string[];
  model: ModelCard | null;
  red_flags: RedFlag[];
  body_sites: string[];
  consent_version: string;
  disclaimer: string;
  uncertain_threshold: number;
};

export type Consent = {
  accepted: boolean;
  allow_image_storage: boolean;
  allow_research_use?: boolean;
  version: string;
  updated_at?: string;
};

/** The user's plan as the server sees it (backend plans.py). */
export type PlanState = {
  plan: 'free' | 'pro';
  plan_name: string;
  option: string | null;
  expires_at: string | null;
  tokens: { per_period: number; used: number; left: number; resets_at: string } | null;
  ads: { per_scan: number; watched: number; credits: number; seconds: number };
  features: { gradcam: boolean; banner_ads: boolean; report_download: boolean; history_days: number | null };
  can_scan: boolean;
  enforced: boolean;
  payments_mode: string;
};

export type ProOption = { id: string; months: number; days: number; price_bdt: number; per_month_bdt: number; label: string };

export type PlanCatalog = {
  currency: string;
  payments_mode: string;
  free: { id: 'free'; name: string; price_bdt: number; features: string[]; limits?: string[] };
  pro: { id: 'pro'; name: string; features: string[]; limits?: string[]; options: ProOption[] };
};

export type Me = { uid: string; email: string | null; consent: Consent | null; plan?: PlanState };

export type QualityIssue = { code: string; severity: 'error' | 'warning'; message: string };

export type QualityReport = {
  ok: boolean;
  can_continue: boolean;
  issues: QualityIssue[];
  /** Model gate: min_side, blur, brightness, contrast. Local fallback: blur_score, skin_ratio, ... */
  metrics: Record<string, number>;
  /** Set when the backend rejected a scan: "poor_quality" or "not_skin" */
  code?: string;
  message?: string;
};

export type Guidance = {
  title: string;
  what_it_is: string;
  next_steps: string[];
  see_doctor_if: string[];
};

export type Risk = { level: 'high' | 'consult' | 'routine'; red_flags: string[]; message: string };

export type Scan = {
  id: string;
  created_at: string;
  status: 'ok' | 'inconclusive';
  /** "Dermatitis" | "Normal Skin" | "Psoriasis" | "Other Disease" (from the model) */
  predicted_class: string;
  /** Closest trained class. Differs from predicted_class only for "Other Disease". */
  closest_class?: string;
  final_model?: string | null;
  confidence: number;
  probabilities: Record<string, number>;
  neutrosophic: { T: number; I: number; F: number } | null;
  risk: Risk;
  guidance: Guidance;
  disclaimer: string;
  body_site: string | null;
  image_saved: boolean;
  thumbnail_base64: string | null;
  quality: QualityReport['metrics'];
  quality_warnings: string[];
  gate?: { maha: number | null; skin_ratio: number | null } | null;
  model: ModelCard;
  timing: Record<string, number | null>;
  gradcam_base64?: string | null;
  image_base64?: string | null;
  /** Only on a new scan: what unlocked it, and the plan afterwards */
  paid_with?: 'token' | 'ad' | 'free';
  plan?: PlanState;
};

export type ScanSummary = Pick<
  Scan,
  'id' | 'created_at' | 'status' | 'predicted_class' | 'confidence' | 'body_site' | 'image_saved' | 'thumbnail_base64'
> & { risk_level: Risk['level'] | null };
