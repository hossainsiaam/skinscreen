import { ConsentText } from '../../components/ConsentText';
import { Card, P, Screen } from '../../components/ui';
import { formatDate } from '../../lib/format';
import { useSession } from '../../lib/session';

export default function Terms() {
  const { consent } = useSession();
  return (
    <Screen>
      <Card>
        <ConsentText />
      </Card>
      {consent?.updated_at ? (
        <P muted>
          You agreed to version {consent.version} on {formatDate(consent.updated_at)}. Photo saving:{' '}
          {consent.allow_image_storage ? 'on' : 'off'}. Use for model improvement: {consent.allow_research_use ? 'on' : 'off'}.
        </P>
      ) : null}
    </Screen>
  );
}
