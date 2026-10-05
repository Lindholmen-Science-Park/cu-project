import React, {
    createContext,
    useCallback,
    useContext,
    useEffect,
    useMemo,
    useRef,
    useState,
} from 'react';
import { sendMessage } from '../../../../streaming/messaging';
import { useControl, useStream, useChat } from '../../../../streaming/contexts';
import {
    NAV_TOUR_LOOK_PICK_INTERVAL_MS,
    NAV_TOUR_LOOK_SETTLE_MS,
    NAV_TOUR_MEET_SPAWN,
    NAV_TOUR_SAGA_NPC_ID,
    NAV_TOUR_START_SPAWN,
    NAV_TOUR_WELCOME_RETURN_SETTLE_MS,
    type NavTourStep,
} from './navTourConstants';
import { isSagaNearScreenCenter, scheduleFaceTowardSaga } from './navTourUtils';
import { setNavTourSagaClickHandler } from './navTourInteractionBridge';
import {
    setNavTourMoveActive,
    setNavTourMoveArrivalHandler,
    setNavTourMoveInterruptedHandler,
} from './navTourNavigationBridge';
import {
    isSagaPickHit,
    setNavTourLookAdvanceHandler,
    setNavTourPickProbeHandler,
} from './navTourPickBridge';

export interface NavTourContextType {
    /** True while a tour step is active (overlay visible, saga welcome hidden). */
    inTour: boolean;
    /** True briefly after cancel/complete — blocks premature saga-welcome dismiss. */
    suppressWelcomeDismiss: boolean;
    step: NavTourStep | null;
    hasDraggedLook: boolean;
    startNavTour: () => void;
    cancelNavTour: () => void;
    completeNavTour: () => void;
    notifyLookDrag: () => void;
    /** After a look-drag ends — immediate projection check, then pick after coast. */
    notifyLookEnd: () => void;
    handleMoveStepTap: () => void;
}

const NavTourContext = createContext<NavTourContextType | null>(null);

const LOOK_END_PICK_DELAY_MS = 400;

function teleportToSpawnpoint(spawnName: string): void {
    try {
        sendMessage('teleportToSpawnpoint', {
            spawnpointName: spawnName,
            viewType: 'firstPerson',
        });
    } catch {
        /* ignore */
    }
}

export function NavTourProvider({ children }: { children: React.ReactNode }) {
    const stream = useStream();
    const ctrl = useControl();
    const chat = useChat();

    const [step, setStep] = useState<NavTourStep | null>(null);
    const [suppressWelcomeDismiss, setSuppressWelcomeDismiss] = useState(false);
    const welcomeReturnTimerRef = useRef<number | null>(null);
    const stepRef = useRef<NavTourStep | null>(null);
    stepRef.current = step;
    const [hasDraggedLook, setHasDraggedLook] = useState(false);
    const hasDraggedLookRef = useRef(false);
    const lookPickTimerRef = useRef<number | null>(null);
    const lookPickIntervalRef = useRef<number | null>(null);
    const uiBoxesRef = useRef(ctrl.uiInteractionBoxes);
    uiBoxesRef.current = ctrl.uiInteractionBoxes;
    const transitioningRef = useRef(false);
    const moveStartedRef = useRef(false);
    const lookStepReadyAtRef = useRef(0);
    const faceTimerIdsRef = useRef<number[]>([]);
    const guidePrim = String(
        chat.welcomeAvatarChatConfig.primPath
        || (ctrl.nearestNpc?.id === NAV_TOUR_SAGA_NPC_ID
            ? ctrl.nearestNpc.npcConfig?.primPath
            : '')
        || '',
    ).trim().replace(/\/$/, '');
    const guidePrimRef = useRef(guidePrim);
    guidePrimRef.current = guidePrim;
    /** Last non-empty guide path. Welcome primPath can clear mid-tour. */
    const latchedGuideRef = useRef('');
    if (guidePrim) latchedGuideRef.current = guidePrim;

    const clearFaceTimers = useCallback(() => {
        for (const id of faceTimerIdsRef.current) {
            window.clearTimeout(id);
        }
        faceTimerIdsRef.current = [];
    }, []);

    const applyTourNavLock = useCallback((locked: boolean) => {
        try {
            sendMessage('navigationStateSet', {
                movementMode: 'pointClick',
                navigationEnabled: !locked,
                autoMove: !locked,
                drawPath: false,
                routeId: 'player',
                endPos: null,
                endpointPath: null,
            });
        } catch {
            /* ignore */
        }
    }, []);

    const stopNavTourMovement = useCallback(() => {
        moveStartedRef.current = false;
        setNavTourMoveActive(false);
        clearFaceTimers();
        try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch { /* ignore */ }
        applyTourNavLock(false);
    }, [applyTourNavLock, clearFaceTimers]);

    const isLookStepReady = useCallback(() => Date.now() >= lookStepReadyAtRef.current, []);

    const clearLookTimers = useCallback(() => {
        if (lookPickTimerRef.current !== null) {
            window.clearTimeout(lookPickTimerRef.current);
            lookPickTimerRef.current = null;
        }
        if (lookPickIntervalRef.current !== null) {
            window.clearInterval(lookPickIntervalRef.current);
            lookPickIntervalRef.current = null;
        }
    }, []);

    const refreshNpcProximity = useCallback(() => {
        try { sendMessage('npcProximityRefreshRequest', {}); } catch { /* ignore */ }
        window.setTimeout(() => {
            try { sendMessage('npcProximityRefreshRequest', {}); } catch { /* ignore */ }
        }, 500);
    }, []);

    const refreshNpcProximitySoon = useCallback(() => {
        refreshNpcProximity();
        for (const delay of [800, 1500]) {
            window.setTimeout(() => {
                try { sendMessage('npcProximityRefreshRequest', {}); } catch { /* ignore */ }
            }, delay);
        }
    }, [refreshNpcProximity]);

    const refreshAfterTeleport = useCallback(() => {
        try { sendMessage('npcMarkers.show', {}); } catch { /* ignore */ }
        refreshNpcProximitySoon();
    }, [refreshNpcProximitySoon]);

    const finishTour = useCallback((teleportSpawn: string | null) => {
        stopNavTourMovement();
        setSuppressWelcomeDismiss(true);
        if (welcomeReturnTimerRef.current !== null) {
            window.clearTimeout(welcomeReturnTimerRef.current);
        }
        welcomeReturnTimerRef.current = window.setTimeout(() => {
            welcomeReturnTimerRef.current = null;
            setSuppressWelcomeDismiss(false);
        }, NAV_TOUR_WELCOME_RETURN_SETTLE_MS);
        setStep(null);
        setHasDraggedLook(false);
        hasDraggedLookRef.current = false;
        clearLookTimers();
        clearFaceTimers();
        transitioningRef.current = false;
        if (teleportSpawn) {
            teleportToSpawnpoint(teleportSpawn);
            refreshAfterTeleport();
        } else {
            refreshNpcProximitySoon();
        }
    }, [clearFaceTimers, clearLookTimers, refreshAfterTeleport, refreshNpcProximitySoon, stopNavTourMovement]);

    const meetSpawnPath = useCallback((): string => {
        const guide = (guidePrimRef.current || latchedGuideRef.current || '').replace(/\/$/, '');
        // Leaf is enough: Kit rewrites it to the guide child. The old walk
        // always sent `/World/PlayerSpawnPoint_01` and never bailed on an empty path.
        return guide ? `${guide}/${NAV_TOUR_MEET_SPAWN}` : NAV_TOUR_MEET_SPAWN;
    }, []);

    const cancelNavTour = useCallback(() => {
        if (step === null || transitioningRef.current) return;
        finishTour(meetSpawnPath() || null);
    }, [step, finishTour, meetSpawnPath]);

    const completeNavTour = useCallback(() => {
        if (step === null || transitioningRef.current) return;
        // Same pose reset as cancel. Staying put keeps the face-Saga camera
        // yaw, so the next start lands on the look spawn still facing her.
        finishTour(meetSpawnPath() || null);
    }, [step, finishTour, meetSpawnPath]);

    const startNavTour = useCallback(() => {
        if (!stream.streamReady || stream.sceneLoading || step !== null || transitioningRef.current) {
            return;
        }

        transitioningRef.current = true;
        setHasDraggedLook(false);
        hasDraggedLookRef.current = false;

        const beginLookStep = () => {
            lookStepReadyAtRef.current = Date.now() + NAV_TOUR_LOOK_SETTLE_MS;
            setStep('look');
            transitioningRef.current = false;
            applyTourNavLock(true);
            refreshNpcProximity();
        };

        // teleportToSpawnpoint already requests firstPerson. Do not also call
        // handleCameraChange — web currentCamera defaults to bird_eye and that
        // queued a second FP enter (LOD + navmesh) before the tour spawn.
        const guide = (guidePrimRef.current || latchedGuideRef.current || '').replace(/\/$/, '');
        if (guide) {
            teleportToSpawnpoint(`${guide}/${NAV_TOUR_START_SPAWN}`);
        }
        beginLookStep();
    }, [
        applyTourNavLock,
        refreshNpcProximity,
        step,
        stream.sceneLoading,
        stream.streamReady,
    ]);

    const advanceLookStep = useCallback(() => {
        if (
            stepRef.current !== 'look'
            || !hasDraggedLookRef.current
            || !isLookStepReady()
            || transitioningRef.current
        ) {
            return;
        }
        clearLookTimers();
        setStep('move');
        applyTourNavLock(true);
    }, [applyTourNavLock, clearLookTimers, isLookStepReady]);

    const tryAdvanceFromProjection = useCallback((): boolean => {
        if (
            stepRef.current !== 'look'
            || !hasDraggedLookRef.current
            || !isLookStepReady()
            || transitioningRef.current
        ) {
            return false;
        }
        if (isSagaNearScreenCenter(uiBoxesRef.current)) {
            advanceLookStep();
            return true;
        }
        return false;
    }, [advanceLookStep, isLookStepReady]);

    const sendCenterPickProbe = useCallback(() => {
        if (!hasDraggedLookRef.current || !isLookStepReady()) return;
        try {
            sendMessage('younite.pick.request', {
                requestId: `navtour_${Date.now()}`,
                intent: 'navTourProbe',
                ndcX: 0,
                ndcY: 0,
            });
        } catch {
            /* ignore */
        }
    }, [isLookStepReady]);

    const runLookPickProbe = useCallback(() => {
        if (!hasDraggedLookRef.current || !isLookStepReady()) return;
        if (tryAdvanceFromProjection()) return;
        sendCenterPickProbe();
    }, [isLookStepReady, sendCenterPickProbe, tryAdvanceFromProjection]);

    const notifyLookDrag = useCallback(() => {
        if (step === 'look') {
            hasDraggedLookRef.current = true;
            setHasDraggedLook(true);
        }
    }, [step]);

    const notifyLookEnd = useCallback(() => {
        if (step !== 'look' || !hasDraggedLookRef.current) return;
        if (tryAdvanceFromProjection()) return;

        if (lookPickTimerRef.current !== null) {
            window.clearTimeout(lookPickTimerRef.current);
        }
        lookPickTimerRef.current = window.setTimeout(() => {
            lookPickTimerRef.current = null;
            runLookPickProbe();
        }, LOOK_END_PICK_DELAY_MS);
    }, [runLookPickProbe, step, tryAdvanceFromProjection]);

    const advanceToInteractStep = useCallback(() => {
        if (stepRef.current !== 'move') return;
        moveStartedRef.current = false;
        setNavTourMoveActive(false);
        clearFaceTimers();
        try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch { /* ignore */ }
        applyTourNavLock(true);
        setStep('interact');
        faceTimerIdsRef.current = scheduleFaceTowardSaga(() => uiBoxesRef.current);
        refreshNpcProximitySoon();
    }, [applyTourNavLock, clearFaceTimers, refreshNpcProximitySoon]);

    const handleMoveStepTap = useCallback(() => {
        if (stepRef.current !== 'move' || moveStartedRef.current) return;
        const endpointPath = meetSpawnPath();
        moveStartedRef.current = true;
        setNavTourMoveActive(true);
        try {
            sendMessage('navigationStateSet', {
                movementMode: 'pointClick',
                navigationEnabled: true,
                autoMove: true,
                drawPath: false,
                preserveOverlays: true,
                routeId: 'player',
                endpointPath,
            });
        } catch { /* ignore */ }
    }, [meetSpawnPath]);

    // Mid-sweep: react to projected Saga pointer crossing center (no Kit raycast).
    useEffect(() => {
        if (step !== 'look' || !hasDraggedLook) return;
        tryAdvanceFromProjection();
    }, [ctrl.uiInteractionBoxes, hasDraggedLook, step, tryAdvanceFromProjection]);

    // Periodic center pick while dragging on look step (~1/s).
    useEffect(() => {
        if (step !== 'look' || !hasDraggedLook) {
            if (lookPickIntervalRef.current !== null) {
                window.clearInterval(lookPickIntervalRef.current);
                lookPickIntervalRef.current = null;
            }
            return undefined;
        }

        lookPickIntervalRef.current = window.setInterval(runLookPickProbe, NAV_TOUR_LOOK_PICK_INTERVAL_MS);

        return () => {
            if (lookPickIntervalRef.current !== null) {
                window.clearInterval(lookPickIntervalRef.current);
                lookPickIntervalRef.current = null;
            }
        };
    }, [hasDraggedLook, runLookPickProbe, step]);

    useEffect(() => {
        if (step !== 'look') {
            setNavTourPickProbeHandler(null);
            setNavTourLookAdvanceHandler(null);
            return undefined;
        }

        setNavTourLookAdvanceHandler(advanceLookStep);
        setNavTourPickProbeHandler((payload) => {
            if (
                stepRef.current !== 'look'
                || !hasDraggedLookRef.current
                || !isLookStepReady()
                || transitioningRef.current
            ) {
                return;
            }
            if (isSagaPickHit(payload)) {
                advanceLookStep();
            }
        });

        return () => {
            setNavTourPickProbeHandler(null);
            setNavTourLookAdvanceHandler(null);
        };
    }, [advanceLookStep, isLookStepReady, step]);

    useEffect(() => {
        if (step !== 'move') {
            setNavTourMoveActive(false);
            setNavTourMoveArrivalHandler(null);
            setNavTourMoveInterruptedHandler(null);
            return undefined;
        }

        setNavTourMoveArrivalHandler(advanceToInteractStep);
        setNavTourMoveInterruptedHandler(() => {
            // Allow retry via move hotspot; keep moveActive until arrived so
            // a spurious interrupted does not block the arrival handler.
            moveStartedRef.current = false;
        });

        return () => {
            setNavTourMoveArrivalHandler(null);
            setNavTourMoveInterruptedHandler(null);
        };
    }, [advanceToInteractStep, step]);

    useEffect(() => () => {
        clearLookTimers();
        clearFaceTimers();
        if (welcomeReturnTimerRef.current !== null) {
            window.clearTimeout(welcomeReturnTimerRef.current);
        }
    }, [clearFaceTimers, clearLookTimers]);

    useEffect(() => {
        if (step !== 'interact') {
            setNavTourSagaClickHandler(null);
            return undefined;
        }
        setNavTourSagaClickHandler(completeNavTour);
        return () => setNavTourSagaClickHandler(null);
    }, [step, completeNavTour]);

    const inTour = step !== null;

    const value = useMemo<NavTourContextType>(() => ({
        inTour,
        suppressWelcomeDismiss,
        step,
        hasDraggedLook,
        startNavTour,
        cancelNavTour,
        completeNavTour,
        notifyLookDrag,
        notifyLookEnd,
        handleMoveStepTap,
    }), [
        inTour,
        suppressWelcomeDismiss,
        step,
        hasDraggedLook,
        startNavTour,
        cancelNavTour,
        completeNavTour,
        notifyLookDrag,
        notifyLookEnd,
        handleMoveStepTap,
    ]);

    return <NavTourContext.Provider value={value}>{children}</NavTourContext.Provider>;
}

export function useNavTour(): NavTourContextType {
    const ctx = useContext(NavTourContext);
    if (!ctx) throw new Error('useNavTour must be used within NavTourProvider');
    return ctx;
}
