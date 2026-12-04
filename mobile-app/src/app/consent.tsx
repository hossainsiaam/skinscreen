import { router } from 'expo-router';
import { useState } from 'react';

import { ConsentText } from '../components/ConsentText';
import { Button, Card, Checkbox, H2, P, Screen, Spacer } from '../components/ui';
import { useSession } from '../lib/session';

export default function ConsentScreen() {
  const { acceptConsent } = useSession();
  const [notDiagnosis, setNotDiagnosis] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [saveImages, setSaveImages] = useState(false);
  const [research, setResearch] = useState(false);
  const [busy, setBusy] = useState(false);

  const canAgree = notDiagnosis && processing;

  return (
    <Screen>
      <H2>Before you start</H2>
      <P muted>Please read this and choose what you agree to.</P>
      <Spacer h={12} />
      <Card>
        <ConsentText />
      </Card>

      <Card>
        <Checkbox
          testID="consent-diagnosis"
          checked={notDiagnosis}
          onChange={setNotDiagnosis}
          label="I understand the result is a screening, not a medical diagnosis. (required)"
        />
        <Checkbox
          testID="consent-processing"
          checked={processing}
          onChange={setProcessing}
          label="I agree that my skin photo is sent to the SkinScreen server for analysis. (required)"
        />
        <Checkbox
          checked={saveImages}
          onChange={(v) => {
            setSaveImages(v);
            if (!v) setResearch(false);
          }}
          label="Save my photos with my results (optional)"
          description="Lets you compare photos over time. You can change this later."
        />
        <Checkbox
          checked={research}
          onChange={(v) => {
            setResearch(v);
            if (v) setSaveImages(true);
          }}
          label="Allow my saved photos to be used, without my name, to help improve the app (optional)"
        />
      </Card>

      <Button
        testID="consent-agree"
        title="I agree"
        icon="checkmark"
        disabled={!canAgree}
        loading={busy}
        onPress={async () => {
          setBusy(true);
          await acceptConsent({ allowImageStorage: saveImages, allowResearchUse: research });
          // The root layout now unlocks the sign-in screens automatically.
        }}
      />
      <Button title="I do not agree" variant="ghost" onPress={() => (router.canGoBack() ? router.back() : router.replace('/begin'))} />
    </Screen>
  );
}
