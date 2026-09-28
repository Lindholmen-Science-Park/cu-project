/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */
import React, { useEffect, useMemo, useRef, useCallback, useState } from 'react';
import type { AppMode } from '../../context/AppModeContext';
import { useTranslation } from 'react-i18next';

import { AppStreamConnected } from './AppStream';
import './DarkMode.css';
import type { AppProps } from './connection/types';
import { registerViewTransitionBegin, useViewTransitionController } from './viewTransition';
import { BootLoadingOverlay } from './components/loading';
import PlacementButtons from './components/PlacementButtons';
import SkipToMainLink from './components/SkipToMainLink';

import { aiLanguageFor } from '../../services/aiLanguage';
import { parseAiChatActions } from '../../services/aiChatActions';
import {
    i18nCodeForAiLang,
    parseLanguageSwitchPayload,
    settingsLanguageIdForAiLang,
} from '../../services/applyCuLanguageChange';
import { useCustomEventHandler } from './hooks/useCustomEventHandler';
import { useCmsEventSelectionRestore } from './hooks/useCmsEventSelectionRestore';
import { useShowDisabledCmsEvents } from '../../services/devPrefs/showDisabledCmsEvents';
import { useEnvironmentalSoundEngine } from './hooks/useEnvironmentalSoundEngine';
import { useReleaseFocusOnStreamSurface } from './hooks/useReleaseFocusOnStreamSurface';
import {
    StreamProvider, useStream,
    EnvironmentProvider, useEnvironment,
    NavigationProvider, useNavigation,
    ControlProvider, useControl,
    ChatProvider, useChat,
    AppUIProvider, useAppUI,
    CuUiPrefsProvider,
    SpatialSoundProvider,
    Video360Provider,
    VideoBookSettingsProvider,
    StreamShellProvider,
    useStreamShell,
} from './contexts';
import { useAppMode } from '../../context/AppModeContext';

import SharedWidgetLayer from './SharedWidgetLayer';
import SharedOverlayLayer from './SharedOverlayLayer';
import DevViewLayer from './DevViewLayer';
import CuViewLayer from './CuViewLayer';
import { NavTourProvider } from '../cu/overlays/onboarding/navTour/NavTourContext';
import { BookmarkSaveProvider } from '../cu/bookmarks/BookmarkSaveContext';
import GlobeViewOverlay from './overlays/globeView/GlobeViewOverlay';
import { peekGeoFromUrl, stripGeoQueryParamsFromWindowUrl, parseExploreGeoBridgePayload } from './geoTeleport';
import { applyWorldFromBundle } from '../../services/settingsBundle';
import {
    readStoredCameraHeightM,
} from '../../services/userPrefs/userPrefsStorage';
import {
    markCameraHeightWorldSyncApplied,
    resetCameraHeightWorldSyncDeferral,
} from '../../services/userPrefs/cameraHeightWorldSync';
import SpectatorJoinGate from './components/SpectatorJoinGate';
import ViewerSlotOccupiedGate from './components/ViewerSlotOccupiedGate';
import VisualViewportCssVars from './components/VisualViewportCssVars';
import {
    claimViewerSlot,
    releaseViewerSlot,
    startViewerSlotHeartbeat,
    stopViewerSlotHeartbeat,
} from './viewerSlotLease';
import './StreamOnlyWindow.css';
/**
 * Outer shell: spectator join gate + provider stack entry.
 */
const StreamOnlyWindow: React.FC<AppProps> = (props) => {
    const isViewer = props.isViewer ?? false;
    return (
        <StreamShellProvider isViewer={isViewer}>
            <StreamOnlyWindowBody appProps={props} />
        </StreamShellProvider>
    );
};

const StreamOnlyWindowBody: React.FC<{ appProps: AppProps }> = ({ appProps }) => {
    const { t } = useTranslation();
    const isViewer = appProps.isViewer ?? false;
    const { viewerJoined, setViewerJoined } = useStreamShell();
    const [viewerSlot, setViewerSlot] = useState<'checking' | 'ok' | 'blocked'>('checking');
    const [slotAttempt, setSlotAttempt] = useState(0);

    useEffect(() => {
        let cancelled = false;

        (async () => {
            const result = await claimViewerSlot();
            if (cancelled) {
                if (result === 'held') {
                    void releaseViewerSlot();
                }
                return;
            }
            if (result === 'occupied') {
                setViewerSlot('blocked');
                return;
            }
            // 'held' or 'unavailable' (no supervisor API — local/dev) → proceed
            if (result === 'held') {
                startViewerSlotHeartbeat();
            }
            setViewerSlot('ok');
        })();

        return () => {
            cancelled = true;
            stopViewerSlotHeartbeat();
            void releaseViewerSlot();
        };
    }, [slotAttempt]);

    if (viewerSlot === 'checking') {
        return (
            <>
                <VisualViewportCssVars />
                <div
                    className="spectator-join-gate"
                    role="status"
                    aria-live="polite"
                    aria-busy="true"
                >
                    <div className="spectator-join-gate__title">{t('streaming.connecting')}</div>
                </div>
            </>
        );
    }

    if (viewerSlot === 'blocked') {
        return (
            <>
                <VisualViewportCssVars />
                <ViewerSlotOccupiedGate
                    onRetry={() => {
                        setViewerSlot('checking');
                        setSlotAttempt((n) => n + 1);
                    }}
                />
            </>
        );
    }

    if (isViewer && !viewerJoined) {
        return (
            <>
                <VisualViewportCssVars />
                <SpectatorJoinGate onJoin={() => setViewerJoined(true)} />
            </>
        );
    }

    return (
        <StreamProvider userId={appProps.userId} onStreamFailed={appProps.onStreamFailed} isViewer={isViewer}>
        <EnvironmentProvider>
        <NavigationProvider>
        <ControlProvider>
        <SpatialSoundProvider>
        <Video360Provider>
        <VideoBookSettingsProvider>
        <ChatProvider>
        <CuUiPrefsProvider>
        <AppUIProvider isViewer={isViewer}>
        <NavTourProvider>
        <BookmarkSaveProvider>
            <StreamOnlyWindowInner appProps={appProps} />
        </BookmarkSaveProvider>
        </NavTourProvider>
        </AppUIProvider>
        </CuUiPrefsProvider>
        </ChatProvider>
        </VideoBookSettingsProvider>
        </Video360Provider>
        </SpatialSoundProvider>
        </ControlProvider>
        </NavigationProvider>
        </EnvironmentProvider>
        </StreamProvider>
    );
};

/**
 * Inner component: all contexts are available here.
 * This is where the event handler wiring and rendering happens.
 */
const StreamOnlyWindowInner: React.FC<{ appProps: AppProps }> = ({ appProps }) => {
    const { t, i18n } = useTranslation();
    const { mode: appMode } = useAppMode();
    const appModeRef = useRef<AppMode>(appMode);
    appModeRef.current = appMode;

    const stream = useStream();
    const env = useEnvironment();
    const nav = useNavigation();
    const ctrl = useControl();
    const chat = useChat();
    const appUI = useAppUI();

    const viewTransitionCtrl = useViewTransitionController();

    useEnvironmentalSoundEngine();
    useReleaseFocusOnStreamSurface(stream.streamReady);

    const [showDisabledCmsEvents] = useShowDisabledCmsEvents();

    useCmsEventSelectionRestore({
        streamReady: stream.streamReady,
        isViewer: appProps.isViewer,
        deferUntilShareImportResolved:
            appUI.settingsImportBundle != null || appUI.settingsImportResolving,
        cmsCatalogSynced: ctrl.cmsCatalogSynced,
        cmsEvents: ctrl.cmsEvents,
        selectedCmsEventId: ctrl.selectedCmsEventId,
        showDisabledCmsEvents,
    });

    useEffect(() => {
        if (!stream.streamReady) {
            ctrl.setCmsCatalogSynced(false);
        }
    }, [stream.streamReady, ctrl.setCmsCatalogSynced]);

    useEffect(() => {
        registerViewTransitionBegin(viewTransitionCtrl.begin);
        return () => registerViewTransitionBegin(null);
    }, [viewTransitionCtrl.begin]);

    // Deep link: explicit ?geo=… or both ?lat= and ?lon= — once per page load, never without those keys.
    const geoFromUrlConsumedRef = useRef(false);
    useEffect(() => {
        if (geoFromUrlConsumedRef.current) return;
        if (!stream.streamReady || stream.sceneLoading || appProps.isViewer) return;

        let u: URL;
        try {
            u = new URL(window.location.href);
        } catch {
            return;
        }
        const geoRaw = u.searchParams.get('geo');
        const hasGeoParam = geoRaw != null && String(geoRaw).trim() !== '';
        const latQ = u.searchParams.get('lat');
        const lonQ = u.searchParams.get('lon');
        const hasLatLonPair =
            latQ != null &&
            lonQ != null &&
            String(latQ).trim() !== '' &&
            String(lonQ).trim() !== '';
        if (!hasGeoParam && !hasLatLonPair) return;

        const coords = peekGeoFromUrl(window.location.href);
        if (!coords) return;

        console.log('[geoTeleport] deep link parsed from URL → will spawn', {
            href: window.location.href,
            coords,
        });

        geoFromUrlConsumedRef.current = true;
        stripGeoQueryParamsFromWindowUrl();
        nav.handleGeoTeleport(coords.lat, coords.lon, coords.height);
    }, [stream.streamReady, stream.sceneLoading, appProps.isViewer, nav.handleGeoTeleport]);

    const worldApplyHandlers = useMemo(
        () => ({
            applyTimeOfDay: env.applyTimeOfDay,
            handleCameraHeightChange: env.handleCameraHeightChange,
            handleNavmeshModeChange: nav.handleNavmeshModeChange,
            handlePeopleToggle: ctrl.handlePeopleToggle,
            peopleVisible: ctrl.peopleVisible,
        }),
        [
            env.applyTimeOfDay,
            env.handleCameraHeightChange,
            nav.handleNavmeshModeChange,
            ctrl.handlePeopleToggle,
            ctrl.peopleVisible,
        ],
    );

    // Apply imported world settings once Kit stream is ready (accept path only).
    useEffect(() => {
        if (!stream.streamReady || stream.sceneLoading || appProps.isViewer) return;
        const world = appUI.pendingWorldAfterImport;
        if (!world) return;
        applyWorldFromBundle(world, worldApplyHandlers);
        appUI.clearPendingWorldAfterImport();
    }, [
        stream.streamReady,
        stream.sceneLoading,
        appProps.isViewer,
        appUI.pendingWorldAfterImport,
        appUI.clearPendingWorldAfterImport,
        worldApplyHandlers,
    ]);

    // Re-apply stored camera height when Kit connects (fresh load or reconnect).
    useEffect(() => {
        if (!stream.streamReady) {
            resetCameraHeightWorldSyncDeferral();
            return;
        }
        if (stream.sceneLoading || appProps.isViewer) return;
        if (appUI.pendingWorldAfterImport) return;

        const stored = readStoredCameraHeightM();
        env.handleCameraHeightChange(stored);
        markCameraHeightWorldSyncApplied();
    }, [
        stream.streamReady,
        stream.sceneLoading,
        appProps.isViewer,
        appUI.pendingWorldAfterImport,
        env.handleCameraHeightChange,
    ]);

    // Chrome extension (web-plugin): content script → window.postMessage → same path as manual geo teleport.
    const streamReadyGeoBridgeRef = useRef(stream.streamReady);
    const sceneLoadingGeoBridgeRef = useRef(stream.sceneLoading);
    const isViewerGeoBridgeRef = useRef(appProps.isViewer);
    const handleGeoTeleportBridgeRef = useRef(nav.handleGeoTeleport);
    streamReadyGeoBridgeRef.current = stream.streamReady;
    sceneLoadingGeoBridgeRef.current = stream.sceneLoading;
    isViewerGeoBridgeRef.current = appProps.isViewer;
    handleGeoTeleportBridgeRef.current = nav.handleGeoTeleport;

    useEffect(() => {
        const onWindowMessage = (ev: MessageEvent) => {
            if (ev.source !== window) return;
            const coords = parseExploreGeoBridgePayload(ev.data);
            if (!coords) return;
            if (!streamReadyGeoBridgeRef.current || sceneLoadingGeoBridgeRef.current || isViewerGeoBridgeRef.current) {
                console.warn('[geoTeleport] bridge postMessage ignored (not ready, scene loading, or viewer mode)', {
                    streamReady: streamReadyGeoBridgeRef.current,
                    sceneLoading: sceneLoadingGeoBridgeRef.current,
                    isViewer: isViewerGeoBridgeRef.current,
                });
                return;
            }
            console.log('[geoTeleport] chrome bridge postMessage → spawn', coords);
            handleGeoTeleportBridgeRef.current(coords.lat, coords.lon, coords.height);
        };
        window.addEventListener('message', onWindowMessage);
        return () => window.removeEventListener('message', onWindowMessage);
    }, []);

    // Video focus for WASD / fly mode (Kit carb.input only sees keys while #remote-video is focused)
    useEffect(() => {
        if (!stream.streamReady || (ctrl.controlMode !== 'wasd' && !nav.playerFlyMode)) return;
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;
        video.tabIndex = 0;
        video.focus();
        const refocus = (e: FocusEvent) => {
            // Tab/Shift+Tab sets relatedTarget to the next focusable — never steal focus back to the stream.
            if (e.relatedTarget) return;
            requestAnimationFrame(() => video.focus());
        };
        video.addEventListener('blur', refocus);
        return () => video.removeEventListener('blur', refocus);
    }, [stream.streamReady, ctrl.controlMode, nav.playerFlyMode]);

    // Kit → React event handler bridge
    const events = useCustomEventHandler({
        appModeRef,
        setNavmeshActive: nav.setNavmeshActive,
        setShortcutsActive: nav.setShortcutsActive,
        setActiveSpotRouteId: nav.setActiveSpotRouteId,
        setMovingToSpotId: nav.setMovingToSpotId,
        setPlayerAutoMoveActive: nav.setPlayerAutoMoveActive,
        setOsmRouteOverlayAttached: nav.setOsmRouteOverlayAttached,
        setRouteMeasureByRouteId: nav.setRouteMeasureByRouteId,
        setRouteReadyByRouteId: nav.setRouteReadyByRouteId,
        markRouteCalculating: nav.markRouteCalculating,
        markRouteReady: nav.markRouteReady,
        setRouteError: nav.setRouteError,
        clearRouteError: nav.clearRouteError,
        setActiveSeatRouteId: nav.setActiveSeatRouteId,
        setSeatRouteCalculating: nav.setSeatRouteCalculating,
        setMovingToSeatId: nav.setMovingToSeatId,
        lastSeatPositionRef: nav.lastSeatPositionRef,
        closeSeatPanel: appUI.closeSeatPanel,
        seatRouteFromSeatRef: nav.seatRouteFromSeatRef,
        clearSeatRouteSwapState: nav.clearSeatRouteSwapState,
        setSeatingLayout: nav.setSeatingLayout,
        setAvailableSeatingLayouts: nav.setAvailableSeatingLayouts,
        setSeatedCrowdLayout: nav.setSeatedCrowdLayout,
        setAvailableSeatedCrowdLayouts: nav.setAvailableSeatedCrowdLayouts,
        setCameraDataVizMode: env.setCameraDataVizMode,
        vizModeSwitchInFlightRef: env.vizModeSwitchInFlightRef,
        setCameraDataPlayback: env.setCameraDataPlayback,
        setCameraDataTimelineMeta: env.setCameraDataTimelineMeta,
        setCameraDataTrackerActive: env.setCameraDataTrackerActive,
        setCameraDataStats: env.setCameraDataStats,
        setPeopleVisible: ctrl.setPeopleVisible,
        setLightCullingEnabled: ctrl.setLightCullingEnabled,
        setCesiumIonEnabled: ctrl.setCesiumIonEnabled,
        setCesiumIonTokenAvailable: ctrl.setCesiumIonTokenAvailable,
        setActiveFixedCamera: env.setActiveFixedCamera,
        setPlacedCameras: env.setPlacedCameras,
        setPlacedCameraPosition: env.setPlacedCameraPosition,
        setUiInteractionBoxes: ctrl.setUiInteractionBoxes,
        setInteractionPointDefs: nav.setInteractionPointDefs,
        setPeopleAgentsActive: ctrl.setPeopleAgentsActive,
        setPeopleAgentsSimulate: ctrl.setPeopleAgentsSimulate,
        setPeopleAgentsLastReply: ctrl.setPeopleAgentsLastReply,
        setPeopleAgentsAgents: ctrl.setPeopleAgentsAgents,
        setPeopleAgentsTargets: ctrl.setPeopleAgentsTargets,
        setPeopleAgentsBubbles: ctrl.setPeopleAgentsBubbles,
        setMaintenanceBotsActive: ctrl.setMaintenanceBotsActive,
        setCameraDepthStatus: env.setCameraDepthStatus,
        setCameraDepthPointCount: env.setCameraDepthPointCount,
        setCameraDepthObstacleCount: env.setCameraDepthObstacleCount,
        setCameraDepthPointsVisible: env.setCameraDepthPointsVisible,
        setCameraDepthAreasVisible: env.setCameraDepthAreasVisible,
        setNavmeshBaking: nav.setNavmeshBaking,
        setNavmeshMode: nav.setNavmeshMode,
        setCameraDataCalcActive: env.setCameraDataCalcActive,
        setCameraDataCalcBaking: env.setCameraDataCalcBaking,
        setSoundDataCalcActive: env.setSoundDataCalcActive,
        setSoundDataCalcBaking: env.setSoundDataCalcBaking,
        setRestroomResults: nav.setRestroomResults,
        restroomResultsRef: nav.restroomResultsRef,
        setRestroomPoiListLoading: nav.setRestroomPoiListLoading,
        setActivePoiRouteId: nav.setActivePoiRouteId,
        activePoiRouteIdRef: nav.activePoiRouteIdRef,
        setMovingToPoiId: nav.setMovingToPoiId,
        lastPoiPrimPathRef: nav.lastPoiPrimPathRef,
        lastPoiDisplayNameRef: nav.lastPoiDisplayNameRef,
        mapMarkerDirectionsPreviewRef: nav.mapMarkerDirectionsPreviewRef,
        lastPoiEndPosRef: nav.lastPoiEndPosRef,
        setRestroomWidgetOpen: nav.setRestroomWidgetOpen,
        setQuietZoneResults: nav.setQuietZoneResults,
        setQuietZonePoiListLoading: nav.setQuietZonePoiListLoading,
        quietZoneResultsRef: nav.quietZoneResultsRef,
        setActiveQuietZoneRouteId: nav.setActiveQuietZoneRouteId,
        activeQuietZoneRouteIdRef: nav.activeQuietZoneRouteIdRef,
        setMovingToQuietZoneId: nav.setMovingToQuietZoneId,
        lastQuietZonePrimPathRef: nav.lastQuietZonePrimPathRef,
        lastQuietZoneDisplayNameRef: nav.lastQuietZoneDisplayNameRef,
        setQuietZoneWidgetOpen: nav.setQuietZoneWidgetOpen,
        setQuietZoneTrackingScreen: nav.setQuietZoneTrackingScreen,
        setRestroomTrackingScreen: nav.setRestroomTrackingScreen,
        setTriggerZoneNotification: ctrl.setTriggerZoneNotification,
        triggerZoneTimerRef: ctrl.triggerZoneTimerRef,
        sceneLoadingRef: stream.sceneLoadingRef,
        navigationSpotsRef: nav.navigationSpotsRef,
        setOsmRouteInfo: nav.setOsmRouteInfo,
        applyExternalWayfindResult: nav.applyExternalWayfindResult,
        setVideoPlayerOpen: ctrl.setVideoPlayerOpen,
        setVideoPlayerConfig: ctrl.setVideoPlayerConfig,
        dispatchInteractionAction: chat.interactionActions.dispatch,
        setViewportCaptureStatus: appUI.setViewportCaptureStatus,
        setTransitLiveOverlayStatus: ctrl.setTransitLiveOverlayStatus,
        setStadiumLodLight: ctrl.setStadiumLodLight,
        setCurrentCamera: env.setCurrentCamera,
        setSeatArrivalCelebrationVisible: appUI.setSeatArrivalCelebrationVisible,
        seatArrivalCelebrationTimerRef: appUI.seatArrivalCelebrationTimerRef,
        setSeatArrivalLabel: appUI.setSeatArrivalLabel,
        setPoiArrivalVisible: appUI.setPoiArrivalVisible,
        poiArrivalVisibleRef: appUI.poiArrivalVisibleRef,
        poiArrivalTimerRef: appUI.poiArrivalTimerRef,
        setPoiArrivalLabel: appUI.setPoiArrivalLabel,
        setUsdEditPhase: ctrl.setUsdEditPhase,
        setNextClickSelectsVertex: ctrl.setNextClickSelectsVertex,
        setNextClickSelectsPrim: ctrl.setNextClickSelectsPrim,
        setSelectedVertexInfo: ctrl.setSelectedVertexInfo,
        setEditingMeshPath: ctrl.setEditingMeshPath,
        setEditingVertexCount: ctrl.setEditingVertexCount,
        setTransformInfo: ctrl.setTransformInfo,
        setUsdEditSaveStatus: ctrl.setUsdEditSaveStatus,
        setSublayerList: ctrl.setSublayerList,
        setMarkerPlacementArmed: ctrl.setMarkerPlacementArmed,
        setSelectedMarkerInfo: ctrl.setSelectedMarkerInfo,
        setCopyLocationCoordinatesPlacementArmed: ctrl.setCopyLocationCoordinatesPlacementArmed,
        setCopyLocationCoordinatesProbe: ctrl.setCopyLocationCoordinatesProbe,
        setCopyLocationCoordinatesStatus: ctrl.setCopyLocationCoordinatesStatus,
        measureModeRef: ctrl.measureModeRef,
        measurePoint1Ref: ctrl.measurePoint1Ref,
        setMeasureMode: ctrl.setMeasureMode,
        setMeasurePoint1: ctrl.setMeasurePoint1,
        setMeasurePoint2: ctrl.setMeasurePoint2,
        setMeasureResult: ctrl.setMeasureResult,
        setAvailableScenes: appUI.setAvailableScenes,
        setNearestNpc: ctrl.setNearestNpc,
        setNearestIcon: ctrl.setNearestIcon,
        // World state sync setters
        setWeather: env.setWeather,
        setSeason: env.setSeason,
        setTimeOfDayMinutes: env.setTimeOfDayMinutes,
        setCameraHeight: env.setCameraHeight,
        setFogIntensity: env.setFogIntensity,
        setTimeOfDay: env.setTimeOfDay,
        setDayOfYear: env.setDayOfYear,
        setCloudCoverage: env.setCloudCoverage,
        setCumulusEnabled: env.setCumulusEnabled,
        setWeatherPreset: env.setWeatherPreset,
        setCurrentPhysics: env.setCurrentPhysics,
        setMovementSpeed: env.setMovementSpeed,
        setFirstPersonLocation: env.setFirstPersonLocation,
        setBirdEyeRoutePoints: ctrl.setBirdEyeRoutePoints,
        openMapMarkerSheet: nav.openMapMarkerSheet,
        setMediaContentTheme: ctrl.setMediaContentTheme,
        setCmsEvents: ctrl.setCmsEvents,
        setCmsCatalogSynced: ctrl.setCmsCatalogSynced,
        setSelectedCmsEventId: ctrl.setSelectedCmsEventId,
        setAccessibilityDiffVisible: nav.setAccessibilityDiffVisible,
        setNavmeshDebugOverlayVisible: nav.setNavmeshDebugOverlayVisible,
        setColliderDebugOverlayVisible: nav.setColliderDebugOverlayVisible,
        setPlayerFlyMode: nav.setPlayerFlyMode,
        setNavmeshEdgeGuardianVisible: nav.setNavmeshEdgeGuardianVisible,
        setArenaRingsOverlayVisible: nav.setArenaRingsOverlayVisible,
        setNavigationGraphOverlayVisible: nav.setNavigationGraphOverlayVisible,
        applyNodePlannerState: nav.applyPlannerStateFromKit,
    });

    const combinedHandleCustomEvent = useMemo(
        () => events.createCombinedHandler(stream.processSceneEvent),
        [events, stream.processSceneEvent],
    );

    const handleGlobeExit = useCallback((targetView: import('./types').CameraType) => {
        env.handleCameraChange(targetView);
    }, [env]);

    // AI agent event handler
    const avatarAgentHandlerRegistered = useRef(false);
    useEffect(() => {
        if (avatarAgentHandlerRegistered.current) return;
        avatarAgentHandlerRegistered.current = true;

        const handler = (evt: any) => {
            if (!evt?.event_type) return;
            const p = evt.payload || evt;
            const avatarId = p.avatarId ?? p.avatar_id ?? 'default';

            if (evt.event_type === 'ai.agent.typing') {
                chat.setAvatarAgentTyping(true);
            } else if (evt.event_type === 'ai.agent.done') {
                chat.setAvatarAgentTyping(false);
            } else if (evt.event_type === 'ai.agent.response') {
                chat.setAvatarAgentTyping(false);
                if (p.actions != null) {
                    const text = String(p.text ?? '');
                    const lang = String(
                        p.language ?? p.responseLanguage ?? p.response_language ?? aiLanguageFor(i18n.language),
                    );
                    const chatActions = parseAiChatActions(p.actions);
                    if (text || chatActions.length > 0) {
                        chat.conversation.addMessage(avatarId, {
                            role: 'assistant',
                            text,
                            lang,
                            chatActions,
                        });
                    }
                    return;
                }
                const proposedAction = p.proposedAction ?? p.proposed_action;
                if (proposedAction === 'switch_language') {
                    const text = String(p.text ?? '');
                    const lang = String(
                        p.language ?? p.responseLanguage ?? p.response_language ?? aiLanguageFor(i18n.language),
                    );
                    const actionPayload = p.actionPayload ?? p.action_payload;
                    const switchPayload = parseLanguageSwitchPayload(actionPayload);
                    const toId = switchPayload
                        ? settingsLanguageIdForAiLang(switchPayload.to)
                        : undefined;
                    if (switchPayload && toId) {
                        const fromI18n = i18nCodeForAiLang(switchPayload.from, i18n.language);
                        chat.conversation.addMessage(avatarId, {
                            role: 'assistant',
                            text,
                            lang: fromI18n,
                            showLanguagePicker: true,
                            languageSwitchMode: 'confirm',
                            languageSwitchConfirmLang: fromI18n,
                            languageSwitchPendingId: toId,
                        });
                    } else {
                        chat.conversation.addMessage(avatarId, {
                            role: 'assistant',
                            text,
                            lang,
                            showLanguagePicker: true,
                            languageSwitchMode: 'picker',
                        });
                    }
                    return;
                }
                const text = p.text ?? '';
                if (text) {
                    // Prefer API reply language for TTS; fall back to request/UI mapping.
                    const lang = String(
                        p.language ?? p.responseLanguage ?? p.response_language ?? aiLanguageFor(i18n.language),
                    );
                    chat.conversation.addMessage(avatarId, { role: 'assistant', text, lang });
                }
            } else if (evt.event_type === 'ai.agent.error') {
                chat.setAvatarAgentTyping(false);
                // Backend may send an error string in the AI's reply language;
                // when it doesn't, we substitute a UI-localized message.
                const backendText = typeof p.text === 'string' ? p.text : '';
                const errText = backendText || t('streaming.genericError');
                const lang = backendText
                    ? String(p.language ?? aiLanguageFor(i18n.language))
                    : i18n.language;
                chat.conversation.addMessage(avatarId, { role: 'assistant', text: errText, isError: true, lang });
            }
        };
        combinedHandleCustomEvent(handler);
    }, [combinedHandleCustomEvent, chat, t, i18n]);

    useEffect(() => {
        if (stream.loadingPhase.phase === 'ready') env.setActiveFixedCamera(null);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [stream.loadingPhase.phase]);

    useEffect(() => {
        return () => { env.cleanupDebounces(); ctrl.cleanupTimers(); };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    return (
        <div className="stream-only-window">
            <VisualViewportCssVars />
            <SkipToMainLink />

            <BootLoadingOverlay />

            <PlacementButtons />

            <main
                id="main-content"
                aria-label={t('app.mainLandmark')}
                tabIndex={-1}
                className="stream-only-window__main"
            ><div
                id="streamonly-wrapper"
                className={`stream-only-wrapper ${stream.streamReady ? 'stream-only-wrapper--visible' : 'stream-only-wrapper--hidden'}`}
            >
                <span
                    id="main-viewer-focus-start"
                    tabIndex={-1}
                    className="sr-only"
                >
                    {t('app.mainLandmark')}
                </span>

                <SharedWidgetLayer />

                <SharedOverlayLayer
                    viewTransitionOverlay={!appUI.seatArrivalCelebrationVisible && !appUI.poiArrivalVisible && stream.streamReady ? viewTransitionCtrl.overlay : null}
                />

                {!appUI.seatArrivalCelebrationVisible && !appUI.poiArrivalVisible && !appUI.onboardingVisible && appMode === 'dev' && !ctrl.avatarChatOpen && env.currentCamera !== 'space' && (
                    <DevViewLayer />
                )}

                <AppStreamConnected
                    key={stream.appStreamKey}
                    appProps={appProps}
                    handleCustomEvent={combinedHandleCustomEvent}
                />

                {appMode === 'cu' && <CuViewLayer />}
            </div></main>

            {env.currentCamera === 'space' && (
                <GlobeViewOverlay onExitToView={handleGlobeExit} ionEnabled={ctrl.cesiumIonEnabled} />
            )}

            {appUI.isViewer && stream.streamReady && (
                <div className="viewer-badge">{t('streaming.viewOnly')}</div>
            )}
        </div>
    );
};

export default StreamOnlyWindow;
