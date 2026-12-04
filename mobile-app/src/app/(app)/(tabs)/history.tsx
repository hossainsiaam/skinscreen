import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, RefreshControl, Text, View } from 'react-native';

import { AdBanner } from '../../../components/AdBanner';
import { ScanRow } from '../../../components/ScanRow';
import { ErrorView, Loading, P } from '../../../components/ui';
import { usePlan } from '../../../lib/plan';
import { api } from '../../../lib/api';
import type { ScanSummary } from '../../../lib/types';
import { colors, fonts, space } from '../../../theme';

export default function History() {
  const { plan } = usePlan();
  const days = plan?.features.history_days;
  const [items, setItems] = useState<ScanSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const r = await api.listScans(50);
      setItems(r.items);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      void load();
    }, [load]),
  );

  if (error && !items) return <ErrorView message={error} onRetry={load} />;
  if (!items) return <Loading />;

  return (
    <FlatList
      style={{ backgroundColor: colors.bg }}
      contentContainerStyle={{ padding: space.lg, maxWidth: 640, width: '100%', alignSelf: 'center' }}
      data={items}
      keyExtractor={(s) => s.id}
      renderItem={({ item }) => <ScanRow scan={item} />}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={async () => {
            setRefreshing(true);
            await load();
            setRefreshing(false);
          }}
        />
      }
      ListHeaderComponent={
        <>
          <AdBanner />
          {days ? (
            <P muted style={{ marginBottom: space.md }}>
              On the Free plan, scans are kept for {days} days and then deleted.{' '}
              <Text style={{ color: colors.primary, fontFamily: fonts.bodySemi }} onPress={() => router.push('/plans')}>
                Keep them with Pro
              </Text>
            </P>
          ) : null}
        </>
      }
      ListEmptyComponent={
        <View style={{ paddingTop: space.xxl }}>
          <P muted style={{ textAlign: 'center' }}>
            No scans yet. Start a scan from the Home tab.
          </P>
        </View>
      }
    />
  );
}
