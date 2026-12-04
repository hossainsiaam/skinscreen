import { Stack } from 'expo-router';

import { PlanProvider } from '../../lib/plan';
import { colors, fonts } from '../../theme';

export default function AppLayout() {
  return (
    <PlanProvider>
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
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="scan/instructions" options={{ title: 'How to take the photo' }} />
        <Stack.Screen name="scan/preview" options={{ title: 'Check your photo' }} />
        <Stack.Screen name="scan/quality" options={{ title: 'Photo quality', presentation: 'modal' }} />
        <Stack.Screen name="scan/analyzing" options={{ title: 'Analysing', headerBackVisible: false, gestureEnabled: false }} />
        <Stack.Screen name="result/[id]" options={{ title: 'Result' }} />
        <Stack.Screen name="about" options={{ title: 'How the app works' }} />
        <Stack.Screen name="terms" options={{ title: 'Consent terms' }} />
        <Stack.Screen name="plans" options={{ title: 'Plans' }} />
        <Stack.Screen name="unlock" options={{ title: 'Unlock a screening' }} />
      </Stack>
    </PlanProvider>
  );
}
