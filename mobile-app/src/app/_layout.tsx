/**
 * Root navigator. It enforces the screen flow from Figure 2.3.2 of the report:
 *
 *   Start (splash) -> Welcome -> Consent -> Login / Sign up -> Home -> Scan ...
 *
 * Stack.Protected hides whole groups of screens until their condition is true,
 * so a user cannot reach scanning without consent and an account.
 */
import {
  BricolageGrotesque_600SemiBold,
  BricolageGrotesque_700Bold,
} from '@expo-google-fonts/bricolage-grotesque';
import {
  Figtree_400Regular,
  Figtree_500Medium,
  Figtree_600SemiBold,
  Figtree_700Bold,
} from '@expo-google-fonts/figtree';
import { useFonts } from 'expo-font';
import { SplashScreen, Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { AppInfoProvider } from '../lib/appInfo';
import { SessionProvider, useSession } from '../lib/session';
import { colors, fonts } from '../theme';

SplashScreen.preventAutoHideAsync();

function SplashController({ fontsReady }: { fontsReady: boolean }) {
  const { isLoading } = useSession();
  if (!isLoading && fontsReady) SplashScreen.hide();
  return null;
}

function RootNavigator({ fontsReady }: { fontsReady: boolean }) {
  const { isLoading, consent, user } = useSession();
  if (isLoading || !fontsReady) return null;
  const hasConsent = !!consent?.accepted;

  return (
    <Stack
      screenOptions={{
        headerTintColor: colors.primaryDark,
        headerStyle: { backgroundColor: colors.bg },
        headerShadowVisible: false,
        headerTitleStyle: { fontFamily: fonts.display, fontSize: 18, color: colors.text },
        contentStyle: { backgroundColor: colors.bg },
        headerBackButtonDisplayMode: 'minimal',
      }}
    >
      {/* Onboarding: until the user agrees to the consent terms */}
      <Stack.Protected guard={!hasConsent}>
        {/* The welcome screen. Named "begin" because SDK 58 opens the first allowed screen in
            alphabetical order, and it must come before "consent". */}
        <Stack.Screen name="begin" options={{ headerShown: false }} />
        <Stack.Screen name="consent" options={{ title: 'Consent' }} />
      </Stack.Protected>

      {/* Authentication */}
      <Stack.Protected guard={hasConsent && !user}>
        <Stack.Screen name="sign-in" options={{ headerShown: false }} />
        <Stack.Screen name="sign-up" options={{ title: 'Create account' }} />
        <Stack.Screen name="forgot-password" options={{ title: 'Reset password' }} />
      </Stack.Protected>

      {/* The app itself */}
      {/* Signed up, but the email link has not been opened yet */}
      <Stack.Protected guard={hasConsent && !!user && !user.emailVerified}>
        <Stack.Screen name="verify-email" options={{ headerShown: false }} />
      </Stack.Protected>

      {/* The app itself: consent + signed in + verified email */}
      <Stack.Protected guard={hasConsent && !!user && user.emailVerified}>
        <Stack.Screen name="(app)" options={{ headerShown: false }} />
      </Stack.Protected>
    </Stack>
  );
}

export default function RootLayout() {
  const [loaded, error] = useFonts({
    BricolageGrotesque_600SemiBold,
    BricolageGrotesque_700Bold,
    Figtree_400Regular,
    Figtree_500Medium,
    Figtree_600SemiBold,
    Figtree_700Bold,
  });
  const fontsReady = loaded || !!error; // if fonts fail, the app still opens with system fonts
  return (
    <SafeAreaProvider>
      <SessionProvider>
        <AppInfoProvider>
          <SplashController fontsReady={fontsReady} />
          <StatusBar style="dark" />
          <RootNavigator fontsReady={fontsReady} />
        </AppInfoProvider>
      </SessionProvider>
    </SafeAreaProvider>
  );
}
