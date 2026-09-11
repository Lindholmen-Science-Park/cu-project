import { createContext, useContext, useMemo, type ReactNode } from 'react';

import { parseDeepLink, type ExperienceMode, type WebTwinDeepLink } from '../services/deepLinks';
import { readWebTwinEnv, type WebTwinEnv } from '../services/env';

export type WebTwinState = WebTwinDeepLink & {
  env: WebTwinEnv;
  requestedMode: ExperienceMode;
};

const WebTwinStateContext = createContext<WebTwinState | null>(null);

export function WebTwinStateProvider({ children }: { children: ReactNode }) {
  const value = useMemo<WebTwinState>(() => {
    const deepLink = parseDeepLink();
    return {
      ...deepLink,
      env: readWebTwinEnv(),
      requestedMode: deepLink.mode,
    };
  }, []);

  return <WebTwinStateContext.Provider value={value}>{children}</WebTwinStateContext.Provider>;
}

export function useWebTwinState(): WebTwinState {
  const value = useContext(WebTwinStateContext);
  if (!value) {
    throw new Error('useWebTwinState must be used inside WebTwinStateProvider');
  }
  return value;
}
