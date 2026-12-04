import { Ionicons } from '@expo/vector-icons';
import Constants from 'expo-constants';
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { ConfirmButton } from '../../../components/ConfirmButton';
import { AdBanner } from '../../../components/AdBanner';
import { Banner, Button, Card, P, Screen, ToggleRow } from '../../../components/ui';
import { api } from '../../../lib/api';
import { useAppInfo } from '../../../lib/appInfo';
import { config } from '../../../lib/config';
import { planSummary, shortDate, usePlan } from '../../../lib/plan';
import { useSession } from '../../../lib/session';
import { colors, font, space } from '../../../theme';

function LinkRow({ icon, label, onPress }: { icon: never | string; label: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} style={styles.linkRow} accessibilityRole="button">
      <Ionicons name={icon as never} size={20} color={colors.primaryDark} />
      <Text style={[font.body, { flex: 1 }]}>{label}</Text>
      <Ionicons name="chevron-forward" size={18} color={colors.muted} />
    </Pressable>
  );
}

export default function Settings() {
  const { user, consent, updateConsent, withdrawConsent, signOut } = useSession();
  const { online } = useAppInfo();
  const { plan, refresh: refreshPlan } = usePlan();
  useFocusEffect(
    useCallback(() => {
      void refreshPlan();
    }, [refreshPlan]),
  );
  const [message, setMessage] = useState<string | null>(null);

  return (
    <Screen>
      {message ? <Banner tone="success">{message}</Banner> : null}

      <Card>
        <Text style={font.small}>Account</Text>
        <Text style={font.h3}>{user?.email}</Text>
        <Text style={font.small}>
          Server: {online === false ? 'not reachable' : online ? 'connected' : 'checking...'} ({config.apiUrl})
        </Text>
      </Card>

      {plan ? (
        <Card>
          <Text style={font.small}>Plan</Text>
          <Text style={font.h3}>
            {plan.plan_name}
            {plan.plan === 'pro' && plan.expires_at ? ` until ${shortDate(plan.expires_at)}` : ''}
          </Text>
          <Text style={font.small}>{planSummary(plan)}</Text>
          <LinkRow
            icon="pricetags-outline"
            label={plan.plan === 'pro' ? 'Manage your plan' : 'See plans and prices'}
            onPress={() => router.push('/plans')}
          />
        </Card>
      ) : null}

      <AdBanner />

      <Card>
        <Text style={[font.h3, { marginBottom: space.xs }]}>Privacy</Text>
        <ToggleRow
          label="Save my photos with my results"
          description="When off, photos are analysed and then discarded. Only the result is kept."
          value={!!consent?.allow_image_storage}
          onChange={async (v) => {
            await updateConsent({ allowImageStorage: v, allowResearchUse: v && !!consent?.allow_research_use });
          }}
        />
        <ToggleRow
          label="Allow saved photos to help improve the app"
          description="Photos are used without your name."
          value={!!consent?.allow_research_use}
          disabled={!consent?.allow_image_storage}
          onChange={async (v) => {
            await updateConsent({ allowImageStorage: !!consent?.allow_image_storage, allowResearchUse: v });
          }}
        />
        <LinkRow icon="document-text-outline" label="Read the consent terms" onPress={() => router.push('/terms')} />
      </Card>

      <Card>
        <LinkRow icon="information-circle-outline" label="How the app works" onPress={() => router.push('/about')} />
      </Card>

      <Card>
        <Text style={[font.h3, { marginBottom: space.xs }]}>Your data</Text>
        <P muted>Delete every scan and saved photo from the server. Your account stays.</P>
        <ConfirmButton
          title="Delete all my scans"
          icon="trash-outline"
          confirmText="This permanently deletes all your scans and photos. It cannot be undone."
          onConfirm={async () => {
            const r = await api.deleteMyData();
            // deleteMyData also removes the stored consent, so save it again
            await updateConsent({
              allowImageStorage: !!consent?.allow_image_storage,
              allowResearchUse: !!consent?.allow_research_use,
            });
            setMessage(`Deleted ${r.deleted_scans} scan(s).`);
          }}
        />
        <ConfirmButton
          title="Withdraw consent"
          icon="hand-left-outline"
          confirmText="This deletes all your data, signs you out and returns to the start screen."
          onConfirm={withdrawConsent}
        />
      </Card>

      <Button title="Sign out" variant="secondary" icon="log-out-outline" onPress={signOut} />
      <View style={{ alignItems: 'center', marginTop: space.lg }}>
        <Text style={font.small}>
          {config.appName} v{Constants.expoConfig?.version ?? '1.0.0'} · {config.project.course}
        </Text>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  linkRow: { flexDirection: 'row', alignItems: 'center', gap: space.md, paddingVertical: space.md },
});
