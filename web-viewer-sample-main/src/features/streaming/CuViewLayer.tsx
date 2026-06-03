import React, { useLayoutEffect } from 'react';
import { createPortal } from 'react-dom';
import { CU_SETTINGS_LANGUAGE_KEY, CU_SETTINGS_TEXT_SIZE_KEY, SETTINGS_LANGUAGES, THEME_STORAGE_KEY } from '../cu/constants';
import i18n from '../../i18n';
import CUControls from '../cu/CUControls';
import OnboardingOverlay from '../cu/overlays/onboarding/OnboardingOverlay';
import CoinPoiOverlay from '../cu/overlays/CoinPoiOverlay';
import ImportSettingsDialog from '../cu/controls/ImportSettingsDialog';
import { useControl, useStream, useChat, useAppUI, useSpatialSound } from './contexts';

const CuViewLayer: React.FC = () => {
    const ctrl = useControl();
    const stream = useStream();
    const chat = useChat();
    const appUI = useAppUI();
    const spatialSound = useSpatialSound();

    useLayoutEffect(() => {
        if (typeof document === 'undefined') return;
        // Wait until the user accepts or declines a share link — avoids flashing
        // stale localStorage from a prior session before the import dialog.
        if (appUI.settingsImportBundle != null) return;
        try {
            const lang = window.localStorage.getItem(CU_SETTINGS_LANGUAGE_KEY);
            if (lang && SETTINGS_LANGUAGES.some((o) => o.i18nCode === lang) && i18n.language !== lang) {
                void i18n.changeLanguage(lang);
            }
        } catch {
            /* ignore */
        }
        try {
            const raw = window.localStorage.getItem(CU_SETTINGS_TEXT_SIZE_KEY);
            const n = raw != null ? Number(raw) : 100;
            const pct = Number.isFinite(n) ? Math.min(115, Math.max(85, n)) : 100;
            document.documentElement.style.setProperty('--cu-app-font-scale', String(pct / 100));
        } catch {
            document.documentElement.style.setProperty('--cu-app-font-scale', '1');
        }
        try {
            const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
            if (saved === 'light' || saved === 'dark') {
                document.documentElement.setAttribute('data-theme', saved);
            }
        } catch {
            /* ignore */
        }
    }, [appUI.settingsImportBundle]);

    return (
        <>
            {appUI.settingsImportBundle != null && (
                <ImportSettingsDialog
                    onAccept={appUI.acceptSettingsImport}
                    onDecline={appUI.declineSettingsImport}
                    shareIncludesBookmarks={appUI.settingsImportBundle?.bookmarks != null}
                />
            )}

            {!appUI.seatArrivalCelebrationVisible && !appUI.poiArrivalVisible && !appUI.onboardingVisible && !ctrl.videobookOpen && !spatialSound.isOpen && (!ctrl.avatarChatOpen || chat.chatOpenSource === 'search') && (
                appUI.streamNavOverlayActive && appUI.seatRouteCuPortalEl
                    ? createPortal(<CUControls />, appUI.seatRouteCuPortalEl)
                    : /* Fallback: keep CU chrome when overlay is active but portal node is missing (e.g. timing) */
                      <CUControls />
            )}

            {appUI.onboardingVisible &&
                appUI.settingsImportBundle == null &&
                stream.streamReady &&
                !stream.sceneLoading && (
                <OnboardingOverlay />
            )}

            <CoinPoiOverlay />
        </>
    );
};

export default CuViewLayer;
