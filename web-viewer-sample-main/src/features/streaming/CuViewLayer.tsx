import React from 'react';
import { createPortal } from 'react-dom';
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
