import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';

import { ModelBanner } from '../../../components/ModelBanner';
import { Banner, Button, Card, Screen } from '../../../components/ui';
import { useImagePicking } from '../../../lib/useImagePicking';
import { colors, font, space } from '../../../theme';

const TIPS: [string, string, string][] = [
  ['sunny-outline', 'Good light', 'Use daylight or a bright room. Turn the flash off to avoid glare.'],
  ['resize-outline', 'Close, but in focus', 'Hold the phone about 10 to 15 cm from the skin. Tap the screen to focus.'],
  ['scan-outline', 'Fill the frame', 'Put the affected area in the middle so it fills most of the square.'],
  ['hand-left-outline', 'Hold still', 'Keep the phone steady while you take the photo.'],
  ['color-filter-outline', 'No filters', 'Do not use beauty filters, zoom effects or edited photos.'],
];

export default function Instructions() {
  const { pick, busy, error } = useImagePicking('push');
  return (
    <Screen>
      <ModelBanner />
      <Card>
        {TIPS.map(([icon, title, text]) => (
          <View key={title} style={styles.tip}>
            <View style={styles.tipIcon}>
              <Ionicons name={icon as never} size={22} color={colors.primary} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={font.h3}>{title}</Text>
              <Text style={font.small}>{text}</Text>
            </View>
          </View>
        ))}
      </Card>
      {error ? <Banner tone="danger">{error}</Banner> : null}
      <Button
        testID="take-photo"
        title="Take a photo"
        icon="camera"
        loading={busy === 'camera'}
        disabled={!!busy}
        onPress={() => pick('camera')}
      />
      <Button
        testID="choose-photo"
        title="Choose from gallery"
        icon="images-outline"
        variant="secondary"
        loading={busy === 'library'}
        disabled={!!busy}
        onPress={() => pick('library')}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  tip: { flexDirection: 'row', alignItems: 'center', gap: space.md, paddingVertical: space.sm },
  tipIcon: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
