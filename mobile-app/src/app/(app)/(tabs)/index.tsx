import { Ionicons } from '@expo/vector-icons';
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { AdBanner } from '../../../components/AdBanner';
import { ModelBanner } from '../../../components/ModelBanner';
import { ScanRow } from '../../../components/ScanRow';
import { Frame, Mark, P, Screen } from '../../../components/ui';
import { api } from '../../../lib/api';
import { useAppInfo } from '../../../lib/appInfo';
import { planSummary, usePlan } from '../../../lib/plan';
import { scanDraft } from '../../../lib/scanDraft';
import { useSession } from '../../../lib/session';
import type { ScanSummary } from '../../../lib/types';
import { colors, font, fonts, radius, space } from '../../../theme';

const STEPS = [
  'Take a clear, close photo in good light.',
  'The app checks that the photo is sharp and shows skin.',
  'The app analyses the photo and shows where it looked.',
  'You get simple advice on when to see a doctor.',
];

export default function Home() {
  const { user, consent } = useSession();
  const { refresh } = useAppInfo();
  const { plan, refresh: refreshPlan } = usePlan();
  const [recent, setRecent] = useState<ScanSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      let active = true;
      void refresh();
      void refreshPlan();
      api
        .listScans(3)
        .then((r) => active && (setRecent(r.items), setError(null)))
        .catch((e) => active && setError(e.message));
      return () => {
        active = false;
      };
    }, [refresh, refreshPlan]),
  );

  const startScan = () => {
    scanDraft.reset({ saveImage: !!consent?.allow_image_storage });
    // Free plan with nothing unlocked: watch the ads first (the server checks this again)
    router.push(plan && !plan.can_scan ? '/unlock' : '/scan/instructions');
  };

  const name = user?.email?.split('@')[0] ?? '';

  return (
    <Screen edges={['top']}>
      <View style={styles.top}>
        <Mark size={40} />
        <View style={{ flex: 1 }}>
          <Text style={font.small}>Signed in as</Text>
          <Text style={[font.body, { fontFamily: fonts.bodySemi }]} numberOfLines={1}>
            {name}
          </Text>
        </View>
      </View>

      <Text style={[font.h1, { marginTop: space.xl, marginBottom: space.lg }]}>How is your{'\n'}skin today?</Text>
      <ModelBanner />

      {plan ? (
        <Pressable
          testID="plan-chip"
          onPress={() => router.push('/plans')}
          accessibilityRole="button"
          style={styles.planChip}
        >
          <Ionicons name={plan.plan === 'pro' ? 'star' : 'pricetag-outline'} size={18} color={colors.primary} />
          <View style={{ flex: 1 }}>
            <Text style={[font.body, { fontFamily: fonts.bodySemi }]}>{plan.plan_name} plan</Text>
            <Text style={font.small}>{planSummary(plan)}</Text>
          </View>
          <Text style={styles.link}>{plan.plan === 'pro' ? 'Manage' : 'Upgrade'}</Text>
        </Pressable>
      ) : null}

      <Pressable
        testID="start-scan"
        onPress={startScan}
        accessibilityRole="button"
        accessibilityLabel="Start a new scan"
        style={({ pressed }) => [styles.hero, pressed && { transform: [{ scale: 0.99 }] }]}
      >
        <Frame size={34} thickness={4} color={colors.sandDeep} style={styles.frame}>
          <View style={styles.frameInner}>
            <View style={styles.cameraDot}>
              <Ionicons name="camera" size={30} color="#fff" />
            </View>
            <Text style={[font.h2, { textAlign: 'center', marginTop: space.md }]}>Start a scan</Text>
            <Text style={[font.body, { textAlign: 'center', color: '#6B5A4C', marginTop: 4 }]}>
              Take or choose a close photo of the affected skin
            </Text>
          </View>
        </Frame>
      </Pressable>

      <AdBanner />

      <Text style={[font.h3, styles.sectionTitle]}>How it works</Text>
      <View style={styles.steps}>
        {STEPS.map((text, i) => (
          <View key={text} style={styles.step}>
            <View style={styles.num}>
              <Text style={styles.numText}>{i + 1}</Text>
            </View>
            <Text style={[font.body, { flex: 1 }]}>{text}</Text>
          </View>
        ))}
      </View>

      <View style={styles.sectionHeader}>
        <Text style={font.h3}>Recent scans</Text>
        {recent?.length ? (
          <Text style={styles.link} onPress={() => router.push('/history')}>
            See all
          </Text>
        ) : null}
      </View>
      {error ? <P muted>{error}</P> : null}
      {recent && recent.length === 0 ? (
        <View style={styles.empty}>
          <Ionicons name="images-outline" size={22} color={colors.muted} />
          <Text style={[font.small, { flex: 1 }]}>No scans yet. Your results will appear here after your first scan.</Text>
        </View>
      ) : null}
      {recent?.map((s) => <ScanRow key={s.id} scan={s} />)}
      <AdBanner style={{ marginTop: space.lg }} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', alignItems: 'center', gap: space.md, marginTop: space.sm },
  hero: {
    backgroundColor: colors.sand,
    borderRadius: 28,
    padding: 18,
    marginBottom: space.xl,
  },
  frame: { borderRadius: 18 },
  frameInner: { alignItems: 'center', paddingVertical: 34, paddingHorizontal: space.lg },
  cameraDot: {
    width: 68,
    height: 68,
    borderRadius: 34,
    backgroundColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sectionTitle: { marginBottom: space.sm },
  steps: { marginBottom: space.xl },
  step: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 9 },
  num: {
    width: 28,
    height: 28,
    borderRadius: 14,
    borderWidth: 1.5,
    borderColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  numText: { fontFamily: fonts.bodyBold, color: colors.primary, fontSize: 13 },
  sectionHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: space.sm },
  link: { color: colors.primary, fontFamily: fonts.bodySemi, fontSize: 15 },
  planChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    padding: space.md,
    borderRadius: radius.md,
    backgroundColor: colors.card,
    borderWidth: 1,
    borderColor: colors.border,
    marginBottom: space.md,
  },
  empty: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    padding: space.lg,
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: colors.border,
  },
});
