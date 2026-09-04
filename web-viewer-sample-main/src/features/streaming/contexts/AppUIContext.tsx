import React, { createContext, useContext, useState, useCallback, useRef, useEffect, useLayoutEffect, useMemo, useSyncExternalStore } from 'react';
import { useNavigation } from './NavigationContext';
import { useStream } from './StreamContext';
import { useEnvironment } from './EnvironmentContext';
import { sendMessage } from '../messaging';
import {
    getDirectionsLoadingSnapshot,
    subscribeDirectionsLoading,
} from '../components/loading/directionsLoaderVisibility';
import type { SettingsBundleV1, SettingsBundleWorldV1 } from '../../../services/settingsBundle';
import {
    getShareIdFromUrl,
    fetchAnonymousShare,
    stripShareParamFromWindowUrl,
    removeLinkOnlyBookmarks,
    snapshotBookmarkIds,
} from '../../../services/settingsBundle';
import { useCuUiPrefs } from './CuUiPrefsContext';
import { useControl } from './ControlContext';
import { readUserPrefs } from '../../../services/userPrefs/userPrefsStorage';
import { closeCuControlsMenu } from '../../cu/controls/cuControlsEvents';
import { NAV_TOUR_MEET_SPAWN } from '../../cu/overlays/onboarding/navTour/navTourConstants';
import { scheduleFaceTowardSaga } from '../../cu/overlays/onboarding/navTour/navTourUtils';
import i18n from '../../../i18n';
import { beginViewTransition, subscribeViewTransitionKitReady } from '../viewTransition';
import {
    clampTouchLookZoneSpeed,
    TOUCH_LOOK_ZONE_SPEED_DEFAULTS,
} from '../touchLookZoneSpeed';

function resolveInitialOnboarding(isViewer: boolean): { showPhase1: boolean; showPhase2: boolean } {
    if (isViewer) return { showPhase1: false, showPhase2: false };
    const prefs = readUserPrefs();
    if (prefs.onboardingCompleted) return { showPhase1: false, showPhase2: false };
    if (prefs.languageEverConfirmed) return { showPhase1: false, showPhase2: true };
    return { showPhase1: true, showPhase2: false };
}

/** Slider baseline (1.0× = tuned default bird-eye pan/rotate feel). */
export const BIRD_EYE_MAP_SPEED_DISPLAY_DEFAULT = 1.0;

/** Dev/runtime tune sent to Kit (1.0 = product default baked in mover / ROTATE_DEG_PER_PX). */
export function birdEyeMapSpeedDisplayToApplied(displayMultiplier: number): number {
    return Math.max(0.1, Math.min(3.0, displayMultiplier));
}

/** Stable interaction id of the bird-eye arena map marker (see `engine.json`). */
const ARENA_MAP_MARKER_ID = 'map_marker_arena';

export interface AppUIContextType {
    isViewer: boolean;
    /** Phase 1: language card over purple backdrop. */
    onboardingVisible: boolean;
    /** Phase 2: navy CTAs + Saga bubble while user stands at spawn. */
    sagaWelcomeOnboardingVisible: boolean;
    /**
     * False while onboarding re-home runs (bird-eye → first-person LOD switch
     * + spawn teleport). Onboarding overlays stay hidden until this is true.
     */
    onboardingSpawnReady: boolean;
    handleOnboardingLanguageDone: () => void;
    dismissSagaWelcomeOnboarding: () => void;
    /** Non-null while the import-settings prompt is shown. */
    settingsImportBundle: SettingsBundleV1 | null;
    /** True while fetching an anonymous `?share=` snapshot from the API. */
    settingsImportResolving: boolean;
    acceptSettingsImport: () => void;
    declineSettingsImport: () => void;
    /** World slice to apply once the stream is ready (after user accepted import). */
    pendingWorldAfterImport: SettingsBundleWorldV1 | null;
    clearPendingWorldAfterImport: () => void;
    invertTouchLook: boolean;
    handleInvertTouchLookToggle: () => void;
    /**
     * Dev: first-person swipe look speed per screen band (top / mid / bottom).
     * Session `useState` only — not userPrefs, share, or world-state.
     */
    touchLookZoneSpeeds: { top: number; mid: number; bottom: number };
    handleTouchLookZoneSpeedChange: (band: 'top' | 'mid' | 'bottom', multiplier: number) => void;
    /** Dev: bird-eye drag-pan slider (1.0× = tuned default; Kit runtime multiplier). */
    birdEyePanSpeedMultiplier: number;
    /** Dev: bird-eye map rotation slider value (same mapping). */
    birdEyeRotateSpeedMultiplier: number;
    handleBirdEyePanSpeedChange: (multiplier: number) => void;
    handleBirdEyeRotateSpeedChange: (multiplier: number) => void;
    availableScenes: Array<{ id: string; label: string }>;
    setAvailableScenes: React.Dispatch<React.SetStateAction<Array<{ id: string; label: string }>>>;
    viewportCaptureStatus: 'idle' | 'capturing';
    setViewportCaptureStatus: React.Dispatch<React.SetStateAction<'idle' | 'capturing'>>;
    // Seat ceremony
    seatArrivalCelebrationVisible: boolean;
    setSeatArrivalCelebrationVisible: React.Dispatch<React.SetStateAction<boolean>>;
    seatArrivalCelebrationTimerRef: React.MutableRefObject<number | null>;
    seatArrivalLabel: string | null;
    setSeatArrivalLabel: React.Dispatch<React.SetStateAction<string | null>>;
    seatForceExpandSignal: number;
    setSeatForceExpandSignal: React.Dispatch<React.SetStateAction<number>>;
    seatPanelStickyOpen: boolean;
    setSeatPanelStickyOpen: React.Dispatch<React.SetStateAction<boolean>>;
    seatPanelDraft: { section: string; row: string; seat: string };
    setSeatPanelDraft: React.Dispatch<React.SetStateAction<{ section: string; row: string; seat: string }>>;
    seatStreamOverlayActive: boolean;
    restroomStreamOverlayActive: boolean;
    quietStreamOverlayActive: boolean;
    streamNavOverlayActive: boolean;
    seatRouteCuPortalEl: HTMLElement | null;
    closeSeatPanel: () => void;
    /**
     * Close Find my seat / toilet / quiet / map-marker / directions sheets.
     * Does not close ControlsMenu — hamburger / quick settings use this so
     * the menu they just opened stays up.
     */
    dismissOpenSheets: () => void;
    /**
     * Close open sheets and the ControlsMenu search chrome. Used by teleport
     * commit and by the CU Explore view toggle (bird-eye → first person).
     * Sheet X still returns to search.
     */
    dismissSearchFlowForTeleport: () => void;
    dismissArrivalCelebration: () => void;
    // POI arrival (restroom/quiet zone) — top bar without celebration image
    poiArrivalVisible: boolean;
    setPoiArrivalVisible: React.Dispatch<React.SetStateAction<boolean>>;
    poiArrivalVisibleRef: React.MutableRefObject<boolean>;
    poiArrivalTimerRef: React.MutableRefObject<number | null>;
    poiArrivalLabel: string | null;
    setPoiArrivalLabel: React.Dispatch<React.SetStateAction<string | null>>;
    dismissPoiArrival: () => void;
    handleSearchChipNavigate: (intent: 'seat' | 'restroom' | 'quiet') => void;
}

const AppUIContext = createContext<AppUIContextType | null>(null);

export function AppUIProvider({ isViewer, children }: {
    isViewer: boolean;
    children: React.ReactNode;
}) {
    const nav = useNavigation();
    const stream = useStream();
    const env = useEnvironment();
    const cuUiPrefs = useCuUiPrefs();
    const ctrl = useControl();
    const uiInteractionBoxesRef = useRef(ctrl.uiInteractionBoxes);
    uiInteractionBoxesRef.current = ctrl.uiInteractionBoxes;

    const initialOnboarding = resolveInitialOnboarding(isViewer);
    const [onboardingVisible, setOnboardingVisible] = useState(initialOnboarding.showPhase1);
    const [sagaWelcomeOnboardingVisible, setSagaWelcomeOnboardingVisible] = useState(
        initialOnboarding.showPhase2,
    );
    const [onboardingSpawnReady, setOnboardingSpawnReady] = useState(() => {
        if (isViewer) return true;
        return readUserPrefs().onboardingCompleted;
    });
    const [settingsImportBundle, setSettingsImportBundle] = useState<SettingsBundleV1 | null>(null);
    const [settingsImportResolving, setSettingsImportResolving] = useState(false);
    const [pendingWorldAfterImport, setPendingWorldAfterImport] = useState<SettingsBundleWorldV1 | null>(null);
    const settingsImportConsumedRef = useRef(false);
    /** Bookmark ids saved before a share link import dialog (decline removes link-only ids). */
    const bookmarkIdsBeforeImportRef = useRef<Set<string> | null>(null);
    /** Once per page load — re-home player when onboarding reruns after localStorage reset + refresh. */
    const onboardingSpawnTeleportDoneRef = useRef(false);
    const onboardingKitReadyUnsubRef = useRef<(() => void) | null>(null);
    useEffect(() => {
        if (isViewer || settingsImportConsumedRef.current) return;
        if (typeof window === 'undefined') return;

        const href = window.location.href;
        const shareId = getShareIdFromUrl(href);
        if (!shareId) return;

        settingsImportConsumedRef.current = true;
        bookmarkIdsBeforeImportRef.current = snapshotBookmarkIds();
        setSettingsImportResolving(true);

        void fetchAnonymousShare(shareId)
            .then((bundle) => {
                setSettingsImportResolving(false);
                if (bundle) {
                    setSettingsImportBundle(bundle);
                    return;
                }
                stripShareParamFromWindowUrl();
                cuUiPrefs.rehydrateFromStorage();
            })
            .catch(() => {
                setSettingsImportResolving(false);
                stripShareParamFromWindowUrl();
                cuUiPrefs.rehydrateFromStorage();
            });
    }, [isViewer, cuUiPrefs]);

    const clearPendingWorldAfterImport = useCallback(() => {
        setPendingWorldAfterImport(null);
    }, []);

    const syncOnboardingFromStoredPrefs = useCallback(() => {
        const prefs = readUserPrefs();
        if (prefs.onboardingCompleted) {
            setOnboardingVisible(false);
            setSagaWelcomeOnboardingVisible(false);
        } else if (prefs.languageEverConfirmed) {
            setOnboardingVisible(false);
            setSagaWelcomeOnboardingVisible(true);
        } else {
            setOnboardingVisible(true);
            setSagaWelcomeOnboardingVisible(false);
        }
    }, []);

    const acceptSettingsImport = useCallback(() => {
        setSettingsImportBundle((bundle) => {
            if (bundle) {
                cuUiPrefs.applyFromBundle(bundle);
                syncOnboardingFromStoredPrefs();
                if (bundle.world) {
                    setPendingWorldAfterImport(bundle.world);
                } else {
                    setPendingWorldAfterImport(null);
                }
            }
            return null;
        });
        bookmarkIdsBeforeImportRef.current = null;
        stripShareParamFromWindowUrl();
    }, [cuUiPrefs, syncOnboardingFromStoredPrefs]);

    const declineSettingsImport = useCallback(() => {
        const idsBefore = bookmarkIdsBeforeImportRef.current ?? snapshotBookmarkIds();
        setSettingsImportBundle((bundle) => {
            if (bundle) {
                removeLinkOnlyBookmarks(bundle, idsBefore);
            }
            return null;
        });
        bookmarkIdsBeforeImportRef.current = null;
        cuUiPrefs.rehydrateFromStorage();
        setPendingWorldAfterImport(null);
        stripShareParamFromWindowUrl();
    }, [cuUiPrefs]);

    const handleOnboardingLanguageDone = useCallback(() => {
        setOnboardingVisible(false);
        setSagaWelcomeOnboardingVisible(true);
        requestAnimationFrame(() => {
            const active = document.activeElement;
            if (active instanceof HTMLElement && active !== document.body) {
                active.blur();
            }
        });
    }, []);

    const dismissSagaWelcomeOnboarding = useCallback(() => {
        setSagaWelcomeOnboardingVisible(false);
        cuUiPrefs.markOnboardingCompleted();
    }, [cuUiPrefs]);

    useEffect(() => {
        if (!sagaWelcomeOnboardingVisible) return;
        try { sendMessage('npcProximityRefreshRequest', {}); } catch {}
        const retry = window.setTimeout(() => {
            try { sendMessage('npcProximityRefreshRequest', {}); } catch {}
        }, 500);
        return () => window.clearTimeout(retry);
    }, [sagaWelcomeOnboardingVisible]);

    useEffect(() => {
        if (isViewer || onboardingSpawnTeleportDoneRef.current) return;
        if (settingsImportBundle || settingsImportResolving) return;
        if (!stream.streamReady) return;

        const phase = stream.loadingPhase.phase;
        // First boot: `finalizing_world` (overlay still up). Web refresh while
        // Kit is already ready: `ready` + scene.loaded. CMS-off reconnect never
        // re-enters `finalizing_world` — that extra window only happens when
        // CMS bootstrap defers scene.loaded.
        if (phase !== 'finalizing_world' && phase !== 'ready') return;

        const prefs = readUserPrefs();
        if (prefs.onboardingCompleted) {
            setOnboardingSpawnReady(true);
            return;
        }

        onboardingSpawnTeleportDoneRef.current = true;

        const refreshProximity = () => {
            try { sendMessage('npcProximityRefreshRequest', {}); } catch {}
            window.setTimeout(() => {
                try { sendMessage('npcProximityRefreshRequest', {}); } catch {}
            }, 500);
        };

        const finishOnboardingSpawn = () => {
            scheduleFaceTowardSaga(() => uiInteractionBoxesRef.current);
            setOnboardingSpawnReady(true);
        };

        const teleportToOnboardingSpawn = () => {
            try {
                sendMessage('teleportToSpawnpoint', {
                    spawnpointName: NAV_TOUR_MEET_SPAWN,
                    viewType: 'firstPerson',
                });
            } catch {
                /* ignore */
            }
            refreshProximity();
        };

        // Web camera defaults to bird_eye until worldStateSync. During first-boot
        // finalize the Kit view is already first-person — do not fade/LOD-switch.
        const fromBirdEye = phase === 'ready' && env.currentCamera === 'bird_eye';

        if (fromBirdEye) {
            onboardingKitReadyUnsubRef.current?.();
            onboardingKitReadyUnsubRef.current = subscribeViewTransitionKitReady(() => {
                onboardingKitReadyUnsubRef.current?.();
                onboardingKitReadyUnsubRef.current = null;
                finishOnboardingSpawn();
            });

            beginViewTransition({
                target: 'firstPerson',
                message: i18n.t('streaming.switchingFirstPerson'),
                onFadeOutComplete: teleportToOnboardingSpawn,
            });
            return;
        }

        teleportToOnboardingSpawn();
        finishOnboardingSpawn();
    }, [
        isViewer,
        settingsImportBundle,
        settingsImportResolving,
        stream.streamReady,
        stream.loadingPhase.phase,
        env.currentCamera,
    ]);

    useEffect(() => () => {
        onboardingKitReadyUnsubRef.current?.();
        onboardingKitReadyUnsubRef.current = null;
    }, []);

    const [invertTouchLook, setInvertTouchLook] = useState(true);
    const handleInvertTouchLookToggle = useCallback(() => setInvertTouchLook(prev => !prev), []);

    const [touchLookZoneSpeeds, setTouchLookZoneSpeeds] = useState(TOUCH_LOOK_ZONE_SPEED_DEFAULTS);
    const handleTouchLookZoneSpeedChange = useCallback((
        band: 'top' | 'mid' | 'bottom',
        multiplier: number,
    ) => {
        const next = clampTouchLookZoneSpeed(multiplier);
        setTouchLookZoneSpeeds((prev) => ({ ...prev, [band]: next }));
    }, []);

    const [birdEyePanSpeedMultiplier, setBirdEyePanSpeedMultiplier] = useState(
        BIRD_EYE_MAP_SPEED_DISPLAY_DEFAULT,
    );
    const [birdEyeRotateSpeedMultiplier, setBirdEyeRotateSpeedMultiplier] = useState(
        BIRD_EYE_MAP_SPEED_DISPLAY_DEFAULT,
    );

    const sendBirdEyeMapSpeedTuning = useCallback((panDisplay: number, rotateDisplay: number) => {
        sendMessage('birdEyePanSpeedTune', {
            multiplier: birdEyeMapSpeedDisplayToApplied(panDisplay),
        });
        sendMessage('birdEyeYawSpeedTune', {
            multiplier: birdEyeMapSpeedDisplayToApplied(rotateDisplay),
        });
    }, []);

    const handleBirdEyePanSpeedChange = useCallback((displayMultiplier: number) => {
        const d = Math.max(0.1, Math.min(3.0, displayMultiplier));
        setBirdEyePanSpeedMultiplier(d);
        if (stream.streamReady) {
            sendMessage('birdEyePanSpeedTune', { multiplier: birdEyeMapSpeedDisplayToApplied(d) });
        }
    }, [stream.streamReady]);

    const handleBirdEyeRotateSpeedChange = useCallback((displayMultiplier: number) => {
        const d = Math.max(0.1, Math.min(3.0, displayMultiplier));
        setBirdEyeRotateSpeedMultiplier(d);
        if (stream.streamReady) {
            sendMessage('birdEyeYawSpeedTune', { multiplier: birdEyeMapSpeedDisplayToApplied(d) });
        }
    }, [stream.streamReady]);

    const prevStreamReadyRef = useRef(false);
    useEffect(() => {
        if (stream.streamReady && !prevStreamReadyRef.current) {
            setBirdEyePanSpeedMultiplier(BIRD_EYE_MAP_SPEED_DISPLAY_DEFAULT);
            setBirdEyeRotateSpeedMultiplier(BIRD_EYE_MAP_SPEED_DISPLAY_DEFAULT);
            sendBirdEyeMapSpeedTuning(
                BIRD_EYE_MAP_SPEED_DISPLAY_DEFAULT,
                BIRD_EYE_MAP_SPEED_DISPLAY_DEFAULT,
            );
        }
        prevStreamReadyRef.current = stream.streamReady;
    }, [stream.streamReady, sendBirdEyeMapSpeedTuning]);

    const [availableScenes, setAvailableScenes] = useState<{ id: string; label: string }[]>([]);
    const [viewportCaptureStatus, setViewportCaptureStatus] = useState<'idle' | 'capturing'>('idle');

    // Seat ceremony state
    const [seatArrivalCelebrationVisible, setSeatArrivalCelebrationVisible] = useState(false);
    const seatArrivalCelebrationTimerRef = useRef<number | null>(null);
    const [seatArrivalLabel, setSeatArrivalLabel] = useState<string | null>(null);
    const [seatForceExpandSignal, setSeatForceExpandSignal] = useState(0);
    const [seatPanelStickyOpen, setSeatPanelStickyOpen] = useState(false);
    const [seatPanelDraft, setSeatPanelDraft] = useState<{ section: string; row: string; seat: string }>({ section: '', row: '', seat: '' });

    /**
     * Stream-side navigation overlay (with the auto-move "play" FAB) is
     * gated on Kit's `navmeshRouteReady` ping (relayed from
     * `navmeshRouteWaypoints` success). Without this gate the overlay
     * activates the moment the user clicks "Get directions" — before Kit
     * has confirmed the route exists or finished pathfinding — and the
     * FAB flickers / silently no-ops on failure.
     *
     * The corresponding panels (seat panel, restroom widget, quiet-zone
     * widget) stay visible while the gate is closed because their hide
     * conditions watch these same flags. That gives the user a "panel
     * stays open while route is calculating, then collapses to overlay
     * once the route is drawable" behaviour without any static waits.
     */
    const directionsLoaderVisible = useSyncExternalStore(
        subscribeDirectionsLoading,
        () => getDirectionsLoadingSnapshot().visible,
        () => getDirectionsLoadingSnapshot().visible,
    );

    const seatStreamOverlayActive =
        !isViewer &&
        stream.streamReady &&
        !!nav.activeSeatRouteId &&
        !nav.activeSeatRouteId.includes(':') &&
        nav.routeReadyByRouteId['seat_nav'] === true &&
        !directionsLoaderVisible;

    /** Active route to POI — stream play/stop overlay (hidden during map-marker route preview before Start navigation, and while Kit is still calculating). */
    const restroomStreamOverlayActive =
        !isViewer &&
        stream.streamReady &&
        !!nav.activePoiRouteId &&
        !(nav.mapMarkerDirectionsPreview != null && !nav.movingToPoiId) &&
        nav.routeReadyByRouteId['poi_nav'] === true &&
        !directionsLoaderVisible;

    const quietStreamOverlayActive =
        !isViewer &&
        stream.streamReady &&
        nav.quietZoneWidgetOpen &&
        !!nav.activeQuietZoneRouteId &&
        nav.routeReadyByRouteId['quiet_zone_nav'] === true &&
        !directionsLoaderVisible;

    const streamNavOverlayActive = seatStreamOverlayActive || restroomStreamOverlayActive || quietStreamOverlayActive;

    const [seatRouteCuPortalEl, setSeatRouteCuPortalEl] = useState<HTMLElement | null>(null);
    useLayoutEffect(() => {
        if (!streamNavOverlayActive) { setSeatRouteCuPortalEl(null); return; }
        const el = document.getElementById('stream-seat-nav-cu-controls-root');
        setSeatRouteCuPortalEl(el);
    }, [streamNavOverlayActive, stream.streamReady]);

    const closeSeatPanel = useCallback(() => {
        setSeatPanelStickyOpen(false);
        nav.setSeatWidgetOpen(false);
        setSeatPanelDraft({ section: '', row: '', seat: '' });
        nav.clearBirdEyeMapMarkerFocus();
    }, [nav.setSeatWidgetOpen, nav.clearBirdEyeMapMarkerFocus]);

    const dismissOpenSheets = useCallback(() => {
        closeSeatPanel();
        if (nav.restroomWidgetOpen) nav.handleRestroomWidgetClose();
        if (nav.quietZoneWidgetOpen) nav.handleQuietZoneWidgetClose();
        nav.closeMapMarkerSheet();
        nav.clearMapMarkerDirectionsPreview();
    }, [
        closeSeatPanel,
        nav.restroomWidgetOpen,
        nav.handleRestroomWidgetClose,
        nav.quietZoneWidgetOpen,
        nav.handleQuietZoneWidgetClose,
        nav.closeMapMarkerSheet,
        nav.clearMapMarkerDirectionsPreview,
    ]);

    /** Tear down search children + ControlsMenu so search does not reopen (teleport + Explore). */
    const dismissSearchFlowForTeleport = useCallback(() => {
        // Close menu first so ControlsMenu unmounts and cannot restore search on child close.
        closeCuControlsMenu();
        dismissOpenSheets();
    }, [dismissOpenSheets]);

    const dismissArrivalCelebration = useCallback(() => {
        setSeatArrivalCelebrationVisible(false);
        setSeatArrivalLabel(null);
        if (seatArrivalCelebrationTimerRef.current) {
            window.clearTimeout(seatArrivalCelebrationTimerRef.current);
            seatArrivalCelebrationTimerRef.current = null;
        }
    }, []);

    // POI arrival state (restroom / quiet zone)
    const [poiArrivalVisible, setPoiArrivalVisible] = useState(false);
    const poiArrivalVisibleRef = useRef(false);
    const poiArrivalTimerRef = useRef<number | null>(null);
    const [poiArrivalLabel, setPoiArrivalLabel] = useState<string | null>(null);

    useEffect(() => {
        poiArrivalVisibleRef.current = poiArrivalVisible;
    }, [poiArrivalVisible]);

    const dismissPoiArrival = useCallback(() => {
        setPoiArrivalVisible(false);
        setPoiArrivalLabel(null);
        if (poiArrivalTimerRef.current) {
            window.clearTimeout(poiArrivalTimerRef.current);
            poiArrivalTimerRef.current = null;
        }
    }, []);

    const handleSearchChipNavigate = useCallback((intent: 'seat' | 'restroom' | 'quiet') => {
        const isBirdEye = env.currentCamera === 'bird_eye';
        if (intent === 'seat') {
            if (nav.restroomWidgetOpen) nav.handleRestroomWidgetClose();
            if (nav.quietZoneWidgetOpen) nav.handleQuietZoneWidgetClose();
            // Bird-eye: highlight the arena pin so the visual state matches
            // tapping the in-world "Find my seat" map marker (see
            // `InteractionBoxesOverlay.handleMapMarkerActivate`). Search
            // overlay close is handled by ControlsMenu.
            if (isBirdEye) {
                nav.openFindMySeatFromBirdEyeMap(ARENA_MAP_MARKER_ID);
            }
            setSeatForceExpandSignal((s) => s + 1);
            setSeatPanelStickyOpen(true);
            nav.setSeatWidgetOpen(true);
        } else if (intent === 'restroom') {
            closeSeatPanel();
            if (nav.quietZoneWidgetOpen) nav.handleQuietZoneWidgetClose();
            nav.handleOpenRestroomWidget();
        } else if (intent === 'quiet') {
            closeSeatPanel();
            if (nav.restroomWidgetOpen) nav.handleRestroomWidgetClose();
            nav.handleOpenQuietZoneWidget();
        }
    }, [nav, closeSeatPanel, env.currentCamera]);

    // Sync effects
    useEffect(() => {
        if (!seatPanelStickyOpen) return;
        if (nav.seatWidgetOpen) return;
        nav.setSeatWidgetOpen(true);
    }, [seatPanelStickyOpen, nav.seatWidgetOpen, nav.setSeatWidgetOpen]);

    useEffect(() => {
        if (!seatArrivalCelebrationVisible) return;
        closeSeatPanel();
    }, [seatArrivalCelebrationVisible, closeSeatPanel]);

    useEffect(() => {
        if (!seatArrivalCelebrationVisible) setSeatArrivalLabel(null);
    }, [seatArrivalCelebrationVisible]);

    useEffect(() => {
        if (!nav.movingToSeatId) return;
        setSeatArrivalCelebrationVisible(false);
        if (seatArrivalCelebrationTimerRef.current) {
            window.clearTimeout(seatArrivalCelebrationTimerRef.current);
            seatArrivalCelebrationTimerRef.current = null;
        }
    }, [nav.movingToSeatId]);

    useEffect(() => {
        if (!poiArrivalVisible) setPoiArrivalLabel(null);
    }, [poiArrivalVisible]);

    useEffect(() => {
        return () => {
            if (seatArrivalCelebrationTimerRef.current) window.clearTimeout(seatArrivalCelebrationTimerRef.current);
            if (poiArrivalTimerRef.current) window.clearTimeout(poiArrivalTimerRef.current);
        };
    }, []);

    const value = useMemo<AppUIContextType>(() => ({
        isViewer,
        onboardingVisible,
        sagaWelcomeOnboardingVisible,
        onboardingSpawnReady,
        handleOnboardingLanguageDone,
        dismissSagaWelcomeOnboarding,
        settingsImportBundle,
        settingsImportResolving,
        acceptSettingsImport,
        declineSettingsImport,
        pendingWorldAfterImport,
        clearPendingWorldAfterImport,
        invertTouchLook, handleInvertTouchLookToggle,
        touchLookZoneSpeeds, handleTouchLookZoneSpeedChange,
        birdEyePanSpeedMultiplier, birdEyeRotateSpeedMultiplier,
        handleBirdEyePanSpeedChange, handleBirdEyeRotateSpeedChange,
        availableScenes, setAvailableScenes,
        viewportCaptureStatus, setViewportCaptureStatus,
        seatArrivalCelebrationVisible, setSeatArrivalCelebrationVisible,
        seatArrivalCelebrationTimerRef,
        seatArrivalLabel, setSeatArrivalLabel,
        seatForceExpandSignal, setSeatForceExpandSignal,
        seatPanelStickyOpen, setSeatPanelStickyOpen,
        seatPanelDraft, setSeatPanelDraft,
        seatStreamOverlayActive, restroomStreamOverlayActive, quietStreamOverlayActive, streamNavOverlayActive,
        seatRouteCuPortalEl,
        closeSeatPanel, dismissOpenSheets, dismissSearchFlowForTeleport, dismissArrivalCelebration,
        poiArrivalVisible, setPoiArrivalVisible, poiArrivalVisibleRef, poiArrivalTimerRef,
        poiArrivalLabel, setPoiArrivalLabel, dismissPoiArrival,
        handleSearchChipNavigate,
    }), [
        isViewer,
        onboardingVisible,
        sagaWelcomeOnboardingVisible,
        onboardingSpawnReady,
        handleOnboardingLanguageDone,
        dismissSagaWelcomeOnboarding,
        settingsImportBundle,
        settingsImportResolving,
        acceptSettingsImport,
        declineSettingsImport,
        pendingWorldAfterImport,
        clearPendingWorldAfterImport,
        invertTouchLook, handleInvertTouchLookToggle,
        touchLookZoneSpeeds, handleTouchLookZoneSpeedChange,
        birdEyePanSpeedMultiplier, birdEyeRotateSpeedMultiplier,
        handleBirdEyePanSpeedChange, handleBirdEyeRotateSpeedChange,
        availableScenes, viewportCaptureStatus,
        seatArrivalCelebrationVisible, seatArrivalLabel,
        seatForceExpandSignal, seatPanelStickyOpen, seatPanelDraft,
        seatStreamOverlayActive, restroomStreamOverlayActive, quietStreamOverlayActive, streamNavOverlayActive,
        seatRouteCuPortalEl,
        closeSeatPanel, dismissOpenSheets, dismissSearchFlowForTeleport, dismissArrivalCelebration,
        poiArrivalVisible, poiArrivalLabel, dismissPoiArrival,
        handleSearchChipNavigate,
    ]);

    return <AppUIContext.Provider value={value}>{children}</AppUIContext.Provider>;
}

export function useAppUI(): AppUIContextType {
    const ctx = useContext(AppUIContext);
    if (!ctx) throw new Error('useAppUI must be used within AppUIProvider');
    return ctx;
}

export { AppUIContext };
