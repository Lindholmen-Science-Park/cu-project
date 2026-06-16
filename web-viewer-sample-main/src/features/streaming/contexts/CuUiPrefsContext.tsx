import React, {
    createContext,
    useCallback,
    useContext,
    useLayoutEffect,
    useMemo,
    useState,
} from 'react';
import { useTranslation } from 'react-i18next';
import { SETTINGS_LANGUAGES } from '../../cu/constants';
import type { SettingsLanguageId } from '../../cu/types';
import { aiLanguageFor } from '../../../services/aiLanguage';
import { sendMessage } from '../messaging';
import { peekSettingsBundleFromUrl } from '../../../services/settingsBundle';
import type { SettingsBundleV1 } from '../../../services/settingsBundle';
import { BOOKMARKS_CHANGED_EVENT, type BookmarkStorageFile } from '../../cu/bookmarks/bookmarkTypes';
import { mergeImportedBookmarks } from '../../../services/settingsBundle/bookmarksImport';
import { mergeUiPrefsFromBundle } from '../../../services/settingsBundle/mergeUiPrefsFromBundle';
import {
    type CuUserPrefsV1,
    readUserPrefs,
    USER_PREFS_CHANGED_EVENT,
    writeUserPrefs,
} from '../../../services/userPrefs/userPrefsStorage';
import { applyUserPrefsToDom } from '../../../services/userPrefs/userPrefsDom';

function settingsLanguageIdFromCode(code: string): SettingsLanguageId {
    const base = String(code || 'en').split('-')[0];
    return SETTINGS_LANGUAGES.find((o) => o.i18nCode === base)?.id ?? 'english';
}

function isBookmarkStorageFile(value: unknown): value is BookmarkStorageFile {
    return (
        value != null &&
        typeof value === 'object' &&
        Array.isArray((value as BookmarkStorageFile).bookmarks)
    );
}

function mergePrefs(current: CuUserPrefsV1, patch: Partial<CuUserPrefsV1>): CuUserPrefsV1 {
    return { ...current, ...patch, v: current.v };
}

export interface CuUiPrefsContextType {
    prefs: CuUserPrefsV1;
    settingsLightMode: boolean;
    settingsLanguageId: SettingsLanguageId;
    setThemeLightMode: (light: boolean) => void;
    setLanguage: (id: SettingsLanguageId, options?: { confirm?: boolean; persist?: boolean }) => void;
    setTextSizePct: (pct: number) => void;
    setFullScreenNarration: (value: boolean) => void;
    setNarrateByDefault: (value: boolean) => void;
    setEnvironmentSoundEnabled: (value: boolean) => void;
    setSoundEffectsEnabled: (value: boolean) => void;
    setEnvVolume: (value: number) => void;
    confirmOnboardingLanguage: (id: SettingsLanguageId) => void;
    /** Persist saga welcome completion so onboarding is skipped on refresh. */
    markOnboardingCompleted: () => void;
    /** Apply saved `goteverse.cu.userPrefs.v1` to React state, DOM, and i18n (e.g. after declining a share link). */
    rehydrateFromStorage: () => void;
    applyFromBundle: (bundle: SettingsBundleV1) => void;
}

const CuUiPrefsContext = createContext<CuUiPrefsContextType | null>(null);

export function CuUiPrefsProvider({ children }: { children: React.ReactNode }) {
    const { i18n } = useTranslation();
    const [prefs, setPrefs] = useState<CuUserPrefsV1>(() => readUserPrefs());

    const updatePrefs = useCallback((updater: (current: CuUserPrefsV1) => CuUserPrefsV1) => {
        setPrefs((current) => {
            const next = updater(current);
            writeUserPrefs(next);
            return next;
        });
    }, []);

    const applyLanguageToRuntime = useCallback(
        (i18nCode: string, options?: { confirm?: boolean; persist?: boolean }) => {
            void i18n.changeLanguage(i18nCode);
            try {
                sendMessage('ai.agent.setLanguage', { language: aiLanguageFor(i18nCode) });
            } catch {
                /* stream not ready */
            }
            if (options?.persist === false) return;
            updatePrefs((current) =>
                mergePrefs(current, {
                    language: i18nCode,
                    ...(options?.confirm ? { languageEverConfirmed: true } : {}),
                }),
            );
        },
        [i18n, updatePrefs],
    );

    const applyStoredPrefsToRuntime = useCallback(
        (stored: CuUserPrefsV1) => {
            setPrefs(stored);
            applyUserPrefsToDom(stored);
            if (stored.languageEverConfirmed && i18n.language.split('-')[0] !== stored.language) {
                void i18n.changeLanguage(stored.language);
                try {
                    sendMessage('ai.agent.setLanguage', { language: aiLanguageFor(stored.language) });
                } catch {
                    /* stream not ready */
                }
            }
        },
        [i18n],
    );

    const rehydrateFromStorage = useCallback(() => {
        applyStoredPrefsToRuntime(readUserPrefs());
    }, [applyStoredPrefsToRuntime]);

    useLayoutEffect(() => {
        if (typeof window === 'undefined') return;
        if (peekSettingsBundleFromUrl(window.location.href) != null) return;
        applyStoredPrefsToRuntime(readUserPrefs());
        // eslint-disable-next-line react-hooks/exhaustive-deps -- one-time hydration on mount unless import link defers
    }, []);

    useLayoutEffect(() => {
        const onExternalChange = () => setPrefs(readUserPrefs());
        window.addEventListener(USER_PREFS_CHANGED_EVENT, onExternalChange);
        return () => window.removeEventListener(USER_PREFS_CHANGED_EVENT, onExternalChange);
    }, []);

    const setThemeLightMode = useCallback(
        (light: boolean) => {
            const theme = light ? 'light' : 'dark';
            updatePrefs((current) => {
                applyUserPrefsToDom({ theme, textSizePct: current.textSizePct });
                return mergePrefs(current, { theme });
            });
        },
        [updatePrefs],
    );

    const setLanguage = useCallback(
        (id: SettingsLanguageId, options?: { confirm?: boolean; persist?: boolean }) => {
            const lang = SETTINGS_LANGUAGES.find((o) => o.id === id);
            if (!lang?.i18nCode) return;
            applyLanguageToRuntime(lang.i18nCode, options);
        },
        [applyLanguageToRuntime],
    );

    const setTextSizePct = useCallback(
        (pct: number) => {
            const textSizePct = Math.min(115, Math.max(85, Math.round(pct)));
            updatePrefs((current) => {
                applyUserPrefsToDom({ theme: current.theme, textSizePct });
                return mergePrefs(current, { textSizePct });
            });
        },
        [updatePrefs],
    );

    const setFullScreenNarration = useCallback(
        (value: boolean) => updatePrefs((current) => mergePrefs(current, { fullScreenNarration: value })),
        [updatePrefs],
    );

    const setNarrateByDefault = useCallback(
        (value: boolean) => updatePrefs((current) => mergePrefs(current, { narrateTextByDefault: value })),
        [updatePrefs],
    );

    const setEnvironmentSoundEnabled = useCallback(
        (value: boolean) => updatePrefs((current) => mergePrefs(current, { environmentSoundEnabled: value })),
        [updatePrefs],
    );

    const setSoundEffectsEnabled = useCallback(
        (value: boolean) => updatePrefs((current) => mergePrefs(current, { soundEffectsEnabled: value })),
        [updatePrefs],
    );

    const setEnvVolume = useCallback(
        (value: number) => {
            const envVolume = Math.min(100, Math.max(0, Math.round(value)));
            updatePrefs((current) => mergePrefs(current, { envVolume }));
        },
        [updatePrefs],
    );

    const confirmOnboardingLanguage = useCallback(
        (id: SettingsLanguageId) => {
            setLanguage(id, { confirm: true });
        },
        [setLanguage],
    );

    const markOnboardingCompleted = useCallback(
        () => updatePrefs((current) => mergePrefs(current, { onboardingCompleted: true })),
        [updatePrefs],
    );

    const applyFromBundle = useCallback(
        (bundle: SettingsBundleV1) => {
            updatePrefs((current) => {
                const next = mergeUiPrefsFromBundle(current, bundle);
                applyUserPrefsToDom(next);
                return next;
            });

            if (bundle.language) {
                void i18n.changeLanguage(bundle.language);
                try {
                    sendMessage('ai.agent.setLanguage', { language: aiLanguageFor(bundle.language) });
                } catch {
                    /* stream not ready */
                }
            }

            if (bundle.bookmarks != null && isBookmarkStorageFile(bundle.bookmarks)) {
                mergeImportedBookmarks(bundle.bookmarks);
                window.dispatchEvent(new CustomEvent(BOOKMARKS_CHANGED_EVENT));
            }

            try {
                window.dispatchEvent(new CustomEvent(USER_PREFS_CHANGED_EVENT));
            } catch {
                /* ignore */
            }
        },
        [i18n, updatePrefs],
    );

    const value = useMemo<CuUiPrefsContextType>(
        () => ({
            prefs,
            settingsLightMode: prefs.theme === 'light',
            settingsLanguageId: settingsLanguageIdFromCode(prefs.language),
            setThemeLightMode,
            setLanguage,
            setTextSizePct,
            setFullScreenNarration,
            setNarrateByDefault,
            setEnvironmentSoundEnabled,
            setSoundEffectsEnabled,
            setEnvVolume,
            confirmOnboardingLanguage,
            markOnboardingCompleted,
            rehydrateFromStorage,
            applyFromBundle,
        }),
        [
            prefs,
            setThemeLightMode,
            setLanguage,
            setTextSizePct,
            setFullScreenNarration,
            setNarrateByDefault,
            setEnvironmentSoundEnabled,
            setSoundEffectsEnabled,
            setEnvVolume,
            confirmOnboardingLanguage,
            markOnboardingCompleted,
            rehydrateFromStorage,
            applyFromBundle,
        ],
    );

    return <CuUiPrefsContext.Provider value={value}>{children}</CuUiPrefsContext.Provider>;
}

export function useCuUiPrefs(): CuUiPrefsContextType {
    const ctx = useContext(CuUiPrefsContext);
    if (!ctx) throw new Error('useCuUiPrefs must be used within CuUiPrefsProvider');
    return ctx;
}
