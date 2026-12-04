/**
 * Plans page: Free and Pro with the Year 1 prices, and the (demo) checkout.
 * Prices come from the server (GET /v1/plans), so they can change without a new app.
 */
import { Ionicons } from '@expo/vector-icons';
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ConfirmButton } from '../../components/ConfirmButton';
import { Banner, Button, Card, ErrorView, Loading, P, Screen } from '../../components/ui';
import { api } from '../../lib/api';
import { planSummary, shortDate, usePlan } from '../../lib/plan';
import type { PlanCatalog, ProOption } from '../../lib/types';
import { colors, font, fonts, radius, space } from '../../theme';

const bdt = (n: number) => `${n.toLocaleString('en-US')} BDT`;

/**
 * Plans for doctors and hospitals (Table 5.4 of the report). Shown with their prices,
 * but not on sale yet: their features (patient case log, doctor accounts, dashboard)
 * are planned work.
 */
const UPCOMING = [
  {
    id: 'pro_plus',
    name: 'Pro Plus',
    who: 'For individual doctors',
    features: [
      'Unlimited screenings (fair use)',
      'Verified doctor account',
      'Case log for each patient, with earlier images for follow up',
      'Report with heat map and confidence for the prescription file',
      'Priority processing',
      'No ads',
    ],
    options: [
      { label: '1 month', price: 500, perMonth: 500 },
      { label: '3 months', price: 1400, perMonth: 467 },
      { label: '6 months', price: 2500, perMonth: 417 },
      { label: '12 months', price: 4500, perMonth: 375 },
    ],
  },
  {
    id: 'business_plus',
    name: 'Business Plus',
    who: 'For hospitals, clinics and diagnostic centres',
    features: [
      'Up to 5 doctor accounts under one institution',
      'Unlimited screenings',
      'Administrator dashboard and usage reports',
      'Shared case records for the department',
      'Billing by invoice',
      'Priority support',
      'No ads',
    ],
    options: [
      { label: '6 months', price: 5600, perMonth: 933 },
      { label: '12 months', price: 10600, perMonth: 883 },
    ],
  },
];

function Feature({ children, off }: { children: string; off?: boolean }) {
  return (
    <View style={styles.feature}>
      <Ionicons
        name={off ? 'remove-circle-outline' : 'checkmark-circle'}
        size={18}
        color={off ? colors.muted : colors.primary}
        style={{ marginTop: 2 }}
      />
      <Text style={[font.body, { flex: 1 }]}>{children}</Text>
    </View>
  );
}

export default function Plans() {
  const { plan, setPlan, refresh } = usePlan();
  const [catalog, setCatalog] = useState<PlanCatalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [choice, setChoice] = useState<string>('pro_3m');
  const [step, setStep] = useState<'choose' | 'checkout' | 'done'>('choose');
  const [busy, setBusy] = useState(false);
  const [payError, setPayError] = useState<string | null>(null);

  const load = () =>
    api
      .plans()
      .then((c) => (setCatalog(c), setError(null)))
      .catch((e: Error) => setError(e.message));

  useEffect(() => {
    void load();
  }, []);

  useFocusEffect(
    useCallback(() => {
      void refresh();
    }, [refresh]),
  );

  if (error && !catalog) return <ErrorView message={error} onRetry={load} />;
  if (!catalog) return <Loading />;

  const options = catalog.pro.options;
  const monthly = options.find((o) => o.months === 1)?.price_bdt ?? 0;
  const selected = options.find((o) => o.id === choice) ?? options[0];
  const isPro = plan?.plan === 'pro';
  const demo = catalog.payments_mode === 'demo';

  async function pay(opt: ProOption) {
    setBusy(true);
    setPayError(null);
    try {
      setPlan(await api.purchase(opt.id));
      setStep('done');
    } catch (e) {
      setPayError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  // ---------------- checkout ----------------
  if (step === 'checkout') {
    return (
      <Screen>
        <Text style={[font.h2, { marginBottom: space.md }]}>Confirm your plan</Text>
        <Card>
          <Row k="Plan" v="Pro" />
          <Row k="Length" v={selected.label} />
          <Row k="Screenings" v="30 every month" />
          {isPro && plan?.expires_at ? <Row k="Added to" v={`your current plan (ends ${shortDate(plan.expires_at)})`} /> : null}
          <View style={styles.totalRow}>
            <Text style={[font.h3, { flex: 1 }]}>Total</Text>
            <Text style={font.h3}>{bdt(selected.price_bdt)}</Text>
          </View>
        </Card>
        {demo ? (
          <Banner tone="info" title="Demo payment">
            No money is taken in this prototype. In the released app, this step opens bKash, a card payment or Google
            Play.
          </Banner>
        ) : null}
        {payError ? <Banner tone="danger">{payError}</Banner> : null}
        <Button testID="pay" title={`Pay ${bdt(selected.price_bdt)}`} icon="lock-closed" loading={busy} onPress={() => pay(selected)} />
        <Button title="Back" variant="ghost" onPress={() => setStep('choose')} />
      </Screen>
    );
  }

  // ---------------- done ----------------
  if (step === 'done') {
    return (
      <Screen>
        <View style={{ alignItems: 'center', marginVertical: space.xxl }}>
          <Ionicons name="checkmark-circle" size={64} color={colors.primary} />
          <Text style={[font.h2, { marginTop: space.md, textAlign: 'center' }]}>You are on Pro</Text>
          <P style={{ textAlign: 'center', marginTop: space.sm }}>
            {plan?.expires_at ? `Your plan runs until ${shortDate(plan.expires_at)}. ` : ''}
            {planSummary(plan)}.
          </P>
        </View>
        <Button title="Done" onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} />
      </Screen>
    );
  }

  // ---------------- choose ----------------
  return (
    <Screen>
      {plan ? (
        <View style={styles.current}>
          <Text style={font.small}>Your plan</Text>
          <Text style={font.h3}>
            {plan.plan_name}
            {isPro && plan.expires_at ? ` until ${shortDate(plan.expires_at)}` : ''}
          </Text>
          <Text style={font.small}>{planSummary(plan)}</Text>
        </View>
      ) : null}

      {/* Free */}
      <Card>
        <View style={styles.head}>
          <Text style={[font.h2, { flex: 1 }]}>{catalog.free.name}</Text>
          {!isPro ? <Text style={styles.pill}>Current plan</Text> : null}
        </View>
        <Text style={styles.price}>0 BDT</Text>
        {catalog.free.features.map((f) => (
          <Feature key={f}>{f}</Feature>
        ))}
        {(catalog.free.limits ?? []).map((f) => (
          <Feature key={f} off>
            {f}
          </Feature>
        ))}
      </Card>

      {/* Pro */}
      <Card style={styles.proCard}>
        <View style={styles.head}>
          <Text style={[font.h2, { flex: 1 }]}>{catalog.pro.name}</Text>
          {isPro ? <Text style={styles.pill}>Current plan</Text> : null}
        </View>
        <Text style={styles.price}>
          from {bdt(Math.min(...options.map((o) => o.per_month_bdt)))}
          <Text style={font.small}> per month</Text>
        </Text>
        {catalog.pro.features.map((f) => (
          <Feature key={f}>{f}</Feature>
        ))}
        {(catalog.pro.limits ?? []).map((f) => (
          <Feature key={f} off>
            {f}
          </Feature>
        ))}

        <Text style={[font.h3, { marginTop: space.md, marginBottom: space.sm }]}>Choose a length</Text>
        {options.map((o) => {
          const on = o.id === choice;
          const save = monthly ? Math.round((1 - o.price_bdt / (monthly * o.months)) * 100) : 0;
          return (
            <Pressable
              key={o.id}
              testID={`option-${o.id}`}
              onPress={() => setChoice(o.id)}
              accessibilityRole="radio"
              accessibilityState={{ checked: on }}
              style={[styles.option, on && styles.optionOn]}
            >
              <View style={[styles.radio, on && styles.radioOn]}>{on ? <View style={styles.radioDot} /> : null}</View>
              <View style={{ flex: 1 }}>
                <Text style={[font.body, { fontFamily: fonts.bodySemi }]}>{o.label}</Text>
                <Text style={font.small}>
                  {bdt(o.per_month_bdt)} per month{save > 0 ? `, save ${save}%` : ''}
                </Text>
              </View>
              <Text style={[font.body, { fontFamily: fonts.bodyBold }]}>{bdt(o.price_bdt)}</Text>
            </Pressable>
          );
        })}
        <Button
          testID="buy-pro"
          title={isPro ? `Add ${selected.label} for ${bdt(selected.price_bdt)}` : `Get Pro for ${bdt(selected.price_bdt)}`}
          style={{ marginTop: space.md }}
          onPress={() => setStep('checkout')}
        />
      </Card>

      {UPCOMING.map((u) => (
        <Card key={u.id}>
          <View style={styles.head}>
            <Text style={[font.h2, { flex: 1 }]}>{u.name}</Text>
            <Text style={styles.soon}>Coming soon</Text>
          </View>
          <Text style={[font.small, { marginBottom: 2 }]}>{u.who}</Text>
          <Text style={styles.price}>
            from {bdt(Math.min(...u.options.map((o) => o.perMonth)))}
            <Text style={font.small}> per month</Text>
          </Text>
          {u.features.map((f) => (
            <Feature key={f}>{f}</Feature>
          ))}
          <View style={{ marginTop: space.sm }}>
            {u.options.map((o) => (
              <View key={o.label} style={styles.priceRow}>
                <Text style={[font.body, { flex: 1 }]}>{o.label}</Text>
                <Text style={[font.small, { marginRight: space.md }]}>{bdt(o.perMonth)} per month</Text>
                <Text style={[font.body, { fontFamily: fonts.bodySemi }]}>{bdt(o.price)}</Text>
              </View>
            ))}
          </View>
          <Button title="Coming soon" variant="secondary" disabled style={{ marginTop: space.md }} />
        </Card>
      ))}

      {isPro && demo ? (
        <ConfirmButton
          title="Switch back to Free (demo)"
          icon="arrow-undo-outline"
          confirmText="Your Pro plan ends now. Use this only to test the Free plan."
          onConfirm={async () => setPlan(await api.cancelPlan())}
        />
      ) : null}
    </Screen>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <View style={styles.row}>
      <Text style={[font.small, { width: 96 }]}>{k}</Text>
      <Text style={[font.body, { flex: 1 }]}>{v}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  current: {
    backgroundColor: colors.sand,
    borderRadius: radius.lg,
    padding: space.lg,
    marginBottom: space.md,
  },
  head: { flexDirection: 'row', alignItems: 'center' },
  pill: {
    fontFamily: fonts.bodySemi,
    fontSize: 12,
    color: colors.primaryDark,
    backgroundColor: colors.primarySoft,
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 4,
    overflow: 'hidden',
  },
  price: { fontFamily: fonts.display, fontSize: 22, color: colors.primary, marginTop: 2, marginBottom: space.md },
  proCard: { borderWidth: 2, borderColor: colors.primary },
  soon: {
    fontFamily: fonts.bodySemi,
    fontSize: 12,
    color: colors.warning,
    backgroundColor: colors.warningSoft,
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 4,
    overflow: 'hidden',
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 8,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  feature: { flexDirection: 'row', alignItems: 'flex-start', gap: space.sm, marginBottom: space.sm },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    padding: space.md,
    borderRadius: radius.md,
    borderWidth: 1.5,
    borderColor: colors.border,
    marginBottom: space.sm,
  },
  optionOn: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  radio: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 2,
    borderColor: colors.muted,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioOn: { borderColor: colors.primary },
  radioDot: { width: 10, height: 10, borderRadius: 5, backgroundColor: colors.primary },
  row: { flexDirection: 'row', alignItems: 'flex-start', paddingVertical: 6 },
  totalRow: {
    flexDirection: 'row',
    alignItems: 'center',
    borderTopWidth: 1,
    borderTopColor: colors.border,
    marginTop: space.sm,
    paddingTop: space.md,
  },
});
