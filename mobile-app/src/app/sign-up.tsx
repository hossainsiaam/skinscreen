/**
 * Sign up in two steps:
 *   1. email -> the backend emails a 6 digit code
 *   2. code + password -> the backend checks the code and only then creates the account
 * So an account can never be made for an email address the user cannot open.
 */
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Text } from 'react-native';

import { PasswordHint } from '../components/PasswordHint';
import { Banner, Button, Field, P, Screen, Spacer } from '../components/ui';
import { passwordProblem } from '../lib/password';
import { retryIn, useCountdown } from '../lib/useCountdown';
import { useSession } from '../lib/session';
import { fonts } from '../theme';

export default function SignUp() {
  const { sendCode, signUp } = useSession();
  const [step, setStep] = useState<'email' | 'code'>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useCountdown();

  async function requestCode() {
    setError(null);
    setInfo(null);
    setBusy(true);
    try {
      const r = await sendCode(email, 'signup');
      timer.start(r.resendIn);
      setStep('code');
      setInfo('We emailed you a 6 digit code. Check your inbox and spam folder.');
    } catch (e) {
      const wait = retryIn(e);
      if (wait) timer.start(wait);
      if (wait && step === 'email') setStep('code');
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function create() {
    setError(null);
    setInfo(null);
    if (password !== confirm) {
      setError('The two passwords do not match.');
      return;
    }
    setBusy(true);
    try {
      await signUp(email, code, password); // on success the app moves on by itself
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
            <P muted>Create an account to keep your scan history private to you. We will email you a code to check
              that the address is yours.</P>
            <Spacer h={16} />
            {error ? <Banner tone="danger">{error}</Banner> : null}
            <Field
              testID="signup-email"
              label="Email"
              value={email}
              onChangeText={setEmail}
              autoCapitalize="none"
              autoComplete="email"
              keyboardType="email-address"
              placeholder="you@example.com"
            />
            <Button testID="send-code" title="Send code" icon="mail-outline" onPress={requestCode} loading={busy} disabled={!email} />
          </>
        ) : (
          <>
            <P>
              Code sent to <Text style={{ fontFamily: fonts.bodyBold }}>{email.trim().toLowerCase()}</Text>
            </P>
            <Spacer h={8} />
            {info ? <Banner tone="info">{info}</Banner> : null}
            {error ? <Banner tone="danger">{error}</Banner> : null}
            <Field
              testID="code"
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
              testID="new-password"
              label="Password"
              value={password}
              onChangeText={setPassword}
              secureTextEntry
              autoComplete="new-password"
            />
            <PasswordHint password={password} email={email} />
            <Field testID="confirm-password" label="Confirm password" value={confirm} onChangeText={setConfirm} secureTextEntry />
            <Button
              testID="create-account"
              title="Create account"
              onPress={create}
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
            <Button
              title="Use a different email"
              variant="ghost"
              onPress={() => {
                setStep('email');
                setCode('');
                setError(null);
                setInfo(null);
              }}
            />
          </>
        )}
      </Screen>
    </KeyboardAvoidingView>
  );
}
