/**
 * Free plan: watch 2 short rewarded ads to unlock one screening.
 *
 * The server starts each ad, checks that it ran for its full length and only
 * then counts it (backend plans.py). The ad itself is a placeholder: real
 * rewarded video ads need Google AdMob in a native build, which Expo Go cannot run.
 *
 * ?next=analyzing  go straight back to the analysis that was waiting for the unlock
 */
import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Banner, Button, P, ProgressBar, Screen } from '../../components/ui';
import { api, ApiError } from '../../lib/api';
import { usePlan } from '../../lib/plan';
import { colors, font, fonts, radius, space } from '../../theme';

export default function Unlock() {
  const { next } = useLocalSearchParams<{ next?: string }>();
  const { plan, setPlan, refresh } = usePlan();
  const [ad, setAd] = useState<{ id: string; seconds: number; left: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => () => {
    if (timer.current) clearInterval(timer.current);
  }, []);

  async function finish(id: string) {
    try {
      setPlan(await api.adReward(id));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAd(null);
    }
  }

  // when the countdown reaches 0, ask the server to count the ad (once)
  const claimed = useRef<string | null>(null);
  useEffect(() => {
    if (!ad || ad.left > 0 || claimed.current === ad.id) return;
    claimed.current = ad.id;
    if (timer.current) clearInterval(timer.current);
    void finish(ad.id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ad]);

  const perScan = plan?.ads.per_scan ?? 2;
  const watched = plan?.ads.watched ?? 0;
  const unlocked = !!plan && plan.can_scan;

  function goOn() {
    if (next === 'analyzing') router.replace('/scan/analyzing');
    else router.replace('/scan/instructions');
  }

  async function watch() {
    setError(null);
    setBusy(true);
    try {
      const r = await api.adStart();
      setAd({ id: r.ad_id, seconds: r.seconds, left: r.seconds });
      timer.current = setInterval(() => setAd((a) => (a && a.left > 0 ? { ...a, left: a.left - 1 } : a)), 1000);
    } catch (e) {
      if (e instanceof ApiError && e.code === 'credits_full') await refresh();
      else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  // ---------------- an ad is playing ----------------
  if (ad) {
    return (
      <Screen>
        <View style={styles.ad} accessibilityLabel="Advertisement playing">
          <Text style={styles.adTag}>Ad</Text>
          <Ionicons name="play-circle-outline" size={56} color="#fff" />
          <Text style={styles.adTitle}>Advertisement</Text>
          <Text style={styles.adText}>A short video ad plays here in the released app.</Text>
        </View>
        <ProgressBar value={(ad.seconds - ad.left) / ad.seconds} />
        <P muted style={{ textAlign: 'center', marginTop: space.sm }}>
          {ad.left > 0 ? `Your reward in ${ad.left} seconds` : 'Checking...'}
        </P>
      </Screen>
    );
  }

  // ---------------- unlocked ----------------
  if (unlocked) {
    return (
      <Screen>
        <View style={styles.center}>
          <Ionicons name="lock-open" size={56} color={colors.primary} />
          <Text style={[font.h2, { marginTop: space.md }]}>Screening unlocked</Text>
          <P style={{ textAlign: 'center', marginTop: space.sm }}>Thank you for watching. You can do one screening now.</P>
        </View>
        <Button testID="continue-scan" title={next === 'analyzing' ? 'Continue the analysis' : 'Start the scan'} icon="camera" onPress={goOn} />
      </Screen>
    );
  }

  // ---------------- intro ----------------
  return (
    <Screen>
      <View style={styles.center}>
        <Ionicons name="lock-closed" size={48} color={colors.sandDeep} />
        <Text style={[font.h2, { marginTop: space.md, textAlign: 'center' }]}>Unlock a screening</Text>
        <P style={{ textAlign: 'center', marginTop: space.sm }}>
          {plan?.plan === 'pro'
            ? "You have used this month's Pro screenings. "
            : ''}
          Watch {perScan} short ads ({plan?.ads.seconds ?? 15} seconds each) to unlock one screening for free.
        </P>
      </View>

      <View style={styles.dots}>
        {Array.from({ length: perScan }, (_, i) => (
          <View key={i} style={[styles.dot, i < watched && styles.dotOn]}>
            {i < watched ? <Ionicons name="checkmark" size={16} color="#fff" /> : <Text style={styles.dotNum}>{i + 1}</Text>}
          </View>
        ))}
      </View>

      {error ? <Banner tone="danger">{error}</Banner> : null}
      <Button testID="watch-ad" title={`Watch ad ${watched + 1} of ${perScan}`} icon="play" loading={busy} onPress={watch} />
      <Button title="Get Pro: 30 screenings a month, no ads" variant="secondary" onPress={() => router.push('/plans')} />
      <Button title="Not now" variant="ghost" onPress={() => router.back()} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: { alignItems: 'center', marginTop: space.xl, marginBottom: space.xl },
  dots: { flexDirection: 'row', justifyContent: 'center', gap: space.lg, marginBottom: space.xl },
  dot: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: 2,
    borderColor: colors.sandDeep,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dotOn: { backgroundColor: colors.primary, borderColor: colors.primary },
  dotNum: { fontFamily: fonts.bodyBold, color: colors.sandDeep },
  ad: {
    backgroundColor: colors.ink,
    borderRadius: radius.lg,
    aspectRatio: 9 / 12,
    alignItems: 'center',
    justifyContent: 'center',
    padding: space.xl,
    marginBottom: space.lg,
  },
  adTag: {
    position: 'absolute',
    top: space.md,
    left: space.md,
    fontFamily: fonts.bodyBold,
    fontSize: 11,
    color: '#fff',
    borderWidth: 1,
    borderColor: '#fff',
    borderRadius: 4,
    paddingHorizontal: 5,
  },
  adTitle: { fontFamily: fonts.display, fontSize: 22, color: '#fff', marginTop: space.md },
  adText: { fontFamily: fonts.body, fontSize: 14, color: '#C9D3D5', textAlign: 'center', marginTop: space.sm },
});
