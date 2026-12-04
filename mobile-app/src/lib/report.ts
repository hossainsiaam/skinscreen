/**
 * Pro feature: a PDF report of one result, for the user's own records or to show a doctor.
 * Built on the phone with expo-print (HTML to PDF) and shared with expo-sharing.
 * On the web the browser's print window opens instead, where "Save as PDF" works.
 */
import { File } from 'expo-file-system';
import * as Print from 'expo-print';
import * as Sharing from 'expo-sharing';
import { Platform } from 'react-native';

import { formatDate, pct } from './format';
import type { Scan } from './types';

const esc = (t: string) =>
  t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/** base64 of a local photo (the fresh scan's photo is not on the server unless the user saved it) */
async function localBase64(uri: string): Promise<string | null> {
  try {
    if (uri.startsWith('data:')) return uri.split(',', 2)[1] ?? null;
    if (Platform.OS === 'web') {
      const blob = await (await fetch(uri)).blob();
      return await new Promise((resolve) => {
        const r = new FileReader();
        r.onload = () => resolve(String(r.result).split(',', 2)[1] ?? null);
        r.onerror = () => resolve(null);
        r.readAsDataURL(blob);
      });
    }
    return await new File(uri).base64();
  } catch {
    return null;
  }
}

function html(scan: Scan, photo: string | null, gradcam: string | null, email: string | null) {
  const isOther = scan.predicted_class === 'Other Disease';
  const probs = Object.entries(scan.probabilities).sort((a, b) => b[1] - a[1]);
  const li = (items: string[]) => items.map((i) => `<li>${esc(i)}</li>`).join('');
  const img = (b64: string | null, caption: string) =>
    b64
      ? `<figure><img src="data:image/jpeg;base64,${b64}"/><figcaption>${esc(caption)}</figcaption></figure>`
      : '';
  return `<!DOCTYPE html><html><head><meta charset="utf-8"/>
<style>
  body { font-family: Helvetica, Arial, sans-serif; color: #18262B; margin: 32px; font-size: 13px; line-height: 1.5; }
  h1 { font-size: 22px; margin: 0; color: #0E6B63; }
  h2 { font-size: 15px; margin: 22px 0 6px; }
  .meta { color: #5E6E73; margin-top: 4px; }
  .result { background: #F2E4D8; border-radius: 12px; padding: 14px 16px; margin-top: 18px; }
  .result .title { font-size: 19px; font-weight: bold; }
  table { border-collapse: collapse; width: 100%; margin-top: 4px; }
  td { padding: 5px 8px; border-bottom: 1px solid #DFE5E3; }
  td.num { text-align: right; width: 90px; }
  .images { display: flex; gap: 12px; margin-top: 8px; }
  figure { margin: 0; flex: 1; }
  img { width: 100%; border-radius: 8px; }
  figcaption { color: #5E6E73; font-size: 11px; margin-top: 4px; }
  .note { margin-top: 24px; padding-top: 10px; border-top: 1px solid #DFE5E3; color: #5E6E73; font-size: 11px; }
</style></head><body>
  <h1>SkinScreen screening report</h1>
  <div class="meta">${esc(formatDate(scan.created_at))}${scan.body_site ? `, ${esc(scan.body_site)}` : ''}${
    email ? ` &middot; ${esc(email)}` : ''
  } &middot; Scan ${esc(scan.id)}</div>

  <div class="result">
    <div class="title">${esc(scan.guidance.title)}</div>
    ${isOther ? '' : `<div>Confidence for ${esc(scan.predicted_class.toLowerCase())}: <b>${pct(scan.confidence)}</b></div>`}
    ${scan.status === 'inconclusive' ? '<div>The confidence is too low to rely on this result.</div>' : ''}
  </div>

  ${photo || gradcam ? `<h2>Photo and heat map</h2><div class="images">${img(photo, 'Your photo')}${img(
    gradcam,
    'Heat map: red and yellow areas show where the app looked most',
  )}</div>` : ''}

  <h2>${isOther ? 'Similarity to the known classes' : 'All results'}</h2>
  <table>${probs.map(([k, v]) => `<tr><td>${esc(k)}</td><td class="num">${pct(v, 1)}</td></tr>`).join('')}</table>

  <h2>What is it?</h2><p>${esc(scan.guidance.what_it_is)}</p>
  <h2>What you can do</h2><ul>${li(scan.guidance.next_steps)}</ul>
  <h2>See a doctor if</h2><ul>${li(scan.guidance.see_doctor_if)}</ul>
  ${scan.risk.message ? `<p><b>${esc(scan.risk.message)}</b></p>` : ''}

  <div class="note">${esc(scan.disclaimer)}</div>
</body></html>`;
}

export async function shareReport(scan: Scan, opts: { localPhotoUri?: string | null; email?: string | null }) {
  const photo = scan.image_base64 ?? (opts.localPhotoUri ? await localBase64(opts.localPhotoUri) : null);
  const page = html(scan, photo, scan.gradcam_base64 ?? null, opts.email ?? null);
  if (Platform.OS === 'web') {
    await Print.printAsync({ html: page });
    return;
  }
  const { uri } = await Print.printToFileAsync({ html: page });
  if (await Sharing.isAvailableAsync()) {
    await Sharing.shareAsync(uri, { mimeType: 'application/pdf', UTI: 'com.adobe.pdf', dialogTitle: 'SkinScreen report' });
  } else {
    await Print.printAsync({ uri });
  }
}
