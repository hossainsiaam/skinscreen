import { Redirect, router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { Banner, Button, Card, Screen } from '../../../components/ui';
import { api, ApiError } from '../../../lib/api';
import { usePlan } from '../../../lib/plan';
import { scanDraft, useScanDraft } from '../../../lib/scanDraft';
import type { QualityReport } from '../../../lib/types';
import { colors, font, fonts, space } from '../../../theme';

const STAGES = [
  'Uploading your photo securely',
  'Checking that the photo is clear and shows skin',
  'Preparing the photo',
  'Looking for signs of each skin condition',
  'Making the heat map of where the app looked',
];

/** "AI Analysis" step of Figure 2.3.2. The technical steps are listed on the result screen. */
export default function Analyzing() {
  const draft = useScanDraft();
  const { setPlan } = usePlan();
  const [error, setError] = useState<ApiError | null>(null);
  const [slow, setSlow] = useState(false);
  const started = useRef(false);

  async function run() {
    setError(null);
    setSlow(false);
    const slowTimer = setTimeout(() => setSlow(true), 8000);
    try {
      const d = scanDraft.get();
      const scan = await api.createScan(d.image!.uri, {
        saveImage: d.saveImage,
        bodySite: d.bodySite,
        redFlags: d.redFlags,
        acceptWarnings: d.acceptWarnings,
      });
      if (scan.plan) setPlan(scan.plan);
      scanDraft.set({ result: scan });
      router.replace(`/result/${scan.id}`);
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError((e as Error).message, 0);
      if (err.code === 'scan_locked') {
        // nothing unlocked: watch the ads (or upgrade), then come straight back here
        router.replace('/unlock?next=analyzing');
        return;
      }
      if ((err.code === 'poor_quality' || err.code === 'not_skin') && err.data) {
        scanDraft.set({ quality: { ...(err.data as QualityReport), code: err.code } });
        router.replace('/scan/quality');
        return;
      }
      setError(err);
    } finally {
      clearTimeout(slowTimer);
    }
  }

  useEffect(() => {
    if (started.current || !draft.image) return;
    started.current = true;
    void run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!draft.image) return <Redirect href="/scan/instructions" />;

  if (error) {
    return (
      <Screen>
        <Banner tone="danger" title="Analysis failed">
          {error.message}
        </Banner>
        <Button title="Try again" icon="refresh" onPress={run} />
        <Button title="Back to photo" variant="ghost" onPress={() => router.back()} />
      </Screen>
    );
  }

  return (
    <Screen>
      <View style={styles.center}>
        <ActivityIndicator size="large" color={colors.primary} />
        <Text style={[font.h2, { marginTop: space.lg }]}>Analysing your photo</Text>
        <Text style={font.small}>This usually takes a few seconds.</Text>
      </View>
      <Card>
        <Text style={[font.h3, { marginBottom: space.xs }]}>What happens now</Text>
        {STAGES.map((s, i) => (
          <View key={s} style={styles.stage}>
            <View style={styles.num}>
              <Text style={[font.small, { color: colors.primaryDark, fontFamily: fonts.bodyBold }]}>{i + 1}</Text>
            </View>
            <Text style={[font.body, { flex: 1 }]}>{s}</Text>
          </View>
        ))}
      </Card>
      {slow ? (
        <Banner tone="info" title="This is taking longer than usual">
          The server is busy or your connection is slow. Please wait, this can take up to a minute.
        </Banner>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { alignItems: 'center', marginVertical: space.xxl },
  stage: { flexDirection: 'row', alignItems: 'center', gap: space.md, paddingVertical: space.xs },
  num: {
    width: 26,
    height: 26,
    borderRadius: 13,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
