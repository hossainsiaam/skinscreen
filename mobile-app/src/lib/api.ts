/**
 * Backend API client. Every signed-in request carries the Firebase ID token
 * (or the dev token) as "Authorization: Bearer <token>".
 */
import { File } from 'expo-file-system';
import { Platform } from 'react-native';

import { config } from './config';
import type { AppInfo, Consent, Me, PlanCatalog, PlanState, QualityReport, Scan, ScanSummary } from './types';

export class ApiError extends Error {
  status: number;
  code: string;
  data: unknown;
  constructor(message: string, status: number, code = 'error', data: unknown = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.data = data;
  }
}

type TokenGetter = () => Promise<string | null>;
let getToken: TokenGetter = async () => null;

/** Called once by the SessionProvider so the API can fetch a fresh token per request. */
export function setTokenGetter(fn: TokenGetter) {
  getToken = fn;
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE';
  json?: unknown;
  form?: FormData;
  auth?: boolean;
  timeoutMs?: number;
};

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', json, form, auth = true, timeoutMs = 30000 } = opts;
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (auth) {
    const token = await getToken();
    if (!token) throw new ApiError('You are signed out. Please sign in again.', 401, 'signed_out');
    headers.Authorization = `Bearer ${token}`;
  }
  let body: BodyInit | undefined;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  } else if (form) {
    body = form; // fetch sets the multipart boundary itself
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(`${config.apiUrl}${path}`, { method, headers, body, signal: controller.signal });
  } catch (e) {
    const aborted = (e as Error)?.name === 'AbortError';
    if (__DEV__) console.warn(`[api] ${method} ${path} failed before reaching the server:`, e);
    throw new ApiError(
      aborted
        ? 'The server took too long to answer. Please try again.'
        : 'Cannot reach the server. Check your internet connection and try again.' +
            (__DEV__ ? ` (${(e as Error)?.message ?? e})` : ''),
      0,
      aborted ? 'timeout' : 'offline',
    );
  } finally {
    clearTimeout(timer);
  }

  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    const detail = data?.detail;
    if (detail && typeof detail === 'object' && detail.code) {
      throw new ApiError(detail.message ?? 'Request failed', res.status, detail.code, detail);
    }
    const msg = typeof detail === 'string' ? detail : `Request failed (${res.status})`;
    throw new ApiError(msg, res.status, res.status === 429 ? 'rate_limited' : 'error', data);
  }
  return data as T;
}

/**
 * Builds the multipart "image" field.
 * Web: a Blob. Native: an expo-file-system File. Since SDK 57 the global fetch
 * on iOS and Android is expo/fetch, which does NOT accept the old React Native
 * {uri, name, type} object, so a File (which implements Blob) is required.
 */
async function imageForm(uri: string, fields: Record<string, string> = {}): Promise<FormData> {
  const form = new FormData();
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    form.append('image', blob, 'scan.jpg');
  } else {
    form.append('image', new File(uri) as unknown as Blob, 'scan.jpg');
  }
  Object.entries(fields).forEach(([k, v]) => form.append(k, v));
  return form;
}

export const api = {
  info: () => request<AppInfo>('/v1/info', { auth: false, timeoutMs: 20000 }),
  health: () => request<{ status: string; inference: { status: string; model_loaded: boolean } }>('/health', { auth: false }),

  me: () => request<Me>('/v1/me'),
  setConsent: (c: Omit<Consent, 'updated_at'>) => request<Me>('/v1/me/consent', { method: 'PUT', json: c }),
  deleteMyData: () => request<{ deleted_scans: number }>('/v1/me/data', { method: 'DELETE' }),

  qualityCheck: async (uri: string) =>
    request<QualityReport>('/v1/quality-check', { method: 'POST', form: await imageForm(uri), timeoutMs: 45000 }),

  createScan: async (
    uri: string,
    opts: { saveImage: boolean; bodySite: string | null; redFlags: string[]; acceptWarnings: boolean },
  ) =>
    request<Scan>('/v1/scans', {
      method: 'POST',
      // 2 minutes: a free server that was asleep can take about a minute to wake up
      timeoutMs: 120000,
      form: await imageForm(uri, {
        save_image: String(opts.saveImage),
        body_site: opts.bodySite ?? '',
        red_flags: opts.redFlags.join(','),
        accept_warnings: String(opts.acceptWarnings),
      }),
    }),

  // Email codes (no sign in needed). purpose: signup | reset | verify
  sendCode: (email: string, purpose: 'signup' | 'reset' | 'verify') =>
    request<{ ok: boolean; expires_in: number; resend_in: number }>('/v1/auth/code', {
      method: 'POST',
      auth: false,
      json: { email, purpose },
    }),
  signupWithCode: (email: string, code: string, password: string) =>
    request<{ ok: boolean }>('/v1/auth/signup', { method: 'POST', auth: false, json: { email, code, password } }),
  resetWithCode: (email: string, code: string, password: string) =>
    request<{ ok: boolean }>('/v1/auth/reset', { method: 'POST', auth: false, json: { email, code, password } }),
  verifyWithCode: (email: string, code: string) =>
    request<{ ok: boolean }>('/v1/auth/verify', { method: 'POST', auth: false, json: { email, code } }),

  listScans: (limit = 30) => request<{ items: ScanSummary[] }>(`/v1/scans?limit=${limit}`),
  getScan: (id: string) => request<Scan>(`/v1/scans/${encodeURIComponent(id)}`),
  deleteScan: (id: string) => request<{ deleted: string }>(`/v1/scans/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  // Plans (backend plans.py)
  plans: () => request<PlanCatalog>('/v1/plans', { auth: false }),
  purchase: (option: string) => request<PlanState>('/v1/plans/purchase', { method: 'POST', json: { option } }),
  cancelPlan: () => request<PlanState>('/v1/plans/cancel', { method: 'POST' }),
  adStart: () => request<{ ad_id: string; seconds: number }>('/v1/ads/start', { method: 'POST' }),
  adReward: (adId: string) => request<PlanState>('/v1/ads/reward', { method: 'POST', json: { ad_id: adId } }),
};
