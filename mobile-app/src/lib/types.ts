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

export type Me = { uid: string; email: string | null; consent: Consent | null };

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
};

export type ScanSummary = Pick<
  Scan,
  'id' | 'created_at' | 'status' | 'predicted_class' | 'confidence' | 'body_site' | 'image_saved' | 'thumbnail_base64'
> & { risk_level: Risk['level'] | null };
