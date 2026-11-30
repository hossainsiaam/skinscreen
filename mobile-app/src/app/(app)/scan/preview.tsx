import { Redirect, router } from 'expo-router';
import { useState } from 'react';
import { Image, StyleSheet, View } from 'react-native';

import { Banner, Button, Card, Checkbox, Chip, H3, P, Screen, ToggleRow } from '../../../components/ui';
import { api, ApiError } from '../../../lib/api';
import { useAppInfo } from '../../../lib/appInfo';
import { scanDraft, useScanDraft } from '../../../lib/scanDraft';
import { useSession } from '../../../lib/session';
import { colors, radius, space } from '../../../theme';

export default function Preview() {
  const draft = useScanDraft();
  const { info } = useAppInfo();
  const { consent } = useSession();
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!draft.image) return <Redirect href="/scan/instructions" />;
  const canSave = !!consent?.allow_image_storage;

  const toggleFlag = (id: string) =>
    scanDraft.set({
      redFlags: draft.redFlags.includes(id) ? draft.redFlags.filter((f) => f !== id) : [...draft.redFlags, id],
    });

  async function checkAndAnalyze() {
    setError(null);
    setChecking(true);
    try {
      const report = await api.qualityCheck(draft.image!.uri);
      scanDraft.set({ quality: report, acceptWarnings: false });
      router.push(report.ok ? '/scan/analyzing' : '/scan/quality');
    } catch (e) {
      setError(e instanceof ApiError ? e.message : (e as Error).message);
    } finally {
      setChecking(false);
    }
  }

  return (
    <Screen>
      <Image source={{ uri: draft.image.uri }} style={styles.photo} resizeMode="cover" accessibilityLabel="Your photo" />
      <Button
        title="Retake photo"
        variant="ghost"
        icon="refresh"
        onPress={() => (router.canGoBack() ? router.back() : router.replace('/scan/instructions'))}
      />

      <Card>
        <H3>Where on the body is it? (optional)</H3>
        <View style={styles.chips}>
          {info.body_sites.map((site) => (
            <Chip
              key={site}
              label={site}
              selected={draft.bodySite === site}
              onPress={() => scanDraft.set({ bodySite: draft.bodySite === site ? null : site })}
            />
          ))}
        </View>
      </Card>

      <Card>
        <H3>Do you have any of these?</H3>
        <P muted>Tick all that apply. These help us warn you when you should see a doctor soon.</P>
        {info.red_flags.map((f) => (
          <Checkbox key={f.id} checked={draft.redFlags.includes(f.id)} onChange={() => toggleFlag(f.id)} label={f.label} />
        ))}
      </Card>

      <Card>
        <ToggleRow
          label="Save this photo to my history"
          description={canSave ? undefined : 'Photo saving is off in your consent settings.'}
          value={canSave && draft.saveImage}
          disabled={!canSave}
          onChange={(v) => scanDraft.set({ saveImage: v })}
        />
      </Card>

      {error ? <Banner tone="danger">{error}</Banner> : null}
      <Button testID="analyze" title="Check photo and analyse" icon="sparkles" loading={checking} onPress={checkAndAnalyze} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  photo: {
    width: '100%',
    aspectRatio: 1,
    borderRadius: radius.lg,
    backgroundColor: colors.border,
  },
  chips: { flexDirection: 'row', flexWrap: 'wrap', marginTop: space.sm },
});
