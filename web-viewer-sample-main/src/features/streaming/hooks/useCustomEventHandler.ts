import { useCallback, useRef } from 'react';
import { shouldLogEvent, sendMessage, RouteMeasure, ExitResult, PoiResult, CameraDataStats, CameraDepthStatus, OsmRouteInfo } from '../streamConstants';
import { notifyViewTransitionKitReady } from '../viewTransition';
import { InteractionPointDef, InteractionBehavior, NavigationSpot } from '../../ui/UIControls';
import { UiInteractionBoxesUpdate } from '../../ui/interactionBoxes/InteractionBoxesOverlay';
import { playTriggerSound } from '../../ui/triggerSounds';
import { VideoConfig } from '../../ui/videoPlayer/VideoPlayerOverlay';

export interface EventStateSetters {
    setNavmeshActive: React.Dispatch<React.SetStateAction<boolean>>;
    setActiveSpotRouteId: React.Dispatch<React.SetStateAction<string | null>>;
    setMovingToSpotId: React.Dispatch<React.SetStateAction<string | null>>;
    setRouteMeasureByRouteId: React.Dispatch<React.SetStateAction<Record<string, RouteMeasure>>>;
    setExitsResults: React.Dispatch<React.SetStateAction<ExitResult[]>>;
    setActiveSeatRouteId: React.Dispatch<React.SetStateAction<string | null>>;
    setMovingToSeatId: React.Dispatch<React.SetStateAction<string | null>>;
    lastSeatPositionRef: React.MutableRefObject<number[] | null>;
    setSeatingLayout: React.Dispatch<React.SetStateAction<string | null>>;
    setAvailableSeatingLayouts: React.Dispatch<React.SetStateAction<string[]>>;
    setCameraDataHeatmapActive: React.Dispatch<React.SetStateAction<boolean>>;
    setCameraDataTrackerActive: React.Dispatch<React.SetStateAction<boolean>>;
    setCameraDataStats: React.Dispatch<React.SetStateAction<CameraDataStats | null>>;
    setPeopleVisible: React.Dispatch<React.SetStateAction<boolean>>;
    setLightCullingEnabled: React.Dispatch<React.SetStateAction<boolean>>;
    setTileCullingEnabled: React.Dispatch<React.SetStateAction<boolean>>;
    setActiveFixedCamera: React.Dispatch<React.SetStateAction<string | null>>;
    setPlacedCameras: React.Dispatch<React.SetStateAction<{ id: string; label: string; primPath?: string }[]>>;
    setUiInteractionBoxes: React.Dispatch<React.SetStateAction<UiInteractionBoxesUpdate | null>>;
    setInteractionPointDefs: React.Dispatch<React.SetStateAction<InteractionPointDef[]>>;
    setNpcTestActive: React.Dispatch<React.SetStateAction<boolean>>;
    setMaintenanceBotsActive: React.Dispatch<React.SetStateAction<boolean>>;
    setCameraDepthStatus: React.Dispatch<React.SetStateAction<CameraDepthStatus>>;
    setCameraDepthPointCount: React.Dispatch<React.SetStateAction<number>>;
    setCameraDepthObstacleCount: React.Dispatch<React.SetStateAction<number>>;
    setCameraDepthPointsVisible: React.Dispatch<React.SetStateAction<boolean>>;
    setCameraDepthAreasVisible: React.Dispatch<React.SetStateAction<boolean>>;
    setNavmeshBaking: React.Dispatch<React.SetStateAction<boolean>>;
    setNavmeshMode: React.Dispatch<React.SetStateAction<'wheelchair' | 'walking'>>;
    setCameraDataCalcActive: React.Dispatch<React.SetStateAction<boolean>>;
    setCameraDataCalcBaking: React.Dispatch<React.SetStateAction<boolean>>;
    setSoundDataCalcActive: React.Dispatch<React.SetStateAction<boolean>>;
    setSoundDataCalcBaking: React.Dispatch<React.SetStateAction<boolean>>;
    setActiveExitRouteId: React.Dispatch<React.SetStateAction<string | null>>;
    setMovingToExitId: React.Dispatch<React.SetStateAction<string | null>>;
    lastExitPrimPathRef: React.MutableRefObject<string | null>;
    setRestroomResults: React.Dispatch<React.SetStateAction<PoiResult[]>>;
    setActiveRestroomRouteId: React.Dispatch<React.SetStateAction<string | null>>;
    setMovingToRestroomId: React.Dispatch<React.SetStateAction<string | null>>;
    lastRestroomPrimPathRef: React.MutableRefObject<string | null>;
    setQuietZoneResults: React.Dispatch<React.SetStateAction<PoiResult[]>>;
    setActiveQuietZoneRouteId: React.Dispatch<React.SetStateAction<string | null>>;
    setMovingToQuietZoneId: React.Dispatch<React.SetStateAction<string | null>>;
    lastQuietZonePrimPathRef: React.MutableRefObject<string | null>;
    setTriggerZoneNotification: React.Dispatch<React.SetStateAction<{ message: string; zoneType: string } | null>>;
    triggerZoneTimerRef: React.MutableRefObject<number | null>;
    sceneLoadingRef: React.MutableRefObject<boolean>;
    navigationSpotsRef: React.MutableRefObject<NavigationSpot[]>;
    setOsmRouteInfo: React.Dispatch<React.SetStateAction<OsmRouteInfo | null>>;
    setVideoList: React.Dispatch<React.SetStateAction<VideoConfig[]>>;
    setVideoPlayerOpen: React.Dispatch<React.SetStateAction<boolean>>;
    setVideoPlayerConfig: React.Dispatch<React.SetStateAction<VideoConfig | null>>;
    dispatchInteractionAction?: (interactableId: string, action: string, payload: any) => boolean;
    setViewportCaptureStatus: React.Dispatch<React.SetStateAction<'idle' | 'capturing'>>;
    setStadiumLodLight: React.Dispatch<React.SetStateAction<boolean>>;
    setCurrentCamera: React.Dispatch<React.SetStateAction<import('../../ui/UIControls').CameraType>>;
    setSeatArrivalCelebrationVisible: React.Dispatch<React.SetStateAction<boolean>>;
    seatArrivalCelebrationTimerRef: React.MutableRefObject<number | null>;
    setUsdEditPhase?: React.Dispatch<React.SetStateAction<'idle' | 'selectMesh' | 'selectVertex' | 'selectPrim' | 'primSelected' | 'markerCreated' | 'markerSelected'>>;
    setSelectedVertexInfo?: React.Dispatch<React.SetStateAction<{ index: number; x: number; y: number; z: number } | null>>;
    setEditingMeshPath?: React.Dispatch<React.SetStateAction<string | null>>;
    setEditingVertexCount?: React.Dispatch<React.SetStateAction<number>>;
    setTransformInfo?: React.Dispatch<React.SetStateAction<{ primPath: string; primName: string; x: number; y: number; z: number; rotX: number; rotY: number; rotZ: number } | null>>;
    setUsdEditSaveStatus?: React.Dispatch<React.SetStateAction<{ status: string; message?: string } | null>>;
    setSublayerList?: React.Dispatch<React.SetStateAction<{ identifier: string; displayName: string }[]>>;
    setMarkerPlacementArmed?: React.Dispatch<React.SetStateAction<boolean>>;
    setSelectedMarkerInfo?: React.Dispatch<React.SetStateAction<{ primPath: string; primName: string; x: number; y: number; z: number; layerDisplayName?: string } | null>>;
    setNextClickSelectsVertex?: React.Dispatch<React.SetStateAction<boolean>>;
    setNextClickSelectsPrim?: React.Dispatch<React.SetStateAction<boolean>>;
    setAvailableScenes: React.Dispatch<React.SetStateAction<{ id: string; label: string }[]>>;
}

export function useCustomEventHandler(setters: EventStateSetters) {
    const {
        setNavmeshActive, setActiveSpotRouteId, setMovingToSpotId,
        setRouteMeasureByRouteId, setExitsResults,
        setActiveSeatRouteId, setMovingToSeatId, lastSeatPositionRef,
        setSeatingLayout, setAvailableSeatingLayouts,
        setCameraDataHeatmapActive, setCameraDataTrackerActive, setCameraDataStats,
        setPeopleVisible, setLightCullingEnabled, setTileCullingEnabled, setActiveFixedCamera,
        setUiInteractionBoxes, setInteractionPointDefs,
        setNpcTestActive, setMaintenanceBotsActive,
        setCameraDepthStatus, setCameraDepthPointCount, setCameraDepthObstacleCount,
        setCameraDepthPointsVisible, setCameraDepthAreasVisible,
        setNavmeshBaking, setNavmeshMode,
        setCameraDataCalcActive, setCameraDataCalcBaking,
        setSoundDataCalcActive, setSoundDataCalcBaking,
        setActiveExitRouteId, setMovingToExitId, lastExitPrimPathRef,
        setRestroomResults, setActiveRestroomRouteId, setMovingToRestroomId, lastRestroomPrimPathRef,
        setQuietZoneResults, setActiveQuietZoneRouteId, setMovingToQuietZoneId, lastQuietZonePrimPathRef,
        setTriggerZoneNotification, triggerZoneTimerRef,
        sceneLoadingRef, navigationSpotsRef,
        setOsmRouteInfo,
        setVideoList,
        setVideoPlayerOpen,
        setVideoPlayerConfig,
        dispatchInteractionAction,
        setPlacedCameras,
        setViewportCaptureStatus,
        setStadiumLodLight,
        setCurrentCamera,
        setSeatArrivalCelebrationVisible,
        seatArrivalCelebrationTimerRef,
        setUsdEditPhase,
        setSelectedVertexInfo,
        setEditingMeshPath,
        setEditingVertexCount,
        setTransformInfo,
        setUsdEditSaveStatus,
        setSublayerList,
        setMarkerPlacementArmed,
        setSelectedMarkerInfo,
        setNextClickSelectsVertex,
        setNextClickSelectsPrim,
        setAvailableScenes,
    } = setters;

    const customEventHandlersRef = useRef<Array<(event: any) => void>>([]);

    const clearHandlers = useCallback(() => {
        customEventHandlersRef.current = [];
    }, []);

    const handleCustomEvent = useCallback((event: any) => {
        const scheduleSeatArrivalCelebration = () => {
            if (seatArrivalCelebrationTimerRef.current) window.clearTimeout(seatArrivalCelebrationTimerRef.current);
            setSeatArrivalCelebrationVisible(true);
            seatArrivalCelebrationTimerRef.current = window.setTimeout(() => {
                setSeatArrivalCelebrationVisible(false);
                seatArrivalCelebrationTimerRef.current = null;
            }, 5000);
        };

        const revertWheelchairMode = () => {
            setNavmeshMode((prev) => {
                if (prev !== 'wheelchair') return prev;
                try { sendMessage('navmeshModeSet', { mode: 'walking' }); } catch {}
                return 'walking';
            });
        };

        if (shouldLogEvent(event)) {
            console.log('Custom Event:', event);
        }

        if (event.event_type === 'viewTransitionReady') {
            notifyViewTransitionKitReady();
        }

        if (event.event_type === 'scene.loaded') {
            const vt = String((event.payload || {}).viewType || '');
            if (vt === 'firstPerson') setCurrentCamera('first_person');
            else if (vt === 'birdEye') setCurrentCamera('bird_eye');
        }

        if (event.event_type === 'sceneListSync') {
            const list = event.payload?.scenes;
            if (Array.isArray(list)) {
                setAvailableScenes(list.map((s: any) => ({ id: String(s.id || ''), label: String(s.label || s.id || '') })));
            }
        }

        if (event.event_type === 'stadiumLodResponse') {
            const p = event.payload || {};
            if (p.result === 'success' && p.lod) {
                setStadiumLodLight(p.lod === 'full');
            }
        }

        if (event.event_type === 'navmeshRouteStatus') {
            const rid = (event.payload && (event.payload.routeId || event.payload.route_id)) || 'default';
            if (rid === 'default') {
                setNavmeshActive(event.payload.active === true);
                console.log(`NavMesh navigation (default route) ${event.payload.active ? 'activated' : 'deactivated'}`);
            }
            if (event.payload.active === false) {
                setActiveSpotRouteId((prev) => (prev === rid ? null : prev));
                setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next[rid]; return next; });
                if (rid === 'exit_nav') {
                    setActiveExitRouteId(null);
                    setMovingToExitId(null);
                    lastExitPrimPathRef.current = null;
                }
                if (rid === 'restroom_nav') {
                    setActiveRestroomRouteId(null);
                    setMovingToRestroomId(null);
                    lastRestroomPrimPathRef.current = null;
                }
                if (rid === 'quiet_zone_nav') {
                    setActiveQuietZoneRouteId(null);
                    setMovingToQuietZoneId(null);
                    lastQuietZonePrimPathRef.current = null;
                }
            }
        }

        if (event.event_type === 'osmRouteResult') {
            const p = event.payload || {};
            if (p.success) {
                setOsmRouteInfo({
                    distanceMeters: Number(p.distanceMeters) || 0,
                    estimatedTimeSeconds: Number(p.estimatedTimeSeconds) || 0,
                    poiId: String(p.poiId || ''),
                });
            }
        }

        if (event.event_type === 'navmeshRouteMeasure') {
            const p = event.payload || {};
            const rid = String(p.routeId || 'default');
            setRouteMeasureByRouteId((prev) => {
                const existing = prev[rid];
                return {
                    ...prev,
                    [rid]: {
                        success: p.success === true,
                        error: p.error,
                        distanceMetersBase: Number(p.distanceMetersBase) || 0,
                        estimatedTimeSecondsBase: Number(p.estimatedTimeSecondsBase) || 0,
                        distanceMetersActual: p.distanceMetersActual != null ? Number(p.distanceMetersActual) : existing?.distanceMetersActual,
                        estimatedTimeSecondsActual: p.estimatedTimeSecondsActual != null ? Number(p.estimatedTimeSecondsActual) : existing?.estimatedTimeSecondsActual,
                        distanceMetersCrowdDelta: p.distanceMetersCrowdDelta != null ? Number(p.distanceMetersCrowdDelta) : existing?.distanceMetersCrowdDelta,
                        estimatedTimeSecondsCrowdDelta: p.estimatedTimeSecondsCrowdDelta != null ? Number(p.estimatedTimeSecondsCrowdDelta) : existing?.estimatedTimeSecondsCrowdDelta,
                        distanceMetersSoundDelta: p.distanceMetersSoundDelta != null ? Number(p.distanceMetersSoundDelta) : existing?.distanceMetersSoundDelta,
                        estimatedTimeSecondsSoundDelta: p.estimatedTimeSecondsSoundDelta != null ? Number(p.estimatedTimeSecondsSoundDelta) : existing?.estimatedTimeSecondsSoundDelta,
                    },
                };
            });
        }

        if (event.event_type === 'navmeshRoutesToExitsResult') {
            const p = event.payload || {};
            setExitsResults(Array.isArray(p.results) ? p.results : []);
        }

        if (event.event_type === 'navmeshRoutesToPoisResult') {
            const p = event.payload || {};
            const poiType = String(p.poiType || '');
            const results = Array.isArray(p.results) ? p.results : [];
            const mapResult = (r: any): PoiResult => ({
                poiRef: r.exitRef ?? r.poiRef ?? '',
                poiId: r.exitId ?? r.poiId ?? '',
                success: r.success === true,
                error: r.error,
                distanceMetersBase: Number(r.distanceMetersBase) || 0,
                estimatedTimeSecondsBase: Number(r.estimatedTimeSecondsBase) || 0,
                distanceMetersActual: Number(r.distanceMetersActual) || 0,
                estimatedTimeSecondsActual: Number(r.estimatedTimeSecondsActual) || 0,
            });
            if (poiType === 'restroom') {
                setRestroomResults(results.map(mapResult));
            }
            if (poiType === 'quiet_zone') {
                setQuietZoneResults(results.map(mapResult));
            }
        }

        if (event.event_type === 'navmeshRouteError') {
            const routeId = event.payload?.routeId;
            const error = event.payload?.error || 'Route calculation failed';
            if (routeId === 'seat_nav') {
                // Hard-stop seat navigation on route error so player does not continue moving.
                try { sendMessage('seatNavigate', { action: 'stop' }); } catch {}
                try { sendMessage('navmeshRouteStop', { routeId: 'seat_nav' }); } catch {}
                setActiveSeatRouteId((prev) => {
                    if (!prev || prev.includes(':')) return prev;
                    const errorId = `unreachable:${prev}`;
                    setTimeout(() => setActiveSeatRouteId((cur) => cur === errorId ? null : cur), 5000);
                    return errorId;
                });
                setMovingToSeatId(null);
                setRouteMeasureByRouteId((prev) => {
                    const next = { ...prev };
                    delete next['seat_nav'];
                    return next;
                });
                lastSeatPositionRef.current = null;
            }
            if (routeId === 'exit_nav') {
                setActiveExitRouteId(null);
                lastExitPrimPathRef.current = null;
            }
            if (routeId === 'restroom_nav') {
                setActiveRestroomRouteId(null);
                lastRestroomPrimPathRef.current = null;
            }
            if (routeId === 'quiet_zone_nav') {
                setActiveQuietZoneRouteId(null);
                lastQuietZonePrimPathRef.current = null;
            }
            console.warn(`[navmeshRouteError] Route "${routeId}" failed: ${error}`);
        }

        if (event.event_type === 'seatNavigateResult') {
            const seatNum = event.payload?.seatNumber;
            if (event.payload?.success === false) {
                const errorType = event.payload?.error === 'not_available' ? 'not_available' : 'not_found';
                setActiveSeatRouteId(`${errorType}:${seatNum}`);
                lastSeatPositionRef.current = null;
                setTimeout(() => setActiveSeatRouteId((prev) => prev === `${errorType}:${seatNum}` ? null : prev), 3000);
            } else if (event.payload?.success && Array.isArray(event.payload?.position)) {
                lastSeatPositionRef.current = event.payload.position;
            }
        }

        if (event.event_type === 'seatTeleportResult') {
            const seatNum = event.payload?.seatNumber;
            if (event.payload?.success) {
                setActiveSeatRouteId(null);
                setMovingToSeatId(null);
                lastSeatPositionRef.current = null;
                revertWheelchairMode();
                playTriggerSound('arrival');
                if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                setTriggerZoneNotification({ message: `Teleported to seat ${seatNum}`, zoneType: 'navigation_arrival' });
                triggerZoneTimerRef.current = window.setTimeout(() => {
                    setTriggerZoneNotification(null);
                    triggerZoneTimerRef.current = null;
                }, 5000);
                scheduleSeatArrivalCelebration();
            } else if (event.payload?.success === false) {
                const errorType = event.payload?.error === 'not_available' ? 'not_available' : 'not_found';
                setActiveSeatRouteId(`${errorType}:${seatNum}`);
                setTimeout(() => setActiveSeatRouteId((prev) => prev === `${errorType}:${seatNum}` ? null : prev), 3000);
            }
        }

        if (event.event_type === 'poiTeleportResult') {
            if (event.payload?.success) {
                const primPath = event.payload?.primPath || '';
                const label = primPath ? primPath.replace(/^.*\//, '') : 'location';
                playTriggerSound('arrival');
                if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                setTriggerZoneNotification({ message: `Teleported to ${label}`, zoneType: 'navigation_arrival' });
                triggerZoneTimerRef.current = window.setTimeout(() => {
                    setTriggerZoneNotification(null);
                    triggerZoneTimerRef.current = null;
                }, 5000);
            }
        }

        if (event.event_type === 'seatLayoutChanged') {
            if (event.payload?.success) {
                setSeatingLayout(event.payload.variant);
                if (Array.isArray(event.payload.variants) && event.payload.variants.length > 0) {
                    setAvailableSeatingLayouts(event.payload.variants);
                }
                console.log(`Seating layout switched to: ${event.payload.variant}`);
            } else {
                console.warn(`Seating layout switch failed: ${event.payload?.error}`);
            }
        }

        if (event.event_type === 'cameraDataVisualizationHeatmapStatus') {
            setCameraDataHeatmapActive(event.payload.active === true);
            console.log(`Camera data heatmap ${event.payload.active ? 'activated' : 'deactivated'}`);
        }

        if (event.event_type === 'cameraDataVisualizationTrackerStatus') {
            setCameraDataTrackerActive(event.payload.active === true);
            console.log(`Camera data tracker ${event.payload.active ? 'activated' : 'deactivated'}`);
            if (!event.payload.active) setCameraDataStats(null);
        }

        if (event.event_type === 'peopleToggleStatus') {
            setPeopleVisible(event.payload.enabled === true);
            console.log(`People: enabled=${event.payload.enabled}`);
        }

        if (event.event_type === 'lightCullingToggleStatus') {
            setLightCullingEnabled(event.payload.enabled === true);
            console.log(`Light culling: enabled=${event.payload.enabled}`);
        }

        if (event.event_type === 'tileCullingToggleStatus') {
            setTileCullingEnabled(event.payload.enabled === true);
            console.log(`Tile culling: enabled=${event.payload.enabled}`);
        }

        if (event.event_type === 'fixedCameraStatus') {
            const p = event.payload || {};
            setActiveFixedCamera(p.active === true && p.cameraId ? p.cameraId : null);
        }

        if (event.event_type === 'placedCamerasSync') {
            const p = event.payload || {};
            const cameras: { id: string; label: string; primPath?: string }[] = Array.isArray(p.cameras)
                ? p.cameras.map((c: any) => ({ id: String(c.id || ''), label: String(c.label || c.id || ''), primPath: c.primPath ? String(c.primPath) : undefined }))
                : [];
            setPlacedCameras(cameras);
        }

        if (event.event_type === 'cameraDataVisualizationStats') {
            setCameraDataStats({
                current: event.payload.current || 0,
                unique_last_1m: event.payload.unique_last_1m || 0,
                avg_concurrent_1m: event.payload.avg_concurrent_1m || 0,
                traffic_level: event.payload.traffic_level || 'low',
            });
        }

        if (event.event_type === 'uiInteractionBoxesUpdate') {
            if (sceneLoadingRef.current) return;
            try {
                const p = event.payload || {};
                setUiInteractionBoxes({
                    timestampMs: Number(p.timestampMs || Date.now()),
                    viewport: p.viewport && p.viewport.width && p.viewport.height ? { width: Number(p.viewport.width), height: Number(p.viewport.height) } : null,
                    items: Array.isArray(p.items) ? p.items : [],
                });
            } catch {}
        }

        // Auto-move completion/cancellation (Kit -> web)
        if (event.event_type === 'autoMoveStatus') {
            const p = event.payload || {};
            const rid = String(p.routeId || '');
            const reason = String(p.reason || 'cancelled');
            console.log(`Auto-move status: routeId=${rid}, active=${p.active}, reason=${reason}`);

            // Spot auto-move
            setMovingToSpotId((prev) => {
                if (!prev || prev !== rid) return prev;
                if (reason === 'arrived') {
                    try { sendMessage('navmeshRouteStop', { routeId: rid }); } catch {}
                    setActiveSpotRouteId((cur) => (cur === rid ? null : cur));
                } else {
                    const spot = navigationSpotsRef.current.find((s) => s.id === rid);
                    if (spot) {
                        try {
                            sendMessage('navmeshRouteCalculate', {
                                routeId: rid,
                                startpointPath: '/World/PlayerCharacter',
                                endpointPath: spot.primPath,
                                drawPath: true,
                                enablePeriodicRecalc: true,
                                startUseGround: true,
                            });
                        } catch {}
                    }
                }
                try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
                return null;
            });

            // Seat auto-move
            if (rid === 'seat_nav') {
                setMovingToSeatId((prev) => {
                    if (!prev) return prev;
                    if (reason === 'arrived') {
                        try { sendMessage('seatNavigate', { seatNumber: prev, action: 'stop' }); } catch {}
                        try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch {}
                        setActiveSeatRouteId(null);
                        lastSeatPositionRef.current = null;
                        revertWheelchairMode();
                        playTriggerSound('arrival');
                        if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                        setTriggerZoneNotification({ message: 'You have arrived at seat', zoneType: 'navigation_arrival' });
                        triggerZoneTimerRef.current = window.setTimeout(() => {
                            setTriggerZoneNotification(null);
                            triggerZoneTimerRef.current = null;
                        }, 5000);
                        scheduleSeatArrivalCelebration();
                    } else {
                        const pos = lastSeatPositionRef.current;
                        if (pos && pos.length >= 3) {
                            try { sendMessage('seatNavigate', { seatNumber: prev }); } catch {}
                        }
                    }
                    try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
                    return null;
                });
            }

            // Exit auto-move
            if (rid === 'exit_nav') {
                setMovingToExitId((prev) => {
                    if (!prev) return prev;
                    if (reason === 'arrived') {
                        try { sendMessage('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
                        setActiveExitRouteId(null);
                        lastExitPrimPathRef.current = null;
                    } else {
                        const primPath = lastExitPrimPathRef.current;
                        if (primPath) {
                            try {
                                sendMessage('navmeshRouteCalculate', {
                                    routeId: 'exit_nav',
                                    startpointPath: '/World/PlayerCharacter',
                                    endpointPath: primPath,
                                    drawPath: true,
                                    enablePeriodicRecalc: true,
                                    startUseGround: true,
                                });
                            } catch {}
                        }
                    }
                    try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
                    return null;
                });
            }

            // Restroom auto-move
            if (rid === 'restroom_nav') {
                setMovingToRestroomId((prev) => {
                    if (!prev) return prev;
                    if (reason === 'arrived') {
                        try { sendMessage('navmeshRouteStop', { routeId: 'restroom_nav' }); } catch {}
                        setActiveRestroomRouteId(null);
                        const arrivedPath = lastRestroomPrimPathRef.current;
                        lastRestroomPrimPathRef.current = null;
                        playTriggerSound('arrival');
                        const restroomName = arrivedPath
                            ? arrivedPath.replace(/^.*\/toilet_/, '').replace(/_/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase())
                            : 'restroom';
                        if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                        setTriggerZoneNotification({ message: `You have arrived at ${restroomName}`, zoneType: 'navigation_arrival' });
                        triggerZoneTimerRef.current = window.setTimeout(() => {
                            setTriggerZoneNotification(null);
                            triggerZoneTimerRef.current = null;
                        }, 5000);
                    } else {
                        const primPath = lastRestroomPrimPathRef.current;
                        if (primPath) {
                            try {
                                sendMessage('navmeshRouteCalculate', {
                                    routeId: 'restroom_nav',
                                    startpointPath: '/World/PlayerCharacter',
                                    endpointPath: primPath,
                                    drawPath: true,
                                    enablePeriodicRecalc: true,
                                    startUseGround: true,
                                });
                            } catch {}
                        }
                    }
                    try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
                    return null;
                });
            }

            // Quiet zone auto-move
            if (rid === 'quiet_zone_nav') {
                setMovingToQuietZoneId((prev) => {
                    if (!prev) return prev;
                    if (reason === 'arrived') {
                        try { sendMessage('navmeshRouteStop', { routeId: 'quiet_zone_nav' }); } catch {}
                        setActiveQuietZoneRouteId(null);
                        const arrivedPath = lastQuietZonePrimPathRef.current;
                        lastQuietZonePrimPathRef.current = null;
                        playTriggerSound('arrival');
                        const zoneName = arrivedPath
                            ? arrivedPath.replace(/^.*\/quiet_zone_/, 'Quiet zone ').replace(/_/g, ' ')
                            : 'quiet zone';
                        if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                        setTriggerZoneNotification({ message: `You have arrived at ${zoneName}`, zoneType: 'navigation_arrival' });
                        triggerZoneTimerRef.current = window.setTimeout(() => {
                            setTriggerZoneNotification(null);
                            triggerZoneTimerRef.current = null;
                        }, 5000);
                    } else {
                        const primPath = lastQuietZonePrimPathRef.current;
                        if (primPath) {
                            try {
                                sendMessage('navmeshRouteCalculate', {
                                    routeId: 'quiet_zone_nav',
                                    startpointPath: '/World/PlayerCharacter',
                                    endpointPath: primPath,
                                    drawPath: true,
                                    enablePeriodicRecalc: true,
                                    startUseGround: true,
                                });
                            } catch {}
                        }
                    }
                    try { sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: false, routeId: 'player', endPos: null, endpointPath: null }); } catch {}
                    return null;
                });
            }
        }

        if (event.event_type === 'navmeshRouteArrival') {
            const rid = String((event.payload || {}).routeId || '');
            console.log(`[navmeshRouteArrival] Route "${rid}" — player reached destination`);

            if (rid === 'seat_nav') {
                setActiveSeatRouteId((prev) => {
                    if (!prev || prev.includes(':')) return prev;
                    try { sendMessage('seatNavigate', { seatNumber: prev, action: 'stop' }); } catch {}
                    try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch {}
                    revertWheelchairMode();
                    playTriggerSound('arrival');
                    if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                    setTriggerZoneNotification({ message: 'You have arrived at seat', zoneType: 'navigation_arrival' });
                    triggerZoneTimerRef.current = window.setTimeout(() => {
                        setTriggerZoneNotification(null);
                        triggerZoneTimerRef.current = null;
                    }, 5000);
                    scheduleSeatArrivalCelebration();
                    return null;
                });
                setMovingToSeatId(null);
                lastSeatPositionRef.current = null;
                setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next['seat_nav']; return next; });
            }

            if (rid === 'exit_nav') {
                setActiveExitRouteId(null);
                setMovingToExitId(null);
                lastExitPrimPathRef.current = null;
                setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next['exit_nav']; return next; });
            }

            if (rid === 'restroom_nav') {
                const arrivedPath = lastRestroomPrimPathRef.current;
                setActiveRestroomRouteId(null);
                setMovingToRestroomId(null);
                lastRestroomPrimPathRef.current = null;
                playTriggerSound('arrival');
                const restroomName = arrivedPath
                    ? arrivedPath.replace(/^.*\/toilet_/, '').replace(/_/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase())
                    : 'restroom';
                if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                setTriggerZoneNotification({ message: `You have arrived at ${restroomName}`, zoneType: 'navigation_arrival' });
                triggerZoneTimerRef.current = window.setTimeout(() => {
                    setTriggerZoneNotification(null);
                    triggerZoneTimerRef.current = null;
                }, 5000);
                setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next['restroom_nav']; return next; });
            }

            if (rid === 'quiet_zone_nav') {
                const arrivedPath = lastQuietZonePrimPathRef.current;
                setActiveQuietZoneRouteId(null);
                setMovingToQuietZoneId(null);
                lastQuietZonePrimPathRef.current = null;
                playTriggerSound('arrival');
                const zoneName = arrivedPath
                    ? arrivedPath.replace(/^.*\/quiet_zone_/, 'Quiet zone ').replace(/_/g, ' ')
                    : 'quiet zone';
                if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                setTriggerZoneNotification({ message: `You have arrived at ${zoneName}`, zoneType: 'navigation_arrival' });
                triggerZoneTimerRef.current = window.setTimeout(() => {
                    setTriggerZoneNotification(null);
                    triggerZoneTimerRef.current = null;
                }, 5000);
                setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next['quiet_zone_nav']; return next; });
            }
        }

        if (event.event_type === 'navmeshModeStatus') {
            const p = event.payload || {};
            const status = String(p.status || '');
            const mode = String(p.mode || '');
            if (status === 'baking') {
                setNavmeshBaking(true);
            } else {
                setNavmeshBaking(false);
                if (status === 'ready' && (mode === 'wheelchair' || mode === 'walking')) {
                    setNavmeshMode(mode);
                }
            }
        }

        if (event.event_type === 'cameraDataCalcStatus') {
            const p = event.payload || {};
            const status = String(p.status || '');
            const active = Boolean(p.active);
            if (status === 'baking') { setCameraDataCalcBaking(true); }
            else { setCameraDataCalcBaking(false); setCameraDataCalcActive(active); }
        }

        if (event.event_type === 'soundDataCalcStatus') {
            const p = event.payload || {};
            const status = String(p.status || '');
            const active = Boolean(p.active);
            if (status === 'baking') { setSoundDataCalcBaking(true); }
            else { setSoundDataCalcBaking(false); setSoundDataCalcActive(active); }
        }

        if (event.event_type === 'interactionTriggered') {
            try {
                const p = event.payload || {};
                const action = String(p.action || '');
                const interactableId = String(p.interactableId || '');
                const payload = (p.payload && typeof p.payload === 'object') ? p.payload : {};

                if (dispatchInteractionAction && dispatchInteractionAction(interactableId, action, payload)) {
                    console.log(`[interactionTriggered] dispatched: action=${action}`, { interactableId, payload });
                } else if (action === 'debug.consoleLog') {
                    console.log(`[interactionTriggered] ${String((payload as any).message || `${interactableId} triggered`)}`, { interactableId, payload });
                } else {
                    console.log(`[interactionTriggered] action=${action}`, { interactableId, payload });
                }
            } catch {}
        }

        if (event.event_type === 'interactionPointsSync') {
            try {
                const p = event.payload || {};
                const points = Array.isArray(p.points) ? p.points : [];
                setInteractionPointDefs(points as InteractionPointDef[]);
                console.log(`[interactions] Synced ${points.length} interaction point definitions from Kit`);
            } catch {}
        }

        if (event.event_type === 'npcStatus') {
            const p = event.payload || {};
            const id = String(p.npcId || '');
            if (id.startsWith('test_npc_')) setNpcTestActive(p.active === true);
        }
        if (event.event_type === 'npcArrived') {
            const p = event.payload || {};
            const id = String(p.npcId || '');
            if (id.startsWith('test_npc_')) setNpcTestActive(false);
        }

        if (event.event_type === 'maintenanceBotStatus') {
            setMaintenanceBotsActive((event.payload || {}).active === true);
        }

        if (event.event_type === 'maintenanceBotIncidentUpdate') {
            const p = event.payload || {};
            const eta = p.eta != null ? ` ETA=${p.eta}s` : '';
            console.log(`[MaintenanceBot] ${p.action || ''}: bot=${p.botId || '?'} incident=${p.incidentId || '?'} severity=${p.severity ?? '?'} status=${p.status || ''}${eta}`);
        }

        if (event.event_type === 'cameraDepthStatus') {
            const p = event.payload || {};
            const s = String(p.status || 'idle');
            if (s === 'capturing') setCameraDepthStatus('capturing');
            else if (s === 'done') { setCameraDepthStatus('done'); setCameraDepthPointCount(Number(p.pointCount) || 0); console.log(`[camera_depth] Point cloud created: ${p.pointCount} points`); }
            else if (s === 'detecting') setCameraDepthStatus('detecting');
            else if (s === 'obstacles_done') { setCameraDepthStatus('obstacles_done'); setCameraDepthObstacleCount(Number(p.obstacleCount) || 0); console.log(`[camera_depth] Obstacle areas created: ${p.obstacleCount}`); }
            else if (s === 'cleared') { setCameraDepthStatus('idle'); setCameraDepthPointCount(0); setCameraDepthObstacleCount(0); setCameraDepthPointsVisible(true); setCameraDepthAreasVisible(true); console.log('[camera_depth] Point cloud and obstacles cleared'); }
            else if (s === 'toggle_update') {
                if (p.pointsVisible != null) setCameraDepthPointsVisible(Boolean(p.pointsVisible));
                if (p.areasVisible != null) setCameraDepthAreasVisible(Boolean(p.areasVisible));
            }
            else if (s === 'error') { setCameraDepthStatus('error'); console.error(`[camera_depth] Error: ${p.error}`); }
        }

        if (event.event_type === 'videoListSync') {
            try {
                const p = event.payload || {};
                const videos: VideoConfig[] = Array.isArray(p.videos) ? p.videos : [];
                setVideoList(videos);
                console.log(`[video] Synced ${videos.length} video(s) from Kit`);
            } catch {}
        }

        if (event.event_type === 'videoOpen') {
            try {
                const p = event.payload || {};
                const video: VideoConfig = {
                    id: String(p.id || ''),
                    title: String(p.title || 'Video'),
                    description: p.description ? String(p.description) : undefined,
                    source: String(p.source || ''),
                    durationSeconds: p.durationSeconds ? Number(p.durationSeconds) : undefined,
                    onCompleteAction: p.onCompleteAction || undefined,
                };
                if (video.source) {
                    setVideoPlayerConfig(video);
                    setVideoPlayerOpen(true);
                }
            } catch {}
        }

        if (event.event_type === 'viewportCaptureResult') {
            const p = event.payload || {};
            const status = String(p.status || '');
            if (status === 'capturing') {
                setViewportCaptureStatus('capturing');
            } else if (status === 'ready') {
                const port = Number(p.port);
                const captureId = String(p.captureId || '');
                const filename = String(p.filename || 'capture.jpg');
                const host = window.location.hostname || '127.0.0.1';
                const url = `http://${host}:${port}/${captureId}`;
                const link = document.createElement('a');
                link.href = url;
                link.download = filename;
                link.click();
                setViewportCaptureStatus('idle');
                console.log(`[viewport_capture] Downloading rendered capture ${p.width}x${p.height} from ${url}`);
            } else if (status === 'error') {
                console.error(`[viewport_capture] Error: ${p.error}`);
                setViewportCaptureStatus('idle');
            }
        }

        if (event.event_type === 'usdEditStateUpdate') {
            const p = event.payload || {};
            const phase = String(p.phase || 'idle');
            if (phase === 'meshSelected') {
                setUsdEditPhase?.('selectVertex');
                setEditingMeshPath?.(String(p.meshPath || ''));
                setEditingVertexCount?.(Number(p.vertexCount) || 0);
                setSelectedVertexInfo?.(null);
            } else if (phase === 'primSelected') {
                setUsdEditPhase?.('primSelected');
            } else if (phase === 'markerCreated') {
                setUsdEditPhase?.('markerCreated');
                setMarkerPlacementArmed?.(false);
            } else if (phase === 'markerSelected') {
                setUsdEditPhase?.('markerSelected');
            } else if (phase === 'idle' || phase === 'error') {
                setUsdEditPhase?.('idle');
                setEditingMeshPath?.(null);
                setEditingVertexCount?.(0);
                setSelectedVertexInfo?.(null);
                setTransformInfo?.(null);
                setSelectedMarkerInfo?.(null);
            }
        }

        if (event.event_type === 'usdEditVertexSelected') {
            const p = event.payload || {};
            setNextClickSelectsVertex?.(false);
            if (p.vertexIndex != null) {
                setSelectedVertexInfo?.({
                    index: Number(p.vertexIndex),
                    x: Number(p.x) || 0,
                    y: Number(p.y) || 0,
                    z: Number(p.z) || 0,
                });
            }
        }

        if (event.event_type === 'usdEditTransformUpdate') {
            const p = event.payload || {};
            setNextClickSelectsPrim?.(false);
            setTransformInfo?.({
                primPath: String(p.primPath || ''),
                primName: String(p.primName || ''),
                x: Number(p.x) || 0,
                y: Number(p.y) || 0,
                z: Number(p.z) || 0,
                rotX: Number(p.rotX) || 0,
                rotY: Number(p.rotY) || 0,
                rotZ: Number(p.rotZ) || 0,
            });
        }

        if (event.event_type === 'usdEditSaveStatus') {
            const p = event.payload || {};
            setUsdEditSaveStatus?.({
                status: String(p.status || ''),
                message: p.message ? String(p.message) : undefined,
            });
        }

        if (event.event_type === 'usdEditSublayerList') {
            const p = event.payload || {};
            const sublayers = Array.isArray(p.sublayers) ? p.sublayers.map((s: any) => ({
                identifier: String(s.identifier || ''),
                displayName: String(s.displayName || ''),
            })) : [];
            setSublayerList?.(sublayers);
        }

        if (event.event_type === 'usdEditMarkerCreated') {
            setMarkerPlacementArmed?.(false);
            setUsdEditPhase?.('markerCreated');
        }

        if (event.event_type === 'usdEditMarkerSelected') {
            const p = event.payload || {};
            setSelectedMarkerInfo?.({
                primPath: String(p.primPath || ''),
                primName: String(p.primName || ''),
                x: Number(p.x) || 0,
                y: Number(p.y) || 0,
                z: Number(p.z) || 0,
                layerDisplayName: p.layerDisplayName ? String(p.layerDisplayName) : undefined,
            });
            setUsdEditPhase?.('markerSelected');
        }

        if (event.event_type === 'usdEditMarkerRemoved') {
            const p = event.payload || {};
            setSelectedMarkerInfo?.(null);
            setUsdEditPhase?.('idle');
            const name = String(p.primName || 'Marker');
            const layer = p.layerDisplayName ? String(p.layerDisplayName) : '';
            const msg = layer ? `Removed "${name}" from ${layer}` : `Removed "${name}"`;
            setUsdEditSaveStatus?.({ status: 'removed', message: msg });
        }

        // Spatial trigger fired (Kit -> web)
        if (event.event_type === 'interactionPointTriggered') {
            try {
                const p = event.payload || {};
                const pointId = String(p.pointId || '');
                const triggerType = String(p.triggerType || 'proximity');
                const behaviors: InteractionBehavior[] = Array.isArray(p.behaviors) ? p.behaviors : [];

                console.log(`[interactions] Triggered: ${pointId} (trigger=${triggerType}, behaviors=${behaviors.length})`, behaviors);

                for (const beh of behaviors) {
                    const behType = String(beh.type || '');
                    if (behType === 'notification') {
                        const soundName = String(beh.sound || 'info');
                        const message = String(beh.message || `Arrived at ${pointId}`);
                        playTriggerSound(soundName);

                        if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                        setTriggerZoneNotification({ message, zoneType: triggerType });
                        triggerZoneTimerRef.current = window.setTimeout(() => {
                            setTriggerZoneNotification(null);
                            triggerZoneTimerRef.current = null;
                        }, 5000);

                        setInteractionPointDefs((defs) => {
                            const def = defs.find((d) => d.id === pointId);
                            if (def?.category === 'navigation' && pointId) {
                                try { sendMessage('navmeshRouteStop', { routeId: pointId }); } catch {}
                                setActiveSpotRouteId((cur) => (cur === pointId ? null : cur));
                                setMovingToSpotId((cur) => (cur === pointId ? null : cur));
                            }
                            return defs;
                        });
                    }
                }
            } catch {}
        }
    }, [
        setNavmeshActive, setActiveSpotRouteId, setMovingToSpotId,
        setRouteMeasureByRouteId, setExitsResults,
        setActiveSeatRouteId, setMovingToSeatId, lastSeatPositionRef,
        setSeatingLayout, setAvailableSeatingLayouts,
        setCameraDataHeatmapActive, setCameraDataTrackerActive, setCameraDataStats,
        setPeopleVisible, setLightCullingEnabled, setTileCullingEnabled, setActiveFixedCamera,
        setUiInteractionBoxes, setInteractionPointDefs,
        setNpcTestActive, setMaintenanceBotsActive,
        setCameraDepthStatus, setCameraDepthPointCount, setCameraDepthObstacleCount,
        setCameraDepthPointsVisible, setCameraDepthAreasVisible,
        setNavmeshBaking, setNavmeshMode,
        setCameraDataCalcActive, setCameraDataCalcBaking,
        setSoundDataCalcActive, setSoundDataCalcBaking,
        setActiveExitRouteId, setMovingToExitId, lastExitPrimPathRef,
        setRestroomResults, setActiveRestroomRouteId, setMovingToRestroomId, lastRestroomPrimPathRef,
        setQuietZoneResults, setActiveQuietZoneRouteId, setMovingToQuietZoneId, lastQuietZonePrimPathRef,
        setTriggerZoneNotification, triggerZoneTimerRef,
        sceneLoadingRef, navigationSpotsRef,
        setVideoList, setVideoPlayerOpen, setVideoPlayerConfig,
        dispatchInteractionAction, setPlacedCameras,
        setViewportCaptureStatus,
        setStadiumLodLight,
        setCurrentCamera,
        setSeatArrivalCelebrationVisible,
        seatArrivalCelebrationTimerRef,
        setUsdEditPhase,
        setSelectedVertexInfo,
        setEditingMeshPath,
        setEditingVertexCount,
        setTransformInfo,
        setUsdEditSaveStatus,
        setSublayerList,
        setMarkerPlacementArmed,
        setSelectedMarkerInfo,
        setNextClickSelectsVertex,
        setNextClickSelectsPrim,
        setAvailableScenes,
    ]);

    /** Register a child event handler (e.g. ChatWidget). Deduped by identity. */
    const registerChildHandler = useCallback((handler: (event: any) => void) => {
        const arr = customEventHandlersRef.current;
        if (!arr.includes(handler)) arr.push(handler);
    }, []);

    /** Combined dispatcher: own handler + scene events + all registered child handlers. */
    const createCombinedHandler = useCallback(
        (processSceneEvent: (event: any) => boolean) => {
            return (eventOrHandler: any) => {
                if (typeof eventOrHandler === 'function') {
                    registerChildHandler(eventOrHandler);
                    return;
                }
                handleCustomEvent(eventOrHandler);
                processSceneEvent(eventOrHandler);
                for (const handler of customEventHandlersRef.current) {
                    try { handler(eventOrHandler); } catch (e) { console.warn('[StreamOnlyWindow] custom event handler error:', e); }
                }
            };
        },
        [handleCustomEvent, registerChildHandler],
    );

    return {
        customEventHandlersRef,
        clearHandlers,
        handleCustomEvent,
        registerChildHandler,
        createCombinedHandler,
    };
}
