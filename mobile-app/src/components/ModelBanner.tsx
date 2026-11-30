import { useAppInfo } from '../lib/appInfo';
import type { ModelCard } from '../lib/types';
import { Banner } from './ui';

/** Warns loudly when the server runs the untrained stand-in model or is unreachable. */
export function ModelBanner({ model }: { model?: ModelCard | null }) {
  const { info, online } = useAppInfo();
  const card = model ?? info.model;
  if (online === false && !model) {
    return (
      <Banner tone="warning" title="Server not reachable">
        Check your internet connection. Scanning needs a connection to the AI server.
      </Banner>
    );
  }
  if (card?.is_standin) {
    return (
      <Banner tone="danger" title="Demo model: results are meaningless">
        The server is running an untrained stand-in model for testing. Copy the trained model files from Kaggle to the
        inference service before real use.
      </Banner>
    );
  }
  return null;
}
