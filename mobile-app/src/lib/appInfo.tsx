/**
 * Public info from GET /v1/info: model classes, red-flag questions, body sites,
 * disclaimer. Loaded once at start-up. If the server cannot be reached, the
 * app falls back to the built-in values below so the first screens still work.
 */
import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from 'react';

import { api } from './api';
import type { AppInfo } from './types';

export const FALLBACK_INFO: AppInfo = {
  app_name: 'SkinScreen',
  inference_online: false,
  classes: ['Dermatitis', 'Normal Skin', 'Psoriasis', 'Other Disease'],
  model: null,
  red_flags: [
    { id: 'spreading_fast', label: 'The rash is spreading quickly' },
    { id: 'fever', label: 'Fever, chills or feeling very unwell' },
    { id: 'infection_signs', label: 'Pus, yellow crusts, oozing or warm swollen skin' },
    { id: 'large_area', label: 'It covers a large part of the body' },
    { id: 'severe_pain', label: 'Severe pain, burning or swelling' },
    { id: 'blisters_peeling', label: 'Blisters or skin peeling off in sheets' },
    { id: 'sensitive_area', label: 'It affects the eyes, mouth or genitals' },
    { id: 'joint_pain', label: 'Painful or swollen joints' },
  ],
  body_sites: ['Scalp', 'Face', 'Neck', 'Chest', 'Back', 'Abdomen', 'Arm', 'Elbow', 'Hand', 'Leg', 'Knee', 'Foot', 'Other'],
  consent_version: '1.0',
  disclaimer:
    'This is a screening result from the app, not a medical diagnosis. It can be wrong. Please consult a qualified doctor or dermatologist before starting any treatment.',
  uncertain_threshold: 0.5,
};

type Ctx = { info: AppInfo; online: boolean | null; refresh: () => Promise<void> };
const AppInfoContext = createContext<Ctx>({ info: FALLBACK_INFO, online: null, refresh: async () => {} });

export function AppInfoProvider({ children }: { children: ReactNode }) {
  const [info, setInfo] = useState<AppInfo>(FALLBACK_INFO);
  const [online, setOnline] = useState<boolean | null>(null);

  const apply = useCallback((data: AppInfo) => {
    setInfo({ ...FALLBACK_INFO, ...data, classes: data.classes?.length ? data.classes : FALLBACK_INFO.classes });
    setOnline(true);
  }, []);

  const refresh = useCallback(async () => {
    try {
      apply(await api.info());
    } catch {
      setOnline(false);
    }
  }, [apply]);

  useEffect(() => {
    let active = true;
    api
      .info()
      .then((data) => active && apply(data))
      .catch(() => active && setOnline(false));
    return () => {
      active = false;
    };
  }, [apply]);

  return <AppInfoContext.Provider value={{ info, online, refresh }}>{children}</AppInfoContext.Provider>;
}

export const useAppInfo = () => useContext(AppInfoContext);
