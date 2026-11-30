/**
 * The scan in progress, shared by the scan screens
 * (instructions -> preview -> quality -> analyzing -> result).
 * Kept in memory only; nothing here is written to the phone's storage.
 */
import { useSyncExternalStore } from 'react';

import type { PickedImage } from './image';
import type { QualityReport, Scan } from './types';

export type ScanDraft = {
  image: PickedImage | null;
  source: 'camera' | 'library' | null;
  bodySite: string | null;
  redFlags: string[];
  saveImage: boolean;
  quality: QualityReport | null;
  acceptWarnings: boolean;
  result: Scan | null;
};

const empty: ScanDraft = {
  image: null,
  source: null,
  bodySite: null,
  redFlags: [],
  saveImage: false,
  quality: null,
  acceptWarnings: false,
  result: null,
};

let state: ScanDraft = { ...empty };
const listeners = new Set<() => void>();

export const scanDraft = {
  get: () => state,
  set(patch: Partial<ScanDraft>) {
    state = { ...state, ...patch };
    listeners.forEach((l) => l());
  },
  reset(patch: Partial<ScanDraft> = {}) {
    state = { ...empty, ...patch };
    listeners.forEach((l) => l());
  },
  subscribe(l: () => void) {
    listeners.add(l);
    return () => listeners.delete(l);
  },
};

export function useScanDraft(): ScanDraft {
  return useSyncExternalStore(scanDraft.subscribe, scanDraft.get, scanDraft.get);
}
