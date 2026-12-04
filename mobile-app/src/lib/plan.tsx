/**
 * The signed-in user's plan (Free or Pro), loaded from GET /v1/me.
 *
 * The server decides everything (backend plans.py): whether a screening is
 * unlocked, how many Pro screenings are left, which features are on. The app
 * only shows it, so a modified app cannot unlock anything.
 */
import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from 'react';

import { api } from './api';
import type { PlanState } from './types';

type Ctx = {
  plan: PlanState | null;
  refresh: () => Promise<PlanState | null>;
  /** Use a plan the server just returned (after an ad, a purchase or a scan) */
  setPlan: (p: PlanState) => void;
};

const PlanContext = createContext<Ctx>({ plan: null, refresh: async () => null, setPlan: () => {} });

export function PlanProvider({ children }: { children: ReactNode }) {
  const [plan, setPlan] = useState<PlanState | null>(null);

  const refresh = useCallback(async () => {
    try {
      const me = await api.me();
      if (me.plan) setPlan(me.plan);
      return me.plan ?? null;
    } catch {
      return null;
    }
  }, []);

  useEffect(() => {
    let active = true;
    api
      .me()
      .then((me) => active && me.plan && setPlan(me.plan))
      .catch(() => {
        /* the home screen tries again when it opens */
      });
    return () => {
      active = false;
    };
  }, []);

  return <PlanContext.Provider value={{ plan, refresh, setPlan }}>{children}</PlanContext.Provider>;
}

export const usePlan = () => useContext(PlanContext);

/** "5 Dec 2026" */
export function shortDate(iso: string | null | undefined) {
  if (!iso) return '';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

/** One line for the plan chip on the home screen */
export function planSummary(plan: PlanState | null) {
  if (!plan) return '';
  if (!plan.enforced) return 'Screening is free during this demo';
  if (plan.plan === 'pro' && plan.tokens) {
    const left = plan.tokens.left;
    if (left > 0) return `${left} of ${plan.tokens.per_period} screenings left this month`;
    if (plan.ads.credits > 0) return `${plan.ads.credits} screening unlocked with ads`;
    return `No Pro screenings left until ${shortDate(plan.tokens.resets_at)}`;
  }
  const c = plan.ads.credits;
  return c > 0 ? `${c} screening${c > 1 ? 's' : ''} unlocked` : `Watch ${plan.ads.per_scan} short ads to unlock a screening`;
}
