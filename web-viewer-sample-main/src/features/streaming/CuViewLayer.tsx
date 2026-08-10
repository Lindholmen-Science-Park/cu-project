import React, { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import CUControls from '../cu/CUControls';
import OnboardingOverlay from '../cu/overlays/onboarding/OnboardingOverlay';
import SagaWelcomeOnboarding from '../cu/overlays/onboarding/SagaWelcomeOnboarding';
import NavTourOverlay from '../cu/overlays/onboarding/navTour/NavTourOverlay';
import { useNavTour } from '../cu/overlays/onboarding/navTour/NavTourContext';
import CoinPoiOverlay from '../cu/overlays/CoinPoiOverlay';
import ImportSettingsDialog from '../cu/controls/ImportSettingsDialog';
import { useControl, useStream, useChat, useAppUI, useSpatialSound, useEnvironment } from './contexts';

const CuViewLayer: React.FC = () => {
    const ctrl = useControl();
    const stream = useStream();
    const chat = useChat();
    const appUI = useAppUI();
    const navTour = useNavTour();
    const spatialSound = useSpatialSound();
    const env = useEnvironment();
    /** True once Saga proximity fired during phase 2 — avoids dismiss before first sync. */
    const hadSagaProximityRef = useRef(false);

    useEffect(() => {
        if (
            ctrl.avatarChatOpen
            && appUI.sagaWelcomeOnboardingVisible
            && !navTour.suppressWelcomeDismiss
        ) {
            appUI.dismissSagaWelcomeOnboarding();
        }
    }, [
        ctrl.avatarChatOpen,
        appUI.sagaWelcomeOnboardingVisible,
        appUI.dismissSagaWelcomeOnboarding,
        navTour.suppressWelcomeDismiss,
    ]);

    useEffect(() => {
        if (env.currentCamera === 'bird_eye' && appUI.sagaWelcomeOnboardingVisible) {
            appUI.dismissSagaWelcomeOnboarding();
        }
    }, [env.currentCamera, appUI.sagaWelcomeOnboardingVisible, appUI.dismissSagaWelcomeOnboarding]);

    useEffect(() => {
        if (
            !appUI.sagaWelcomeOnboardingVisible
            || navTour.inTour
            || navTour.suppressWelcomeDismiss
        ) {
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
    }, [
        ctrl.nearestNpc,
        appUI.sagaWelcomeOnboardingVisible,
        appUI.dismissSagaWelcomeOnboarding,
        navTour.inTour,
        navTour.suppressWelcomeDismiss,
    ]);

    const hideCuChromeForTour = navTour.inTour;
    const onboardingUiVisible =
        (appUI.onboardingVisible || appUI.sagaWelcomeOnboardingVisible) && appUI.onboardingSpawnReady;

    return (
        <>
            {appUI.settingsImportBundle != null && (
                <ImportSettingsDialog
                    onAccept={appUI.acceptSettingsImport}
                    onDecline={appUI.declineSettingsImport}
                    shareIncludesBookmarks={appUI.settingsImportBundle?.bookmarks != null}
                />
            )}

            {!appUI.seatArrivalCelebrationVisible && !appUI.poiArrivalVisible && !onboardingUiVisible && !hideCuChromeForTour && !ctrl.videobookOpen && !spatialSound.isOpen && (!ctrl.avatarChatOpen || chat.chatOpenSource === 'search') && (
                appUI.streamNavOverlayActive && appUI.seatRouteCuPortalEl
                    ? createPortal(<CUControls />, appUI.seatRouteCuPortalEl)
                    : /* Fallback: keep CU chrome when overlay is active but portal node is missing (e.g. timing) */
                      <CUControls />
            )}

            {appUI.onboardingVisible &&
                appUI.onboardingSpawnReady &&
                appUI.settingsImportBundle == null &&
                !appUI.settingsImportResolving &&
                stream.streamReady &&
                !stream.sceneLoading && (
                <OnboardingOverlay />
            )}

            {appUI.sagaWelcomeOnboardingVisible &&
                appUI.onboardingSpawnReady &&
                !navTour.inTour &&
                !appUI.onboardingVisible &&
                appUI.settingsImportBundle == null &&
                !appUI.settingsImportResolving &&
                stream.streamReady &&
                !stream.sceneLoading && (
                <SagaWelcomeOnboarding />
            )}

            {navTour.inTour &&
                appUI.settingsImportBundle == null &&
                !appUI.settingsImportResolving &&
                stream.streamReady &&
                !stream.sceneLoading && (
                <NavTourOverlay />
            )}

            <CoinPoiOverlay />
        </>
    );
};

export default CuViewLayer;
