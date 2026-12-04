/**
 * Banner ad space for the Free plan. Hidden on Pro.
 *
 * Real ads need a native build with Google AdMob (react-native-google-mobile-ads),
 * which does not run in Expo Go. Until then this placeholder marks where the
 * banner goes. Health apps should block ads for medicines and "cures" in the
 * AdMob settings, so nobody is pushed to a product after a result.
 */
import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { usePlan } from '../lib/plan';
import { colors, fonts, radius, space } from '../theme';

export function AdBanner({ style }: { style?: object }) {
  const { plan } = usePlan();
  if (!plan?.features.banner_ads) return null;
  return (
    <View style={[styles.box, style]} accessibilityLabel="Advertisement">
      <Text style={styles.tag}>Ad</Text>
      <View style={{ flex: 1 }}>
        <Text style={styles.title}>Advertisement space</Text>
        <Text style={styles.sub}>Ads keep SkinScreen free.</Text>
      </View>
      <Pressable onPress={() => router.push('/plans')} hitSlop={8} accessibilityRole="button">
        <Text style={styles.link}>Remove ads</Text>
      </Pressable>
      <Ionicons name="chevron-forward" size={14} color={colors.primary} />
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    minHeight: 60,
    paddingHorizontal: space.md,
    paddingVertical: space.sm,
    borderRadius: radius.md,
    backgroundColor: '#ECEFEE',
    borderWidth: 1,
    borderColor: colors.border,
    marginBottom: space.lg,
  },
  tag: {
    fontFamily: fonts.bodyBold,
    fontSize: 11,
    color: colors.muted,
    borderWidth: 1,
    borderColor: colors.muted,
    borderRadius: 4,
    paddingHorizontal: 5,
    paddingVertical: 1,
  },
  title: { fontFamily: fonts.bodySemi, fontSize: 14, color: colors.text },
  sub: { fontFamily: fonts.body, fontSize: 12, color: colors.muted },
  link: { fontFamily: fonts.bodySemi, fontSize: 13, color: colors.primary },
});
