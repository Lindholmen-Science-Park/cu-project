import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import i18n, { isSupportedLanguage } from '../../i18n';
import { mergeUiPrefsFromBundle, type SettingsBundleV1 } from '../../services/settingsBundle';
import {
  applyPrefsToDom,
  chromeFromCuPrefs,
  DEFAULT_WEB_TWIN_PREFS,
  readCuUserPrefs,
  readPrefs,
  writeCuUserPrefs,
  writePrefs,
  type CuThemeMode,
  type WebTwinPrefs,
} from '../../services/prefs';

type PrefsContextValue = {
  prefs: WebTwinPrefs;
  setTheme: (theme: CuThemeMode) => void;
  setLanguage: (language: string) => void;
  setSelectedCmsEventId: (eventId: string | null) => void;
  patchPrefs: (patch: Partial<WebTwinPrefs>) => void;
  applyImportedBundle: (bundle: SettingsBundleV1) => void;
};

const PrefsContext = createContext<PrefsContextValue | null>(null);

function loadInitialPrefs(): WebTwinPrefs {
  const prefs = readPrefs();
  applyPrefsToDom(prefs);
  return prefs;
}

export function PrefsProvider({ children }: { children: ReactNode }) {
  const [prefs, setPrefs] = useState<WebTwinPrefs>(loadInitialPrefs);

  useEffect(() => {
    const initial = readPrefs();
    if (initial.languageEverConfirmed && isSupportedLanguage(initial.language)) {
      void i18n.changeLanguage(initial.language);
    }
  }, []);

  const commit = useCallback((updater: (current: WebTwinPrefs) => WebTwinPrefs) => {
    setPrefs((current) => {
      const next = updater(current);
      applyPrefsToDom(next);
      writePrefs(next);
      return next;
    });
  }, []);

  const setTheme = useCallback(
    (theme: CuThemeMode) => {
      commit((current) => ({ ...current, theme }));
    },
    [commit],
  );

  const setLanguage = useCallback(
    (language: string) => {
      const nextLang = isSupportedLanguage(language) ? language : DEFAULT_WEB_TWIN_PREFS.language;
      void i18n.changeLanguage(nextLang);
      commit((current) => ({ ...current, language: nextLang, languageEverConfirmed: true }));
    },
    [commit],
  );

  const setSelectedCmsEventId = useCallback(
    (eventId: string | null) => {
      commit((current) =>
        current.selectedCmsEventId === eventId ? current : { ...current, selectedCmsEventId: eventId },
      );
    },
    [commit],
  );

  const patchPrefs = useCallback(
    (patch: Partial<WebTwinPrefs>) => {
      if (patch.language && isSupportedLanguage(patch.language)) {
        void i18n.changeLanguage(patch.language);
        patch = { ...patch, language: patch.language, languageEverConfirmed: true };
      }
      commit((current) => ({ ...current, ...patch }));
    },
    [commit],
  );

  const applyImportedBundle = useCallback((bundle: SettingsBundleV1) => {
    const merged = mergeUiPrefsFromBundle(readCuUserPrefs(), bundle);
    writeCuUserPrefs(merged);
    const next = chromeFromCuPrefs(merged);
    applyPrefsToDom(next);
    if (isSupportedLanguage(next.language)) {
      void i18n.changeLanguage(next.language);
    }
    setPrefs(next);
  }, []);

  const value = useMemo(
    () => ({ prefs, setTheme, setLanguage, setSelectedCmsEventId, patchPrefs, applyImportedBundle }),
    [prefs, setTheme, setLanguage, setSelectedCmsEventId, patchPrefs, applyImportedBundle],
  );

  return <PrefsContext.Provider value={value}>{children}</PrefsContext.Provider>;
}

export function usePrefs(): PrefsContextValue {
  const value = useContext(PrefsContext);
  if (!value) {
    throw new Error('usePrefs must be used inside PrefsProvider');
  }
  return value;
}
