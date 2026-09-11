import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import { App } from './app/App';
import { WebTwinStateProvider } from './app/WebTwinState';
import { CmsProvider } from './features/cms/CmsContext';
import { PrefsProvider } from './features/settings/PrefsContext';
import {
  fetchAnonymousShare,
  getShareIdFromUrl,
  stripShareParamFromWindowUrl,
  type SettingsBundleV1,
} from './services/settingsBundle';
import './i18n';
import './styles/index.css';

async function loadPendingShareBundle(): Promise<SettingsBundleV1 | null> {
  const shareId = getShareIdFromUrl(window.location.href);
  if (!shareId) return null;
  try {
    const bundle = await fetchAnonymousShare(shareId);
    if (!bundle) {
      stripShareParamFromWindowUrl();
      return null;
    }
    return bundle;
  } catch {
    stripShareParamFromWindowUrl();
    return null;
  }
}

void loadPendingShareBundle().then((pendingShareBundle) => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <PrefsProvider>
        <WebTwinStateProvider>
          <CmsProvider>
            <App pendingShareBundle={pendingShareBundle} />
          </CmsProvider>
        </WebTwinStateProvider>
      </PrefsProvider>
    </StrictMode>,
  );
});
