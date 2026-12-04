import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import type { ComponentProps } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Button, Frame, Mark, Screen } from '../components/ui';
import { useAppInfo } from '../lib/appInfo';
import { config } from '../lib/config';
import { colors, font, fonts, radius, space } from '../theme';

function listClasses(classes: string[]) {
  const names = classes.map((c) => c.toLowerCase());
  if (names.length <= 1) return names.join('');
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

type IconName = ComponentProps<typeof Ionicons>['name'];

export default function Welcome() {
  const { info } = useAppInfo();
  const points: [IconName, string][] = [
    ['camera-outline', 'Take one clear photo of the affected skin.'],
    ['sparkles-outline', `The app looks for signs of ${listClasses(info.classes)}.`],
    ['medkit-outline', 'You get simple advice on when to see a doctor.'],
    ['lock-closed-outline', 'Your photos are only saved if you allow it.'],
  ];
  return (
    <Screen edges={['top', 'bottom']}>
      <View style={styles.hero}>
        <Frame size={40} thickness={4} style={styles.frame}>
          <View style={styles.frameInner}>
            <Mark size={64} />
          </View>
        </Frame>
      </View>

      <Text style={styles.wordmark}>{config.appName}</Text>
      <Text style={[font.body, { color: colors.muted, fontSize: 17, lineHeight: 24, marginBottom: space.xl }]}>
        A first check of your skin from one photo.
      </Text>

      <View style={{ marginBottom: space.lg }}>
        {points.map(([icon, text]) => (
          <View key={text} style={styles.point}>
            <View style={styles.pointIcon}>
              <Ionicons name={icon} size={18} color={colors.primary} />
            </View>
            <Text style={[font.body, { flex: 1 }]}>{text}</Text>
          </View>
        ))}
      </View>

      <View style={styles.note}>
        <Ionicons name="information-circle" size={20} color={colors.warning} />
        <Text style={[font.small, { flex: 1, color: colors.text }]}>
          <Text style={{ fontFamily: fonts.bodyBold }}>Not a doctor. </Text>
          This app gives a screening result. It does not replace a medical diagnosis.
        </Text>
      </View>

      <Button testID="get-started" title="Get started" onPress={() => router.push('/consent')} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  hero: {
    backgroundColor: colors.sand,
    borderRadius: 28,
    padding: 18,
    marginTop: space.md,
    marginBottom: space.xl,
  },
  frame: { borderRadius: 18 },
  frameInner: { alignItems: 'center', justifyContent: 'center', paddingVertical: 44 },
  wordmark: { fontFamily: fonts.display, fontSize: 40, lineHeight: 44, letterSpacing: -1.2, color: colors.ink, marginBottom: 6 },
  point: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingVertical: 7 },
  pointIcon: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  note: {
    flexDirection: 'row',
    gap: space.sm,
    alignItems: 'flex-start',
    backgroundColor: colors.warningSoft,
    borderRadius: radius.md,
    padding: 14,
    marginBottom: space.lg,
  },
});
