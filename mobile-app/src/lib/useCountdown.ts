import { useEffect, useState } from 'react';

/** Seconds left before "send the code again" can be used. start(n) begins a new countdown. */
export function useCountdown() {
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (left <= 0) return;
    const t = setTimeout(() => setLeft((s) => s - 1), 1000);
    return () => clearTimeout(t);
  }, [left]);
  return { left, start: (s: number) => setLeft(s) };
}

/** Wait time from a 429 "wait" answer, if there is one */
export function retryIn(e: unknown): number | null {
  const d = (e as { data?: { retry_in?: number } })?.data;
  return typeof d?.retry_in === 'number' ? d.retry_in : null;
}
