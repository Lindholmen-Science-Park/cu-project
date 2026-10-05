import React, { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppMode } from '../../context/AppModeContext';
import SettingsPanel from './controls/SettingsPanel';
import PeoplePanel from './controls/PeoplePanel';
import ControlsMenu from './controls/ControlsMenu';
import BookmarksPanel from './bookmarks/BookmarksPanel';
import VenueMapPanel from './venueMap/VenueMapPanel';
import { SettingsMenuListIcon } from './controls/settings-icons/SettingsIcons';
import {
    MainViewOverviewIcon,
    MainViewQuickSettingsIcon,
} from './controls/main-icons/MainViewIcons';
import './CUControls.css';
import '../streaming/DarkMode.css';
import { useCuModalBackgroundInert } from './hooks/useCuModalBackgroundInert';
import { useFitTextFontSize } from './hooks/useFitTextFontSize';

import { useStream, useNavigation, useControl, useAppUI, useEnvironment, useSpatialSound, useVideo360 } from '../streaming/contexts';
import { useNavTour } from './overlays/onboarding/navTour/NavTourContext';
import { beginViewTransition } from '../streaming/viewTransition';
import { resetPoiRouteOverlay } from '../streaming/poiRouteOverlayReset';
import {
    isVisualCaptureMode,
    markVisualCaptureReady,
    runVisualCaptureAnchorAction,
    visualCaptureParams,
} from '../../services/visualCapture';
import { CU_CONTROLS_CLOSE_ALL } from './controls/cuControlsEvents';
import { LeaveAccessCityButton, LeaveAccessCityDialog } from './controls/LeaveAccessCity';

const ViewToggleExploreIcon: React.FC = () => (
    <svg
        className="cu-view-toggle-icon cu-view-toggle-icon--explore"
        xmlns="http://www.w3.org/2000/svg"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        aria-hidden
    >
        <path
            d="M12.0006 2.73758C12.0006 2.17065 12.228 1.62694 12.6329 1.22607C13.0378 0.825187 13.5869 0.599976 14.1595 0.599976C14.7321 0.599976 15.2812 0.825187 15.6861 1.22607C16.091 1.62694 16.3184 2.17065 16.3184 2.73758C16.3184 3.30451 16.091 3.84822 15.6861 4.24909C15.2812 4.64997 14.7321 4.87518 14.1595 4.87518C13.5869 4.87518 13.0378 4.64997 12.6329 4.24909C12.228 3.84822 12.0006 3.30451 12.0006 2.73758ZM10.4938 9.47549C10.4488 9.4933 10.4084 9.51111 10.3634 9.52893L10.0036 9.68479C9.26593 10.0099 8.69921 10.6289 8.44284 11.386L8.3259 11.7333C8.07402 12.4815 7.25993 12.8823 6.50431 12.6329C5.74868 12.3835 5.34389 11.5775 5.59576 10.8293L5.7127 10.4819C6.22545 8.96335 7.35888 7.72532 8.83414 7.07514L9.19396 6.91927C10.1295 6.50956 11.1415 6.2958 12.167 6.2958C14.173 6.2958 15.9811 7.4893 16.7502 9.31962L17.4429 10.9629L18.4054 11.4394C19.116 11.7912 19.4039 12.6463 19.0485 13.3499C18.6932 14.0535 17.8297 14.3385 17.119 13.9867L15.9136 13.3944C15.4503 13.1629 15.086 12.7799 14.8881 12.3034L14.4563 11.2791L13.5883 14.196L15.8147 16.6008C16.0575 16.8636 16.2285 17.1798 16.3184 17.5271L17.3529 21.6287C17.5463 22.3902 17.0785 23.1651 16.3049 23.3566C15.5313 23.548 14.7532 23.0849 14.5598 22.3189L13.5703 18.3955L10.3904 14.962C9.7247 14.245 9.47732 13.243 9.7292 12.3034L10.4893 9.47549H10.4938ZM7.89411 18.3243L9.01855 15.5454C9.113 15.679 9.22095 15.8037 9.33339 15.9284L11.164 17.9057L10.5118 19.5178C10.4039 19.785 10.2419 20.0299 10.035 20.2348L7.25993 22.9825C6.69771 23.5391 5.78467 23.5391 5.22245 22.9825C4.66023 22.4258 4.66023 21.5218 5.22245 20.9651L7.89411 18.3243Z"
            fill="currentColor"
        />
    </svg>
);

const CUControls: React.FC = () => {
    const { t } = useTranslation();
    const { setMode } = useAppMode();
    const stream = useStream();
    const nav = useNavigation();
    const ctrl = useControl();
    const appUI = useAppUI();
    const navTour = useNavTour();
    const env = useEnvironment();
    const spatialSound = useSpatialSound();
    const video360 = useVideo360();

    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const [isPeopleOpen, setIsPeopleOpen] = useState(false);
    const [isSettingsPanelOpen, setIsSettingsPanelOpen] = useState(false);
    const [isBookmarksPanelOpen, setIsBookmarksPanelOpen] = useState(false);
    const [isVenueMapPanelOpen, setIsVenueMapPanelOpen] = useState(false);
    const [isLeaveDialogOpen, setIsLeaveDialogOpen] = useState(false);

    useEffect(() => {
        if (!isVisualCaptureMode() || !visualCaptureParams.view) return;

        switch (visualCaptureParams.view) {
            case 'settings':
                setIsSettingsPanelOpen(true);
                break;
            case 'controls-menu':
                setIsMenuOpen(true);
                break;
            case 'bookmarks':
                setIsBookmarksPanelOpen(true);
                break;
            case 'people-panel':
                setIsPeopleOpen(true);
                break;
            case 'venue-map':
                setIsVenueMapPanelOpen(true);
                break;
            case 'export-share':
                setIsSettingsPanelOpen(true);
                break;
            default:
                break;
        }

        const needsAnchor = runVisualCaptureAnchorAction(
            visualCaptureParams.view,
            visualCaptureParams.anchor,
        );
        const delayMs = needsAnchor ? 950 : 450;
        const timer = window.setTimeout(() => markVisualCaptureReady(), delayMs);
        return () => window.clearTimeout(timer);
    }, []);

    const hideCuChromeForTourNav =
        navTour.inTour || appUI.streamNavOverlayActive;
    /** Hamburger / view toggle / people — also hide while toilet/quiet list covers the stream. */
    const hideFloatingChrome =
        hideCuChromeForTourNav || nav.restroomWidgetOpen || nav.quietZoneWidgetOpen;
    /** Force-close menus on tour / seat-route only — toilet/quiet keep ControlsMenu mounted so closing returns to search. */
    const hideCuChrome = hideCuChromeForTourNav;

    const cuModalOpen =
        isPeopleOpen || isMenuOpen || isSettingsPanelOpen || isBookmarksPanelOpen || isVenueMapPanelOpen;
    useCuModalBackgroundInert(cuModalOpen || isLeaveDialogOpen);

    useEffect(() => {
        if (typeof window === 'undefined') return;
        const onToggle = () => {
            setIsMenuOpen((prev) => !prev);
            setIsPeopleOpen(false);
            setIsSettingsPanelOpen(false);
            setIsBookmarksPanelOpen(false);
            setIsVenueMapPanelOpen(false);
        };
        const onReopen = () => {
            setIsMenuOpen(false);
            setIsPeopleOpen(false);
            setIsSettingsPanelOpen(false);
            setIsBookmarksPanelOpen(false);
            setIsVenueMapPanelOpen(false);
            requestAnimationFrame(() => setIsMenuOpen(true));
        };
        const onCloseAll = () => {
            setIsMenuOpen(false);
            setIsPeopleOpen(false);
            setIsSettingsPanelOpen(false);
            setIsBookmarksPanelOpen(false);
            setIsVenueMapPanelOpen(false);
        };
        window.addEventListener('cu-controls-toggle-menu', onToggle);
        window.addEventListener('cu-controls-reopen-menu', onReopen);
        window.addEventListener(CU_CONTROLS_CLOSE_ALL, onCloseAll);
        const onOpenWorldSettings = () => {
            setIsSettingsPanelOpen(false);
            setIsBookmarksPanelOpen(false);
            setIsVenueMapPanelOpen(false);
            setIsMenuOpen(false);
            setIsPeopleOpen(true);
        };
        window.addEventListener('cu-open-3d-world-settings', onOpenWorldSettings);
        return () => {
            window.removeEventListener('cu-controls-toggle-menu', onToggle);
            window.removeEventListener('cu-controls-reopen-menu', onReopen);
            window.removeEventListener(CU_CONTROLS_CLOSE_ALL, onCloseAll);
            window.removeEventListener('cu-open-3d-world-settings', onOpenWorldSettings);
        };
    }, []);

    useEffect(() => {
        if (hideCuChrome) {
            setIsMenuOpen(false);
            setIsSettingsPanelOpen(false);
            setIsBookmarksPanelOpen(false);
            setIsVenueMapPanelOpen(false);
            setIsPeopleOpen(false);
            setIsLeaveDialogOpen(false);
        }
    }, [hideCuChrome]);

    const handleViewToggle = useCallback(() => {
        const isBirdEye = env.currentCamera === 'bird_eye';
        const target = isBirdEye ? 'first_person' : 'bird_eye';

        if (!isBirdEye && appUI.sagaWelcomeOnboardingVisible) {
            appUI.dismissSagaWelcomeOnboarding();
        }

        if (isBirdEye) {
            // Explore is a view toggle only — close bird-eye sheets so they do
            // not linger in first person. Teleport / Get directions keep their
            // own dismiss-or-handoff (they never call this handler).
            appUI.dismissSearchFlowForTeleport();
            resetPoiRouteOverlay({
                clearPoiRouteState: nav.clearPoiRouteState,
                setBirdEyeRoutePoints: ctrl.setBirdEyeRoutePoints,
            });
        }

        beginViewTransition({
            target: target === 'first_person' ? 'firstPerson' : 'birdEye',
            message: target === 'first_person'
                ? t('streaming.switchingFirstPerson')
                : t('streaming.switchingOverview'),
            onFadeOutComplete: () => {
                env.handleCameraChange(target);
            },
        });
    }, [env, nav, ctrl, t, appUI]);

    const viewToggleLabelText =
        env.currentCamera === 'bird_eye'
            ? t('controls.explore')
            : t('controls.viewToggleOverview');
    const { ref: viewToggleLabelRef, fontSizePx: viewToggleLabelFontSize } =
        useFitTextFontSize(viewToggleLabelText, { maxLines: 2 });

    if (!stream.streamReady || stream.sceneLoading || appUI.isViewer) return null;

    const dismissBirdEyeOverviewSheets = () => {
        if (env.currentCamera !== 'bird_eye') return;
        appUI.dismissOpenSheets();
        resetPoiRouteOverlay({
            clearPoiRouteState: nav.clearPoiRouteState,
            setBirdEyeRoutePoints: ctrl.setBirdEyeRoutePoints,
        });
    };

    const toggleMenu = () => {
        const opening = !isMenuOpen;
        setIsMenuOpen((prev) => !prev);
        if (isPeopleOpen) setIsPeopleOpen(false);
        setIsSettingsPanelOpen(false);
        setIsBookmarksPanelOpen(false);
        setIsVenueMapPanelOpen(false);
        if (opening) {
            dismissBirdEyeOverviewSheets();
        } else {
            // Chrome hamburger sits under the inert menu header while Find my
            // seat is open — the tap falls through here. Closing the menu must
            // also tear down the sheet (same as the menu X).
            appUI.dismissOpenSheets();
        }
    };

    const togglePeople = () => {
        const opening = !isPeopleOpen;
        setIsPeopleOpen((prev) => !prev);
        if (isMenuOpen) setIsMenuOpen(false);
        setIsSettingsPanelOpen(false);
        setIsBookmarksPanelOpen(false);
        setIsVenueMapPanelOpen(false);
        if (opening) dismissBirdEyeOverviewSheets();
    };

    const closeMenu = () => {
        appUI.dismissOpenSheets();
        setIsMenuOpen(false);
    };

    const openSettingsPanel = () => {
        setIsPeopleOpen(false);
        setIsSettingsPanelOpen(true);
        setIsBookmarksPanelOpen(false);
        setIsVenueMapPanelOpen(false);
        setIsMenuOpen(false);
    };

    const openBookmarksPanel = () => {
        setIsPeopleOpen(false);
        setIsBookmarksPanelOpen(true);
        setIsSettingsPanelOpen(false);
        setIsVenueMapPanelOpen(false);
        setIsMenuOpen(false);
    };

    const openVenueMapPanel = () => {
        setIsPeopleOpen(false);
        setIsVenueMapPanelOpen(true);
        setIsSettingsPanelOpen(false);
        setIsBookmarksPanelOpen(false);
        setIsMenuOpen(false);
    };

    const closeSettingsPanel = () => setIsSettingsPanelOpen(false);

    const closeBookmarksPanel = () => setIsBookmarksPanelOpen(false);

    const closeVenueMapPanel = () => setIsVenueMapPanelOpen(false);

    const closeSettingsAndOpenControlsMenu = () => {
        setIsSettingsPanelOpen(false);
        setIsBookmarksPanelOpen(false);
        setIsVenueMapPanelOpen(false);
        setIsPeopleOpen(false);
        setIsMenuOpen(true);
    };

    const closeBookmarksAndOpenControlsMenu = () => {
        setIsBookmarksPanelOpen(false);
        setIsSettingsPanelOpen(false);
        setIsVenueMapPanelOpen(false);
        setIsPeopleOpen(false);
        setIsMenuOpen(true);
    };

    const closeVenueMapAndOpenControlsMenu = () => {
        setIsVenueMapPanelOpen(false);
        setIsSettingsPanelOpen(false);
        setIsBookmarksPanelOpen(false);
        setIsPeopleOpen(false);
        setIsMenuOpen(true);
    };

    const switchToDevMode = () => {
        setIsMenuOpen(false);
        setIsPeopleOpen(false);
        setIsSettingsPanelOpen(false);
        setIsBookmarksPanelOpen(false);
        setIsVenueMapPanelOpen(false);
        setMode('dev');
    };

    const openLeaveDialog = (event: React.MouseEvent<HTMLButtonElement>) => {
        event.stopPropagation();
        setIsLeaveDialogOpen(true);
    };

    const immersiveMediaOpen =
        ctrl.videoPlayerOpen
        || ctrl.videobookOpen
        || ctrl.avatarChatOpen
        || spatialSound.isOpen
        || video360.isOpen;
    const inWalkOrOverview =
        (env.currentCamera === 'first_person' || env.currentCamera === 'bird_eye')
        && !env.activeFixedCamera;
    const secondaryPanelOpen =
        isPeopleOpen || isSettingsPanelOpen || isBookmarksPanelOpen || isVenueMapPanelOpen;
    /** Chrome button. The main menu renders its own copy so it stays inside that dialog. */
    const showLeaveChrome =
        !isMenuOpen
        && !hideFloatingChrome
        && !secondaryPanelOpen
        && !immersiveMediaOpen
        && inWalkOrOverview;

    const viewToggleAccessibleName =
        env.currentCamera === 'bird_eye'
            ? t('common.labelInName', {
                  visible: t('controls.explore'),
                  name: t('controls.enterExploreView'),
              })
            : t('common.labelInName', {
                  visible: t('controls.viewToggleOverview'),
                  name: t('controls.enterOverview'),
              });

    return (
        <div className={`cu-controls${appUI.streamNavOverlayActive ? ' cu-controls--seat-route-embed' : ''}`}>
            {showLeaveChrome && <LeaveAccessCityButton onClick={openLeaveDialog} />}
            {/* Persistent chrome only — modals/panels stay outside this landmark nav */}
            {!hideFloatingChrome && !isPeopleOpen && (
                <nav className="cu-controls-chrome-nav" aria-label={t('controls.appChromeNav')}>
                    <button
                        className={`cu-hamburger ${isMenuOpen ? 'open' : ''}`}
                        onClick={toggleMenu}
                        title={t('controls.openControls')}
                        aria-label={t('controls.openControls')}
                        type="button"
                        aria-expanded={isMenuOpen}
                        aria-controls="cu-controls-menu-dialog"
                    >
                        <SettingsMenuListIcon />
                    </button>
                    <button
                        type="button"
                        className={`cu-icon-btn ${isPeopleOpen ? 'active' : ''}`}
                        onClick={togglePeople}
                        title={t('controls.peopleGroups')}
                        aria-label={t('controls.peopleGroups')}
                        aria-expanded={isPeopleOpen}
                        aria-pressed={isPeopleOpen}
                    >
                        <MainViewQuickSettingsIcon className="cu-icon-btn-svg" />
                    </button>
                    <button
                        type="button"
                        className={
                            env.currentCamera === 'bird_eye'
                                ? 'cu-view-toggle-btn cu-view-toggle-btn--explore'
                                : 'cu-view-toggle-btn'
                        }
                        onClick={handleViewToggle}
                        title={viewToggleAccessibleName}
                        aria-label={viewToggleAccessibleName}
                        aria-pressed={env.currentCamera !== 'bird_eye'}
                    >
                        {env.currentCamera === 'bird_eye' ? (
                            <ViewToggleExploreIcon />
                        ) : (
                            <MainViewOverviewIcon className="cu-view-toggle-icon cu-view-toggle-icon--overview" />
                        )}
                        <span
                            ref={viewToggleLabelRef}
                            className="cu-view-toggle-label"
                            style={{ fontSize: `${viewToggleLabelFontSize}px` }}
                            aria-hidden="true"
                        >
                            {viewToggleLabelText}
                        </span>
                    </button>
                </nav>
            )}

            {!hideFloatingChrome && isPeopleOpen && (
                <PeoplePanel
                    onClose={() => setIsPeopleOpen(false)}
                    overviewTimeOnly={env.currentCamera === 'bird_eye'}
                />
            )}

            {isMenuOpen && !hideCuChrome && (
                <ControlsMenu
                    onClose={closeMenu}
                    onOpenBookmarks={openBookmarksPanel}
                    onOpenVenueMap={openVenueMapPanel}
                    onOpenSettings={openSettingsPanel}
                    onRequestLeave={openLeaveDialog}
                    leaveDialogOpen={isLeaveDialogOpen}
                    showLeaveButton={!immersiveMediaOpen && inWalkOrOverview}
                />
            )}

            {isBookmarksPanelOpen && !hideFloatingChrome && (
                <BookmarksPanel
                    onClose={closeBookmarksPanel}
                    onBackToMenu={closeBookmarksAndOpenControlsMenu}
                    showCreateBookmarkButton={ctrl.cuCreateBookmarkButtonEnabled}
                />
            )}

            {isSettingsPanelOpen && !hideFloatingChrome && (
                <SettingsPanel
                    onClose={closeSettingsPanel}
                    onBackToMenu={closeSettingsAndOpenControlsMenu}
                    onSwitchToDevMode={switchToDevMode}
                />
            )}

            {isVenueMapPanelOpen && !hideFloatingChrome && (
                <VenueMapPanel
                    onClose={closeVenueMapPanel}
                    onBackToMenu={closeVenueMapAndOpenControlsMenu}
                    showSensoryTimePeriod={ctrl.cuSensoryTimePeriodEnabled}
                />
            )}

            <LeaveAccessCityDialog
                open={isLeaveDialogOpen}
                onStay={() => setIsLeaveDialogOpen(false)}
            />
        </div>
    );
};

export default CUControls;
export type { CUControlsSearchChipIntent } from './types';
