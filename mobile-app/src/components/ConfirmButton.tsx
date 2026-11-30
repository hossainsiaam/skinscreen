import type { ComponentProps } from 'react';
import { useState } from 'react';
import { View } from 'react-native';

import { Button, P } from './ui';

/**
 * Two-step button for destructive actions. Works the same on Android, iOS and
 * web without system pop-ups.
 */
export function ConfirmButton({
  title,
  confirmText,
  onConfirm,
  icon,
}: {
  title: string;
  confirmText: string;
  onConfirm: () => Promise<void>;
  icon?: ComponentProps<typeof Button>['icon'];
}) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!asking) return <Button title={title} variant="danger" icon={icon} onPress={() => setAsking(true)} />;
  return (
    <View>
      <P style={{ marginTop: 8 }}>{confirmText}</P>
      {error ? <P style={{ color: '#B42318' }}>{error}</P> : null}
      <Button
        title="Yes, continue"
        variant="danger"
        loading={busy}
        onPress={async () => {
          setBusy(true);
          setError(null);
          try {
            await onConfirm();
          } catch (e) {
            setError((e as Error).message);
            setBusy(false);
          }
        }}
      />
      <Button title="Cancel" variant="ghost" onPress={() => setAsking(false)} />
    </View>
  );
}
