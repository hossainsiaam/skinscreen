import { Link } from 'expo-router';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, StyleSheet, Text, View } from 'react-native';

import { Banner, Button, Field, Mark, Screen } from '../components/ui';
import { config } from '../lib/config';
import { useSession } from '../lib/session';
import { colors, font, fonts, space } from '../theme';

export default function SignIn() {
  const { signIn } = useSession();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError(null);
    setBusy(true);
    try {
      await signIn(email, password);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Screen edges={['top', 'bottom']}>
        <View style={styles.header}>
          <Mark size={56} />
          <Text style={[font.h1, { marginTop: space.lg }]}>Welcome back</Text>
          <Text style={[font.body, { color: colors.muted }]}>Sign in to see your scans and start a new one.</Text>
        </View>

        {config.authMode === 'dev' ? (
          <Banner tone="warning" title="Developer mode">
            Any email works and the password is not checked. Set EXPO_PUBLIC_AUTH_MODE=firebase for real accounts.
          </Banner>
        ) : null}
        {error ? <Banner tone="danger">{error}</Banner> : null}

        <Field
          testID="email"
          label="Email"
          value={email}
          onChangeText={setEmail}
          autoCapitalize="none"
          autoComplete="email"
          keyboardType="email-address"
          placeholder="you@example.com"
        />
        <Field
          testID="password"
          label="Password"
          value={password}
          onChangeText={setPassword}
          secureTextEntry
          autoComplete="password"
          placeholder="Your password"
          onSubmitEditing={submit}
        />
        <Button testID="sign-in" title="Sign in" onPress={submit} loading={busy} disabled={!email} />

        <View style={styles.links}>
          <Link href="/forgot-password" style={styles.link}>
            Forgot password?
          </Link>
          <Link href="/sign-up" style={styles.link}>
            Create an account
          </Link>
        </View>
      </Screen>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  header: { marginTop: space.xxl, marginBottom: space.xl, gap: space.xs },
  links: { flexDirection: 'row', justifyContent: 'space-between', marginTop: space.lg },
  link: { color: colors.primary, fontFamily: fonts.bodySemi, fontSize: 15, padding: space.xs },
});
