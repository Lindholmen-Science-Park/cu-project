import React, { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import CUControls from '../cu/CUControls';
import OnboardingOverlay from '../cu/overlays/onboarding/OnboardingOverlay';
import SagaWelcomeOnboarding from '../cu/overlays/onboarding/SagaWelcomeOnboarding';
import CoinPoiOverlay from '../cu/overlays/CoinPoiOverlay';
import ImportSettingsDialog from '../cu/controls/ImportSettingsDialog';
import { useControl, useStream, useChat, useAppUI, useSpatialSound, useEnvironment } from './contexts';

const CuViewLayer: React.FC = () => {
    const ctrl = useControl();
    const stream = useStream();
    const chat = useChat();
    const appUI = useAppUI();
    const spatialSound = useSpatialSound();
    const env = useEnvironment();
    /** True once Saga proximity fired during phase 2 — avoids dismiss before first sync. */
    const hadSagaProximityRef = useRef(false);

    useEffect(() => {
        if (ctrl.avatarChatOpen && appUI.sagaWelcomeOnboardingVisible) {
            appUI.dismissSagaWelcomeOnboarding();
        }
    }, [ctrl.avatarChatOpen, appUI.sagaWelcomeOnboardingVisible, appUI.dismissSagaWelcomeOnboarding]);

    useEffect(() => {
        if (env.currentCamera === 'bird_eye' && appUI.sagaWelcomeOnboardingVisible) {
            appUI.dismissSagaWelcomeOnboarding();
        }
    }, [env.currentCamera, appUI.sagaWelcomeOnboardingVisible, appUI.dismissSagaWelcomeOnboarding]);

    useEffect(() => {
        if (!appUI.sagaWelcomeOnboardingVisible) {
            hadSagaProximityRef.current = false;
            return;
        }
        const nearSaga = ctrl.nearestNpc?.id === 'avatar_saga';
        if (nearSaga) {
            hadSagaProximityRef.current = true;
            return;
        }
        if (hadSagaProximityRef.current) {
            appUI.dismissSagaWelcomeOnboarding();
            hadSagaProximityRef.current = false;
        }
    }, [ctrl.nearestNpc, appUI.sagaWelcomeOnboardingVisible, appUI.dismissSagaWelcomeOnboarding]);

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

            {appUI.sagaWelcomeOnboardingVisible &&
                !appUI.onboardingVisible &&
                appUI.settingsImportBundle == null &&
                stream.streamReady &&
                !stream.sceneLoading && (
                <SagaWelcomeOnboarding />
            )}

            <CoinPoiOverlay />
        </>
    );
};

export default CuViewLayer;
