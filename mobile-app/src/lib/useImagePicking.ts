import { router } from 'expo-router';
import { useState } from 'react';

import { PickError, pickImage } from './image';
import { scanDraft } from './scanDraft';

/** Shared by the instructions and quality screens: pick a photo, then go to the preview. */
export function useImagePicking(mode: 'push' | 'replace' = 'push') {
  const [busy, setBusy] = useState<'camera' | 'library' | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function pick(source: 'camera' | 'library') {
    setError(null);
    setBusy(source);
    try {
      const image = await pickImage(source);
      if (!image) return; // user cancelled
      scanDraft.set({ image, source, quality: null, acceptWarnings: false, result: null });
      if (mode === 'push') router.push('/scan/preview');
      else router.dismissTo('/scan/preview');
    } catch (e) {
      setError(e instanceof PickError ? e.message : `Could not open the ${source}: ${(e as Error).message}`);
    } finally {
      setBusy(null);
    }
  }

  return { pick, busy, error };
}
