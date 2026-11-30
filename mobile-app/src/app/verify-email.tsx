/**
 * Only for accounts made before email codes existed (they were never verified).
 * New accounts are verified during sign up and never see this screen.
 */
import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Banner, Button, Field, P, Screen, Spacer } from '../components/ui';
import { retryIn, useCountdown } from '../lib/useCountdown';
import { useSession } from '../lib/session';
import { colors, font, fonts, space } from '../theme';

export default function VerifyEmail() {
  const { user, sendCode, verifyWithCode, signOut } = useSession();
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timer = useCountdown();

  async function send() {
    if (!user?.email) return;
    setError(null);
    setBusy(true);
    try {
      const r = await sendCode(user.email, 'verify');
      timer.start(r.resendIn);
      setSent(true);
    } catch (e) {
      const wait = retryIn(e);
      if (wait) {
        timer.start(wait);
        setSent(true);
      }
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function verify() {
    setError(null);
    setBusy(true);
    try {
      await verifyWithCode(code); // the app moves on by itself when it works
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <Screen edges={['top', 'bottom']}>
      <View style={styles.header}>
        <View style={styles.icon}>
          <Ionicons name="mail-unread-outline" size={30} color={colors.sand} />
        </View>
        <Text style={font.h1}>Verify your email</Text>
      </View>
      <P>
        Before you can scan, we need to check that <Text style={{ fontFamily: fonts.bodyBold }}>{user?.email}</Text> is your
        email. We will send a 6 digit code to it.
      </P>
      <Spacer h={8} />
      {sent ? <Banner tone="info">Code sent. Check your inbox and spam folder.</Banner> : null}
      {error ? <Banner tone="danger">{error}</Banner> : null}
      {sent ? (
        <>
          <Field
            label="6 digit code"
            value={code}
            onChangeText={(t) => setCode(t.replace(/\D/g, '').slice(0, 6))}
            keyboardType="number-pad"
            autoComplete="one-time-code"
            textContentType="oneTimeCode"
            maxLength={6}
            placeholder="123456"
          />
          <Button title="Verify" icon="checkmark-circle-outline" onPress={verify} loading={busy} disabled={code.length !== 6} />
          <Spacer h={10} />
          <Button
            title={timer.left > 0 ? `Send the code again (${timer.left}s)` : 'Send the code again'}
            variant="secondary"
            onPress={send}
            disabled={timer.left > 0 || busy}
          />
        </>
      ) : (
        <Button title="Send code" icon="mail-outline" onPress={send} loading={busy} />
      )}
      <Spacer h={10} />
      <Button title="Use a different account" variant="ghost" onPress={() => signOut()} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { marginTop: space.xxl, marginBottom: space.lg, gap: space.md },
  icon: {
    width: 64,
    height: 64,
    borderRadius: 20,
    backgroundColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: space.sm,
  },
});
