/**
 * Forgot password in two steps: email -> 6 digit code, then code + new password.
 * After a successful reset the user is signed in straight away.
 */
import { router } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform } from 'react-native';

import { PasswordHint } from '../components/PasswordHint';
import { Banner, Button, Field, P, Screen, Spacer } from '../components/ui';
import { passwordProblem } from '../lib/password';
import { retryIn, useCountdown } from '../lib/useCountdown';
import { useSession } from '../lib/session';

export default function ForgotPassword() {
  const { sendCode, resetPassword } = useSession();
  const [step, setStep] = useState<'email' | 'code'>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useCountdown();

  async function requestCode() {
    setError(null);
    setBusy(true);
    try {
      const r = await sendCode(email, 'reset');
      timer.start(r.resendIn);
      setStep('code');
    } catch (e) {
      const wait = retryIn(e);
      if (wait) {
        timer.start(wait);
        setStep('code');
      }
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setError(null);
    if (password !== confirm) {
      setError('The two passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      await resetPassword(email, code, password); // signs in on success
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Screen>
        {step === 'email' ? (
          <>
            <P muted>Enter your email and we will send you a 6 digit code to set a new password.</P>
            <Spacer h={16} />
            {error ? <Banner tone="danger">{error}</Banner> : null}
            <Field
              label="Email"
              value={email}
              onChangeText={setEmail}
              autoCapitalize="none"
              keyboardType="email-address"
              placeholder="you@example.com"
            />
            <Button title="Send code" icon="mail-outline" loading={busy} disabled={!email} onPress={requestCode} />
            <Button title="Back to sign in" variant="ghost" onPress={() => router.back()} />
          </>
        ) : (
          <>
            <Banner tone="info">
              If an account exists for {email.trim().toLowerCase()}, a code is on its way. Check your inbox and spam
              folder.
            </Banner>
            {error ? <Banner tone="danger">{error}</Banner> : null}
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
            <Field
              label="New password"
              value={password}
              onChangeText={setPassword}
              secureTextEntry
              autoComplete="new-password"
            />
            <PasswordHint password={password} email={email} />
            <Field label="Confirm new password" value={confirm} onChangeText={setConfirm} secureTextEntry />
            <Button
              title="Save new password"
              onPress={save}
              loading={busy}
              disabled={code.length !== 6 || !!passwordProblem(password, email)}
            />
            <Spacer h={10} />
            <Button
              title={timer.left > 0 ? `Send the code again (${timer.left}s)` : 'Send the code again'}
              variant="secondary"
              onPress={requestCode}
              disabled={timer.left > 0 || busy}
            />
            <Button title="Back to sign in" variant="ghost" onPress={() => router.back()} />
          </>
        )}
      </Screen>
    </KeyboardAvoidingView>
  );
}
