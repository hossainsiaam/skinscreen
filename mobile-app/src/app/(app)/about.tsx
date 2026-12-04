import { Text, View } from 'react-native';

import { ModelBanner } from '../../components/ModelBanner';
import { Bullet, Card, H3, P, Screen } from '../../components/ui';
import { useAppInfo } from '../../lib/appInfo';
import { config } from '../../lib/config';
import { pct } from '../../lib/format';
import { colors, font, space } from '../../theme';

export default function About() {
  const { info, online } = useAppInfo();
  const m = info.model;
  const perClass = m?.test_metrics?.per_class ?? [];

  return (
    <Screen>
      <ModelBanner />
      <Card>
        <H3>How the app works</H3>
        <Bullet icon="checkmark-done-outline">
          First the photo is checked: it must be sharp, well lit, big enough and show skin. Otherwise you are asked for a
          new photo.
        </Bullet>
        <Bullet icon="image-outline">The photo is resized to 224 × 224 and its contrast is improved with CLAHE.</Bullet>
        <Bullet icon="layers-outline">
          EfficientNetB0, a CNN, turns the photo and its mirror image into 1,280 numbers that describe its patterns.
        </Bullet>
        <Bullet icon="git-network-outline">
          Neutrosophic Feature Transformation adds three values: Truth, Indeterminacy and Falsity, based on distances to
          the learned class centres. An SVM classifier (RBF kernel) uses them.
        </Bullet>
        <Bullet icon="analytics-outline">
          The final decision comes from {m?.final_model ?? 'the model chosen on the validation set'}.
        </Bullet>
        <Bullet icon="help-circle-outline">
          If the photo shows skin but is unlike every class the app learned, it says {'"Other Disease"'} and asks
          you to see a doctor.
        </Bullet>
        <Bullet icon="color-palette-outline">The heat map (Grad-CAM) shows which part of the photo the app focused on. It is a rough guide.</Bullet>
      </Card>

      <Card>
        <H3>Current model</H3>
        {online === false ? <P muted>Server not reachable.</P> : null}
        <Row k="Version" v={m?.version ?? '-'} />
        <Row k="Pipeline" v={m ? `${m.backbone} → ${m.feature_processing} → ${m.classifier}` : '-'} />
        {m?.final_model ? <Row k="Final decision" v={m.final_model} /> : null}
        <Row k="Classes" v={info.classes.join(', ')} />
        {m?.test_metrics?.accuracy != null ? <Row k="Test accuracy" v={pct(m.test_metrics.accuracy, 1)} /> : null}
      </Card>

      {perClass.length ? (
        <Card>
          <H3>Test results per class</H3>
          <P muted>Project target: sensitivity above 90% with specificity between 60% and 90%.</P>
          {perClass.map((c) => (
            <View key={c.class} style={{ marginTop: space.sm }}>
              <Text style={font.h3}>{c.class}</Text>
              <Text style={font.small}>
                Sensitivity {pct(c.sensitivity, 1)} · Specificity {pct(c.specificity, 1)} · Precision {pct(c.precision, 1)} · F1{' '}
                {pct(c.f1, 1)}
              </Text>
            </View>
          ))}
        </Card>
      ) : null}

      <Card>
        <H3>Limits</H3>
        <Bullet>
          The app was trained on dermatitis, psoriasis and normal skin. It tries to flag other conditions as {'"Other Disease"'}
          , but it can still misread them as one of the known classes.
        </Bullet>
        <Bullet>It learned from a limited set of photos. Results can be less reliable for some skin tones, body areas or lighting.</Bullet>
        <Bullet>It does not judge how severe a condition is. Severe symptoms always need a doctor.</Bullet>
      </Card>

      <Card>
        <H3>Project</H3>
        <P>{config.project.course}</P>
        <P muted>{config.project.university}</P>
        <P muted>Supervisor: {config.project.supervisor}</P>
        <P muted>Team: {config.project.team.join(', ')}</P>
      </Card>
      <P muted style={{ textAlign: 'center', color: colors.muted }}>
        {info.disclaimer}
      </P>
    </Screen>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: space.md, paddingVertical: 4 }}>
      <Text style={font.small}>{k}</Text>
      <Text style={[font.body, { flex: 1, textAlign: 'right', fontSize: 14 }]}>{v}</Text>
    </View>
  );
}
