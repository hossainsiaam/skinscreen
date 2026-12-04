/**
 * Result Screen (Figure 2.3.2): predicted disease, confidence score,
 * Grad-CAM heatmap and the medical-consultation disclaimer. Also used to open
 * an older scan from History.
 */
import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams, useNavigation } from 'expo-router';
import { useCallback, useEffect, useLayoutEffect, useState } from 'react';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { ConfirmButton } from '../../../components/ConfirmButton';
import { ModelBanner } from '../../../components/ModelBanner';
import { Banner, Bullet, Button, Card, ErrorView, H3, Loading, P, ProgressBar, Screen } from '../../../components/ui';
import { api } from '../../../lib/api';
import { useAppInfo } from '../../../lib/appInfo';
import { formatDate, jpegUri, pct } from '../../../lib/format';
import { usePlan } from '../../../lib/plan';
import { shareReport } from '../../../lib/report';
import { scanDraft } from '../../../lib/scanDraft';
import { useSession } from '../../../lib/session';
import type { Scan } from '../../../lib/types';
import { colors, font, fonts, radius, space } from '../../../theme';

export default function Result() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const navigation = useNavigation();
  const { info } = useAppInfo();
  const { plan } = usePlan();
  const { user } = useSession();
  const [reportBusy, setReportBusy] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);
  const fresh = scanDraft.get().result;
  const [scan, setScan] = useState<Scan | null>(fresh?.id === id ? fresh : null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<'photo' | 'gradcam'>('gradcam');
  const [showTech, setShowTech] = useState(false);
  const isFresh = fresh?.id === id;

  const load = useCallback(async () => {
    try {
      setScan(await api.getScan(id));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    if (scan) return;
    let active = true;
    api
      .getScan(id)
      .then((s) => active && setScan(s))
      .catch((e: Error) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [id, scan]);

  useLayoutEffect(() => {
    navigation.setOptions({ title: isFresh ? 'Your result' : 'Scan result' });
  }, [navigation, isFresh]);

  if (error && !scan) return <ErrorView message={error} onRetry={load} />;
  if (!scan) return <Loading />;

  const localPhoto = isFresh ? scanDraft.get().image?.uri : null;
  const photoUri = localPhoto ?? jpegUri(scan.image_base64);
  const gradcamUri = jpegUri(scan.gradcam_base64);
  const shown = view === 'gradcam' && gradcamUri ? gradcamUri : photoUri;
  const inconclusive = scan.status === 'inconclusive';
  const isOther = scan.predicted_class === 'Other Disease';
  const closest = scan.closest_class ?? scan.predicted_class;
  const flagLabels = scan.risk.red_flags.map((f) => info.red_flags.find((r) => r.id === f)?.label ?? f);
  const probs = Object.entries(scan.probabilities).sort((a, b) => b[1] - a[1]);
  const tone =
    scan.risk.level === 'high'
      ? { bg: colors.dangerSoft, fg: colors.danger, sub: '#7A3A30' }
      : inconclusive || isOther
        ? { bg: colors.warningSoft, fg: colors.warning, sub: '#6E5424' }
        : scan.predicted_class === 'Normal Skin'
          ? { bg: colors.primarySoft, fg: colors.primary, sub: '#3D5C57' }
          : { bg: colors.sand, fg: colors.primary, sub: '#6B5A4C' };

  return (
    <Screen>
      <ModelBanner model={scan.model} />

      {scan.risk.level === 'high' ? (
        <Banner tone="danger" title="Please see a doctor soon" icon="medkit">
          <P>{scan.risk.message}</P>
          {flagLabels.map((l) => (
            <Bullet key={l} color={colors.danger}>
              {l}
            </Bullet>
          ))}
        </Banner>
      ) : null}

      {/* ---------- main result ---------- */}
      <View style={[styles.hero, { backgroundColor: tone.bg }]}>
        <Text style={[font.small, { color: tone.sub }]}>
          {formatDate(scan.created_at)}
          {scan.body_site ? `, ${scan.body_site}` : ''}
        </Text>
        <Text testID="result-title" style={[font.h1, { marginTop: 6, color: colors.ink }]}>
          {scan.guidance.title}
        </Text>
        {inconclusive ? (
          <P style={{ marginTop: space.sm, color: tone.sub }}>
            The best guess was {scan.predicted_class}, but the confidence is too low to rely on.
          </P>
        ) : null}
        {isOther ? (
          <P style={{ marginTop: space.sm, color: tone.sub }}>
            The photo is unlike every condition the app knows. The closest known class was {closest}, but that is not
            a diagnosis.
          </P>
        ) : (
          <View style={{ marginTop: space.lg }}>
            <View style={styles.bigRow}>
              <Text style={[styles.bigNum, { color: tone.fg }]}>{pct(scan.confidence)}</Text>
              <Text style={[font.body, { color: tone.sub, flex: 1, marginLeft: space.md }]}>
                Confidence for {scan.predicted_class.toLowerCase()}
              </Text>
            </View>
            <ProgressBar value={scan.confidence} color={tone.fg} />
          </View>
        )}
      </View>

      {/* ---------- photo / Grad-CAM ---------- */}
      {photoUri || gradcamUri ? (
        <Card>
          <View style={styles.segment}>
            {(['gradcam', 'photo'] as const).map((v) => (
              <Pressable
                key={v}
                onPress={() => setView(v)}
                style={[styles.segBtn, view === v && styles.segBtnOn]}
                accessibilityRole="tab"
                accessibilityState={{ selected: view === v }}
              >
                <Text style={[font.small, { fontFamily: fonts.bodySemi, color: view === v ? '#fff' : colors.text }]}>
                  {v === 'gradcam' ? 'Heat map' : 'Your photo'}
                </Text>
              </Pressable>
            ))}
          </View>
          {shown ? (
            <Image source={{ uri: shown }} style={styles.photo} resizeMode="contain" accessibilityLabel={view} />
          ) : (
            <P muted>This image was not saved.</P>
          )}
          {view === 'gradcam' ? (
            <P muted style={{ marginTop: space.sm }}>
              Red and yellow areas show where the app looked most when it decided on {closest.toLowerCase()}. Blue
              areas mattered less. The heat map is a rough guide, not an exact outline of the problem.
            </P>
          ) : null}
        </Card>
      ) : (
        <Card>
          <P muted>The photo was not saved for this scan, so it cannot be shown.</P>
        </Card>
      )}

      {/* ---------- all classes ---------- */}
      <Card>
        <H3>{isOther ? 'Similarity to the known classes' : 'All results'}</H3>
        {probs.map(([name, p]) => (
          <View key={name} style={{ marginVertical: space.xs }}>
            <View style={styles.confRow}>
              <Text style={font.body}>{name}</Text>
              <Text style={font.body}>{pct(p, 1)}</Text>
            </View>
            <ProgressBar value={p} color={name === closest && !isOther ? colors.primary : colors.muted} />
          </View>
        ))}
      </Card>

      {/* ---------- guidance ---------- */}
      <Card>
        <H3>What is it?</H3>
        <P>{scan.guidance.what_it_is}</P>
        <H3 style={{ marginTop: space.md }}>What you can do</H3>
        {scan.guidance.next_steps.map((s) => (
          <Bullet key={s} icon="checkmark-circle-outline">
            {s}
          </Bullet>
        ))}
        <H3 style={{ marginTop: space.sm }}>See a doctor if</H3>
        {scan.guidance.see_doctor_if.map((s) => (
          <Bullet key={s} icon="alert-circle-outline" color={colors.warning}>
            {s}
          </Bullet>
        ))}
      </Card>

      {scan.risk.level !== 'high' ? <Banner tone="info">{scan.risk.message}</Banner> : null}

      <View style={styles.disclaimer} testID="disclaimer">
        <Ionicons name="shield-checkmark-outline" size={20} color={colors.muted} />
        <Text style={[font.small, { flex: 1 }]}>{scan.disclaimer}</Text>
      </View>

      {/* ---------- report (Pro) ---------- */}
      {reportError ? <Banner tone="danger">{reportError}</Banner> : null}
      {plan?.features.report_download ? (
        <Button
          testID="download-report"
          title="Download report (PDF)"
          icon="document-text-outline"
          variant="secondary"
          loading={reportBusy}
          onPress={async () => {
            setReportBusy(true);
            setReportError(null);
            try {
              await shareReport(scan, { localPhotoUri: localPhoto, email: user?.email ?? null });
            } catch (e) {
              setReportError((e as Error).message || 'The report could not be made.');
            } finally {
              setReportBusy(false);
            }
          }}
        />
      ) : plan ? (
        <Button
          testID="report-locked"
          title="Download report (Pro)"
          icon="lock-closed-outline"
          variant="ghost"
          onPress={() => router.push('/plans')}
        />
      ) : null}

      {/* ---------- technical details (useful for the demo and viva) ---------- */}
      <Pressable onPress={() => setShowTech((s) => !s)} style={styles.techToggle}>
        <Text style={[font.small, { fontFamily: fonts.bodySemi, color: colors.primaryDark }]}>
          {showTech ? 'Hide' : 'Show'} technical details
        </Text>
        <Ionicons name={showTech ? 'chevron-up' : 'chevron-down'} size={16} color={colors.primaryDark} />
      </Pressable>
      {showTech ? (
        <Card>
          <Tech k="Pipeline" v={`${scan.model.backbone} → ${scan.model.feature_processing} → ${scan.model.classifier}`} />
          {scan.final_model ?? scan.model.final_model ? (
            <Tech k="Final decision by" v={String(scan.final_model ?? scan.model.final_model)} />
          ) : null}
          {scan.gate?.maha != null ? (
            <Tech
              k="Skin check"
              v={`distance ${Math.round(scan.gate.maha)}, skin-coloured area ${pct(scan.gate.skin_ratio ?? 0)}`}
            />
          ) : null}
          <Tech k="Model version" v={scan.model.version ?? '-'} />
          {scan.neutrosophic ? (
            <Tech
              k="Neutrosophic T / I / F"
              v={`${scan.neutrosophic.T.toFixed(3)} / ${scan.neutrosophic.I.toFixed(3)} / ${scan.neutrosophic.F.toFixed(3)}`}
            />
          ) : null}
          <Tech k="Inference time" v={`${scan.timing.total_ms ?? '-'} ms (CNN ${scan.timing.cnn_ms ?? '-'} ms)`} />
          {scan.timing.backend_total_ms ? <Tech k="Server total" v={`${scan.timing.backend_total_ms} ms`} /> : null}
          <Tech
            k="Photo quality"
            v={`sharpness ${scan.quality.blur ?? scan.quality.blur_score ?? '-'}, brightness ${scan.quality.brightness ?? '-'}`}
          />
          {scan.quality_warnings.length ? <Tech k="Quality warnings" v={scan.quality_warnings.join(', ')} /> : null}
          <Tech k="Photo saved" v={scan.image_saved ? 'Yes' : 'No'} />
        </Card>
      ) : null}

      {isFresh ? (
        <>
          <Button
            testID="scan-again"
            title="Scan again"
            icon="camera"
            onPress={() => {
              const keep = scanDraft.get().saveImage;
              scanDraft.reset({ saveImage: keep });
              router.dismissTo('/scan/instructions');
            }}
          />
          <Button title="Done" variant="secondary" onPress={() => router.dismissAll()} />
        </>
      ) : (
        <ConfirmButton
          title="Delete this scan"
          icon="trash-outline"
          confirmText="Delete this scan and its photos permanently?"
          onConfirm={async () => {
            await api.deleteScan(scan.id);
            router.back();
          }}
        />
      )}
    </Screen>
  );
}

function Tech({ k, v }: { k: string; v: string }) {
  return (
    <View style={{ marginBottom: space.sm }}>
      <Text style={font.small}>{k}</Text>
      <Text style={[font.body, { fontSize: 14 }]}>{v}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  hero: { borderRadius: 24, padding: 20, marginBottom: space.md },
  bigRow: { flexDirection: 'row', alignItems: 'center', marginBottom: space.sm },
  bigNum: { fontFamily: fonts.display, fontSize: 48, lineHeight: 52, letterSpacing: -1.5 },
  confRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginVertical: space.xs },
  photo: { width: '100%', aspectRatio: 1, borderRadius: radius.md, backgroundColor: colors.ink },
  segment: {
    flexDirection: 'row',
    backgroundColor: colors.bg,
    borderRadius: radius.pill,
    padding: 4,
    marginBottom: space.md,
  },
  segBtn: { flex: 1, paddingVertical: 10, borderRadius: radius.pill, alignItems: 'center' },
  segBtnOn: { backgroundColor: colors.primary },
  disclaimer: {
    flexDirection: 'row',
    gap: space.sm,
    padding: space.md,
    marginBottom: space.sm,
  },
  techToggle: { flexDirection: 'row', alignItems: 'center', gap: 4, alignSelf: 'center', padding: space.sm },
});
