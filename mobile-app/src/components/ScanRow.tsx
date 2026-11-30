import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { formatDate, jpegUri, pct } from '../lib/format';
import type { ScanSummary } from '../lib/types';
import { colors, font, fonts, radius, space } from '../theme';

export function RiskBadge({ level, status }: { level: ScanSummary['risk_level']; status: ScanSummary['status'] }) {
  if (level === 'high') return <Badge text="See a doctor" bg={colors.dangerSoft} fg={colors.danger} />;
  if (status === 'inconclusive') return <Badge text="Not clear" bg={colors.warningSoft} fg={colors.warning} />;
  return null;
}

function Badge({ text, bg, fg }: { text: string; bg: string; fg: string }) {
  return (
    <View style={[styles.badge, { backgroundColor: bg }]}>
      <Text style={[font.small, { color: fg, fontFamily: fonts.bodySemi }]}>{text}</Text>
    </View>
  );
}

export function ScanRow({ scan }: { scan: ScanSummary }) {
  const thumb = jpegUri(scan.thumbnail_base64);
  return (
    <Pressable
      onPress={() => router.push(`/result/${scan.id}`)}
      style={({ pressed }) => [styles.row, pressed && { opacity: 0.8 }]}
      accessibilityRole="button"
      accessibilityLabel={`${scan.predicted_class}, ${pct(scan.confidence)}, ${formatDate(scan.created_at)}`}
    >
      {thumb ? (
        <Image source={{ uri: thumb }} style={styles.thumb} />
      ) : (
        <View style={[styles.thumb, styles.noThumb]}>
          <Ionicons name="image-outline" size={22} color={colors.sandDeep} />
        </View>
      )}
      <View style={{ flex: 1 }}>
        <Text style={font.h3}>
          {scan.status === 'inconclusive' ? 'Result not clear' : scan.predicted_class}
        </Text>
        <Text style={font.small}>
          {pct(scan.confidence)} confidence{scan.body_site ? `, ${scan.body_site}` : ''}
        </Text>
        <Text style={font.small}>{formatDate(scan.created_at)}</Text>
        <View style={{ flexDirection: 'row', marginTop: 4 }}>
          <RiskBadge level={scan.risk_level} status={scan.status} />
        </View>
      </View>
      <Ionicons name="chevron-forward" size={18} color={colors.muted} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    backgroundColor: colors.card,
    borderRadius: radius.md,
    padding: 12,
    marginBottom: space.sm,
  },
  thumb: { width: 60, height: 60, borderRadius: 12 },
  noThumb: { backgroundColor: colors.sand, alignItems: 'center', justifyContent: 'center' },
  badge: { paddingHorizontal: space.sm, paddingVertical: 2, borderRadius: radius.pill },
});
