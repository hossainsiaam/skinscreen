import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, RefreshControl, View } from 'react-native';

import { ScanRow } from '../../../components/ScanRow';
import { ErrorView, Loading, P } from '../../../components/ui';
import { api } from '../../../lib/api';
import type { ScanSummary } from '../../../lib/types';
import { colors, space } from '../../../theme';

export default function History() {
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
