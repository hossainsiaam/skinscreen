import { Ionicons } from '@expo/vector-icons';
import { Redirect, router } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import { Banner, Button, Card, H2, P, Screen } from '../../../components/ui';
import { scanDraft, useScanDraft } from '../../../lib/scanDraft';
import { useImagePicking } from '../../../lib/useImagePicking';
import { colors, font, space } from '../../../theme';

/** "Show Quality Warning" step of Figure 2.3.2. */
export default function Quality() {
  const draft = useScanDraft();
  const { pick, busy, error } = useImagePicking('replace');
  if (!draft.quality) return <Redirect href="/scan/preview" />;
  const { issues, can_continue } = draft.quality;
  const notSkin = draft.quality.code === 'not_skin' || issues.some((i) => i.code === 'not_skin');

  return (
    <Screen>
      <H2>{notSkin ? 'This does not look like skin' : can_continue ? 'The photo could be better' : 'Please take a new photo'}</H2>
      <P muted>
        {notSkin
          ? 'The app only works on close-up photos of skin. Nothing was saved.'
          : can_continue
            ? 'You can still continue, but a better photo gives a more reliable result.'
            : 'The app cannot give a reliable result from this photo.'}
      </P>

      <Card style={{ marginTop: space.md }}>
        {issues.map((i) => (
          <View key={i.code} style={styles.issue}>
            <Ionicons
              name={i.severity === 'error' ? 'close-circle' : 'warning'}
              size={22}
              color={i.severity === 'error' ? colors.danger : colors.warning}
            />
            <Text style={[font.body, { flex: 1 }]}>{i.message}</Text>
          </View>
        ))}
      </Card>

      {error ? <Banner tone="danger">{error}</Banner> : null}
      <Button
        title={draft.source === 'library' ? 'Choose another photo' : 'Retake photo'}
        icon={draft.source === 'library' ? 'images-outline' : 'camera'}
        loading={!!busy}
        onPress={() => pick(draft.source === 'library' ? 'library' : 'camera')}
      />
      {can_continue ? (
        <Button
          testID="continue-anyway"
          title="Continue anyway"
          variant="secondary"
          onPress={() => {
            scanDraft.set({ acceptWarnings: true });
            router.replace('/scan/analyzing');
          }}
        />
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  issue: { flexDirection: 'row', alignItems: 'flex-start', gap: space.md, paddingVertical: space.sm },
});
