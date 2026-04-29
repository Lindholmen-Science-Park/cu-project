/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 *
 * NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
 * property and proprietary rights in and to this material, related
 * documentation and any modifications thereto. Any use, reproduction,
 * disclosure or distribution of this material and related documentation
 * without an express license agreement from NVIDIA CORPORATION or
 * its affiliates is strictly prohibited.
 */
import React, { useState, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import { AppStreamer, StreamEvent, StreamProps, DirectConfig, GFNConfig, StreamType } from '@nvidia/omniverse-webrtc-streaming-library';
import StreamConfig from '../../config/stream.config.json';
import { safeTerminateStream } from './streamUtils';
import { setMessageSender } from './messaging';
// REMOVED: import MovementControls from './MovementControls';  // No longer needed - AppStreamer handles input automatically
import InteractionButtons from './components/InteractionButtons';
import ChatWidget from './components/ChatWidget';
import './AppStream.css';
import seatNavPlayIcon from './icons/figma-5706-play.svg';
import seatNavPauseIcon from './icons/figma-april-pause.svg';
import speakerSimpleHighActiveSvg from './icons/speaker-simple-high-active.svg';
import speakerSimpleHighMutedSvg from './icons/speaker-simple-high-muted.svg';
import StreamCloseXIcon from './icons/StreamCloseXIcon';
import FlagPennantIcon from './widgets/seat-navigate/icons/FlagPennantIcon';
// import arrowElbowUpRightSvg from './icons/arrow-elbow-up-right.svg';
import clockSvg from './icons/clock.svg';
import mapPinSimpleAreaSvg from './icons/map-pin-simple-area.svg';
import arrowElbowUpRightSvg from './icons/arrow-elbow-up-right.svg';
import seatArrivalCelebrationImg from './assets/seat-arrival-celebration.png';
import type { RouteMeasure } from './types';
import BirdEyeRouteOverlay from './overlays/birdEyeRoute/BirdEyeRouteOverlay';
import { LoadingScreen } from './components/loading';

/** Remaining walk ETA for the seat nav card (Kit *Actual* updates while moving; sub-minute routes must not read as "1 min"). */
function formatSeatNavTimeRemainingLabel(totalSeconds: number, t: TFunction): string {
    const s = Math.max(0, totalSeconds);
    if (s < 60) {
        return t('seat.secondsLeft', { count: Math.max(1, Math.round(s)) });
    }
    return t('seat.minutesLeft', { count: Math.max(1, Math.round(s / 60)) });
}

function fmtNavMeters(n: number): string {
    return n < 10 ? n.toFixed(1) : String(Math.round(n));
}

/** Turn-by-turn pill copy from Kit `navigation_guide` + live `navigationNext*` fields. */
function seatNavigationPillText(
    rm: RouteMeasure | null | undefined,
    t: TFunction,
    /**
     * When true, the approach step uses the generic "x m to destination" copy
     * regardless of `navigationDestinationKind`. Set in bird-eye seat-directions
     * swap mode where the route id is still `seat_nav` (so Kit keeps sending
     * `destinationKind: 'seat'`) but the player is actually walking AWAY from
     * the seat back to their previous FP position — so "to your seat" is wrong.
     */
    forceGenericApproach: boolean = false,
): string | null {
    if (!rm?.navigationSteps?.length) return null;
    const dest = rm.navigationDestinationKind || 'unknown';
    const approachLabel = (m: string): string => {
        if (forceGenericApproach) return t('seat.navApproachGeneric', { meters: m });
        if (dest === 'seat') return t('seat.navApproachSeat', { meters: m });
        if (dest === 'exit') return t('seat.navApproachExit', { meters: m });
        if (dest === 'restroom') return t('seat.navApproachRestroom', { meters: m });
        if (dest === 'quiet_zone') return t('seat.navApproachQuietZone', { meters: m });
        return t('seat.navApproachGeneric', { meters: m });
    };
    if (
        rm.navigationNextMeters != null &&
        rm.navigationNextMeters > 0 &&
        rm.navigationNextAction
    ) {
        const m = fmtNavMeters(rm.navigationNextMeters);
        const act = rm.navigationNextAction;
        if (act === 'turn_left') return t('seat.navNextTurnLeft', { meters: m });
        if (act === 'turn_right') return t('seat.navNextTurnRight', { meters: m });
        if (act === 'approach') return approachLabel(m);
    }
    const first = rm.navigationSteps[0];
    if (first?.action === 'straight' && first.distanceMeters != null && first.distanceMeters > 0) {
        return t('seat.navContinueStraight', { meters: fmtNavMeters(first.distanceMeters) });
    }
    if (first?.action === 'approach' && first.distanceMeters != null && first.distanceMeters > 0) {
        return approachLabel(fmtNavMeters(first.distanceMeters));
    }
    return null;
}

/** Valid seat route (Find my seat) — top info card + bottom Play / Pause on #remote-video */
export interface SeatNavigationOverlayProps {
    isMoving: boolean;
    seatLabel: string;
    /** Shown in header and play tooltips instead of `formatSeatLabel(seatLabel)` (e.g. restroom “Toilets — section n”) */
    displayLabel?: string;
    onPlay: () => void;
    onStop: () => void;
    /** Dismiss the seat route entirely (same as SeatNavigateWidget dismiss) */
    onDismiss: () => void;
    routeMeasure?: RouteMeasure | null;
    routeMeasureEnabled?: boolean;
    /**
     * Bird-eye seat-directions swap mode: the `seat_nav` route is reversed and
     * the player is walking back to their previous FP position. Forces the
     * turn-by-turn approach pill to read "x m to destination" instead of
     * "x m to your seat" (Kit still sends `destinationKind: 'seat'`).
     */
    approachUsesGenericLabel?: boolean;
}

interface AppStreamProps {
    sessionId: string
    backendUrl: string
    signalingserver: string
    signalingport: number
    mediaserver: string
    mediaport: number
    accessToken: string
    style?: React.CSSProperties;
    onStarted: () => void;
    onStreamFailed: () => void;
    onLoggedIn: (userId: string) => void;
    handleCustomEvent: (event: any) => void;
    nextClickPlacesMarker?: boolean;
    nextClickPlacesIncident?: boolean;
    nextClickPlacesCamera?: boolean;
    incidentSizePreset?: '1x1' | '2x2' | '2x1';
    incidentShape?: 'cube' | 'cone' | 'torus';
    onMarkerClickConsumed?: () => void;
    onIncidentClickConsumed?: () => void;
    onCameraClickConsumed?: () => void;
    pointClickEnabled?: boolean;
    /** Dev: stream picks use ``osmRouteOverlayMarker`` so OSM route overlay hits resolve like navigation targets. */
    osmRouteOverlayActive?: boolean;
    osmNavigateActive?: boolean;
    isBirdEye?: boolean;
    /**
     * Bird-eye pin-anywhere is suppressed once a route polyline is already
     * drawn on the map (user has clicked "Get directions"). Without this
     * gate, taps on the streamed video re-snap the pin to the closest
     * waypoint and silently mutate the active route — the directions panel
     * is locked to its target at this point so re-pinning has no effect
     * the user can act on. The pin-marker-only phase (sheet open, no route
     * yet) still re-pins so the user can pick a different target before
     * confirming.
     */
    birdEyeRouteActive?: boolean;
    isViewer?: boolean;
    onLoadingStatus?: (text: string) => void;
    activeFixedCamera?: string | null;
    /** When set, shows Play (or Stop while moving) above stream bottom center */
    seatNavigationOverlay?: SeatNavigationOverlayProps | null;
    /** Figma 5691-2411 — confetti + seat graphic when user reaches seat */
    seatArrivalCelebrationVisible?: boolean;
    /** Seat key shown in the arrival overlay (e.g. "O-8-11"). */
    seatArrivalLabel?: string | null;
    /** Dismiss both celebration graphic and arrival overlay. */
    onArrivalDismiss?: () => void;
    /** POI (restroom/quiet zone) arrival top bar — no celebration image. */
    poiArrivalVisible?: boolean;
    poiArrivalLabel?: string | null;
    onPoiArrivalDismiss?: () => void;
    /** When true, swipe/drag direction is inverted (mobile-natural: swipe right → look left). */
    invertTouchLook?: boolean;
    /** When set, clicks send a pick request with this intent instead of normal navigation. */
    usdEditIntent?: string | null;
    /** When true, drag moves the selected vertex instead of rotating the camera. */
    vertexDragActive?: boolean;
}

const getEffectiveServer = (configServer: string): string => {
    if (typeof window === 'undefined') return configServer;
    const h = window.location.hostname;
    if (h === 'localhost' || h === '127.0.0.1') return configServer;
    return h;
};

/** Format a seat key like "O-8-11" into "Section O, Row 8, Seat 11".
 *  Wheelchair rows (WC) omit the row: "Section C, Seat 1" (lookup id may be R1 — show ticket number only). */
const formatSeatLabel = (key: string, t: (k: string, opts?: Record<string, any>) => string): string => {
    const parts = key.split('-');
    if (parts.length < 3) return key;
    const [section, row, ...seatParts] = parts;
    let seat = seatParts.join('-');
    if (row.toUpperCase() === 'WC') {
        const wcNum = /^[rR](\d+)$/.exec(seat);
        if (wcNum) seat = wcNum[1];
        return t('seat.sectionSeatLabel', { section, seat });
    }
    return t('seat.sectionRowSeatLabel', { section, row, seat });
};

const CONNECT_TIMEOUT_MS = 15000;
const MAX_CONNECT_RETRIES = 3;
const ORIENTATION_DEBOUNCE_MS = 500;
const RESIZE_RECONNECT_COOLDOWN_MS = 8000;

// Compute an encoder-safe resolution that preserves the viewport's aspect ratio.
// Width is 32-aligned, height is 16-aligned — satisfies NVENC macroblock constraints.
// Certain heights (e.g. 1384, 1386) cause FrameGrabFailed on NVIDIA encoders;
// 16-alignment avoids these values while keeping the aspect ratio nearly identical.
//
// Portrait renders keep the true aspect ratio (no crop, no bars). The Kit-side
// ResolutionService adjusts the camera's horizontal aperture to cap vertical FOV,
// preventing the fish-eye distortion that would otherwise occur with a tall render.
const getAlignedResolution = (vpWidth: number, vpHeight: number): { width: number; height: number } => {
    const MIN_W = 640;
    const MAX_W = 1920;
    const MAX_H = 1440;
    const ar = vpHeight / vpWidth;

    const scale = Math.min(MAX_W / vpWidth, MAX_H / vpHeight, 1.0);
    let w = Math.max(Math.floor((vpWidth * scale) / 32) * 32, MIN_W);
    let h = Math.round((w * ar) / 16) * 16;
    return { width: w, height: h };
};

const AppStream: React.FC<AppStreamProps> = ({
    sessionId,
    backendUrl,
    signalingserver,
    signalingport,
    mediaserver,
    mediaport,
    accessToken,
    style = {},
    onStarted,
    onStreamFailed,
    onLoggedIn,
    handleCustomEvent,
    nextClickPlacesMarker = false,
    nextClickPlacesIncident = false,
    nextClickPlacesCamera = false,
    incidentSizePreset = '1x1',
    incidentShape = 'cube',
    onMarkerClickConsumed,
    onIncidentClickConsumed,
    onCameraClickConsumed,
    pointClickEnabled = false,
    osmRouteOverlayActive = false,
    osmNavigateActive = false,
    isBirdEye = false,
    birdEyeRouteActive = false,
    isViewer = false,
    onLoadingStatus,
    activeFixedCamera = null,
    seatNavigationOverlay = null,
    seatArrivalCelebrationVisible = false,
    seatArrivalLabel = null,
    onArrivalDismiss,
    poiArrivalVisible = false,
    poiArrivalLabel = null,
    onPoiArrivalDismiss,
    invertTouchLook = false,
    usdEditIntent = null,
    vertexDragActive = false,
}) => {
    const { t } = useTranslation();
    const [streamReady, setStreamReady] = useState(false);
    const [resolutionSynced, setResolutionSynced] = useState(false);
    const [desiredResolution, setDesiredResolution] = useState(() =>
        getAlignedResolution(
            typeof window !== 'undefined' ? window.innerWidth : 1280,
            typeof window !== 'undefined' ? window.innerHeight : 720,
        ),
    );
    const [reconnectNonce, setReconnectNonce] = useState(0);
    /** Stream #remote-audio — UI state for seat-route speaker toggle */
    const [seatRouteStreamAudioMuted, setSeatRouteStreamAudioMuted] = useState(true);
    const connectionIdRef = useRef<string>(`conn_${Date.now()}_${Math.random()}`);
    const connectTimeoutRef = useRef<number | null>(null);
    const connectRetryRef = useRef<number>(0);
    const startedRef = useRef(false);
    const lastResizeReconnectRef = useRef(0);
    const deferredResizeRef = useRef<number | null>(null);
    const desiredResolutionRef = useRef(desiredResolution);
    desiredResolutionRef.current = desiredResolution;
    const resizeReconnectingRef = useRef(false);

    useEffect(() => {
        if (!seatNavigationOverlay) return;
        const a = document.getElementById('remote-audio') as HTMLAudioElement | null;
        if (a) setSeatRouteStreamAudioMuted(a.muted);
    }, [seatNavigationOverlay]);

    useEffect(() => {
        const currentConnectionId = `conn_${Date.now()}_${Math.random()}`;
        connectionIdRef.current = currentConnectionId;
        connectRetryRef.current = 0;

        setStreamReady(false);
        setResolutionSynced(false);
        startedRef.current = false;

        safeTerminateStream();

        // When the Kit-side streaming layer restarts (e.g. watchdog recovery
        // after an incompatible browser poisoned the NVST session), the WebRTC
        // connection drops.  Reconnect automatically so the user doesn't have
        // to refresh.
        const handleUnexpectedStop = () => {
            if (connectionIdRef.current !== currentConnectionId) return;
            if (!startedRef.current) return;
            console.warn('[stream] Unexpected stream stop — scheduling reconnect');
            startedRef.current = false;
            setStreamReady(false);
            connectRetryRef.current = 0;
            safeTerminateStream();
            setReconnectNonce((n) => n + 1);
        };

        const connectWithDelay = async (retryCount = 0) => {
            const delay = Math.min(1000 * Math.pow(2, retryCount), 5000);
            await new Promise(resolve => setTimeout(resolve, delay));

            if (connectionIdRef.current !== currentConnectionId) return;

            let streamProps: StreamProps;
            let streamConfig: DirectConfig | GFNConfig;
            let streamSource: StreamType.DIRECT | StreamType.GFN;

            if (StreamConfig.source === 'gfn') {
                    streamSource = StreamType.GFN;
                    streamConfig = {
                        //@ts-ignore
                        GFN             : GFN,
                        catalogClientId : StreamConfig.gfn.catalogClientId,
                        clientId        : StreamConfig.gfn.clientId,
                        cmsId           : StreamConfig.gfn.cmsId,
                        onUpdate        : (message: StreamEvent) => onUpdate(message),
                        onStart         : (message: StreamEvent) => onStart(message),
                        onCustomEvent   : (message: any) => onCustomEvent(message)
                    }
            }

            else if (StreamConfig.source === 'local') {
                const server = getEffectiveServer(StreamConfig.local.server);
                const sigPort = isViewer
                    ? (StreamConfig.local as any).spectatorSignalingPort ?? 49200
                    : StreamConfig.local.signalingPort;
                const medPort = isViewer
                    ? (StreamConfig.local as any).spectatorMediaPort ?? 48000
                    : StreamConfig.local.mediaPort;
                streamSource = StreamType.DIRECT;
                streamConfig = {
                    videoElementId: 'remote-video',
                    audioElementId: 'remote-audio',
                    authenticate: false,
                    maxReconnects: 0,
                    signalingServer: server,
                    signalingPort: sigPort,
                    mediaServer: server,
                    ...(medPort != null && { mediaPort: medPort }),
                    nativeTouchEvents: !isViewer,
                    width: desiredResolution.width,
                    height: desiredResolution.height,
                    fps: 60,
                    onUpdate: (message: StreamEvent) => onUpdate(message),
                    onStart: (message: StreamEvent) => onStart(message),
                    onCustomEvent: (message: any) => onCustomEvent(message),
                    onStop: (message: StreamEvent) => { 
                        console.log('[stream] onStop:', message);
                        handleUnexpectedStop();
                    },
                    onTerminate: (message: StreamEvent) => { 
                        console.log('[stream] onTerminate:', message);
                        handleUnexpectedStop();
                    }
                };
            }
                
            else if (StreamConfig.source === 'stream') {
                streamSource =  StreamType.DIRECT;
                streamConfig = {
                    signalingServer: signalingserver,
                    signalingPort: signalingport,
                    mediaServer: mediaserver,
                    mediaPort: mediaport,
                    backendUrl: backendUrl,
                    sessionId: sessionId,
                    autoLaunch: true,
                    cursor: 'free',
                    mic: false,
                    videoElementId: 'remote-video',
                    audioElementId: 'remote-audio',
                    authenticate: false,
                    maxReconnects: 0,
                    nativeTouchEvents: true,
                    width: desiredResolution.width,
                    height: desiredResolution.height,
                    fps: 60,
                    onUpdate: (message: StreamEvent) => onUpdate(message),
                    onStart: (message: StreamEvent) => onStart(message),
                    onCustomEvent: (message: any) => onCustomEvent(message),
                    onStop: (message: StreamEvent) => { 
                        console.log('[stream] onStop:', message);
                        handleUnexpectedStop();
                    },
                    onTerminate: (message: StreamEvent) => { 
                        console.log('[stream] onTerminate:', message);
                        handleUnexpectedStop();
                    },
                };
            }
                
            else {
                console.error(`Unknown stream source: ${StreamConfig.source}`);
                return;
            }

            try {
                streamProps = {streamConfig, streamSource}
                AppStreamer.connect(streamProps)
                .then((result: StreamEvent) => {
                    if (connectionIdRef.current === currentConnectionId) {
                        console.info('Connection successful:', result);
                    }
                })
                .catch((error: StreamEvent) => {
                    if (connectionIdRef.current === currentConnectionId) {
                        console.error('Connection failed:', error);
                    }
                });
            }
            catch (error) {
                console.error('Connection setup error:', error);
            }
        };
        
        const startConnectTimeout = () => {
            if (connectTimeoutRef.current) {
                window.clearTimeout(connectTimeoutRef.current);
            }
            connectTimeoutRef.current = window.setTimeout(() => {
                if (connectionIdRef.current !== currentConnectionId) return;
                if (streamReady) return;
                if (connectRetryRef.current >= MAX_CONNECT_RETRIES) return;
                connectRetryRef.current += 1;
                safeTerminateStream();
                setReconnectNonce((value) => value + 1);
            }, CONNECT_TIMEOUT_MS);
        };

        connectWithDelay();
        startConnectTimeout();

        return () => {
            if (connectionIdRef.current === currentConnectionId) {
                connectionIdRef.current = `cancelled_${currentConnectionId}`;
            }
            if (connectTimeoutRef.current) {
                window.clearTimeout(connectTimeoutRef.current);
                connectTimeoutRef.current = null;
            }
            safeTerminateStream();
        };
    }, [sessionId, backendUrl, signalingserver, signalingport, mediaserver, mediaport, accessToken, desiredResolution, reconnectNonce]);

    useEffect(() => {
        if (!streamReady) return;
        if (connectTimeoutRef.current) {
            window.clearTimeout(connectTimeoutRef.current);
            connectTimeoutRef.current = null;
        }
        // GFN player extras
        const gfnPlayer = document.getElementById("gfn-stream-player-video") as HTMLVideoElement | null;
        if (gfnPlayer) {
            gfnPlayer.tabIndex = -1;
            gfnPlayer.playsInline = true;
            gfnPlayer.muted = true;
            gfnPlayer.play().catch(() => {});
        }
        // Ensure the direct video element can receive focus for keyboard events
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (video) {
            try { (video as any).tabIndex = 0; } catch {}
            try { video.focus(); } catch {}
            try {
                video.play().catch((e) => console.warn('[stream] video.play() after start:', e));
            } catch {}
        }

        // Log remote video stream dimensions (videoWidth / videoHeight = actual decoded stream size)
        const logRemoteVideoDimensions = () => {
            const el = document.getElementById('remote-video') as HTMLVideoElement | null;
            const w = el?.videoWidth;
            const h = el?.videoHeight;
            console.log('[stream] remote-video dimensions:', { videoWidth: w, videoHeight: h });
        };
        logRemoteVideoDimensions();
        const t1 = window.setTimeout(logRemoteVideoDimensions, 500);
        const t2 = window.setTimeout(logRemoteVideoDimensions, 2000);
        return () => {
            window.clearTimeout(t1);
            window.clearTimeout(t2);
        };
    }, [streamReady]);

    // After resolution sync the <video> becomes visible; some browsers need an explicit play()
    // when tracks attach or when the element was hidden (avoids a stuck black frame).
    useEffect(() => {
        if (StreamConfig.source === 'gfn') return;
        if (!streamReady || !resolutionSynced) return;
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;
        const tryPlay = () => {
            void video.play().catch((e) => console.warn('[stream] video.play() after sync:', e));
        };
        tryPlay();
        video.addEventListener('loadeddata', tryPlay);
        video.addEventListener('canplay', tryPlay);
        return () => {
            video.removeEventListener('loadeddata', tryPlay);
            video.removeEventListener('canplay', tryPlay);
        };
    }, [streamReady, resolutionSynced]);

    // No pointer/keyboard lock; inputs remain free for desktop/mobile

    const onStart = (message: any) => {
        if (message.action === 'start' && message.status === 'success') {
            console.info('streamReady');
            setStreamReady(true);
        }

        if (message.status === "error" && StreamConfig.source === "stream")
        {
            console.log(message.info);
            alert(message.info);
            onStreamFailed();
            return;
        }
    }

    const onUpdate = (message: any) => {
        try {
            if (message.action === 'authUser' && message.status === 'success') {
                onLoggedIn(message.info);
            }
        } catch (error) {
            console.error(message);
        }
    }

    const onCustomEvent = (message: any) => {
        try {
            if (message?.event_type !== 'uiInteractionBoxesUpdate' && message?.event_type !== 'birdEyeRouteOverlay') {
                console.log('onCustomEvent received:', message);
            }
        } catch {}
        // Handle only non-input events (weather, interactions, etc.)
        // Movement is handled automatically by AppStreamer → WebRTC → carb.input
        try {
            handleCustomEvent(message);
        } catch {}
        // Events 2.0 messages from Kit are automatically forwarded via omni.kit.livestream.messaging
    }

    // Send custom messages via AppStreamer (Events 2.0 in Omniverse 109.0.2)
    const sendCustomMessage = (eventType: string, payload: any) => {
        if (isViewer) return;
        try {
            const message = {
                event_type: eventType,
                payload: payload || {}
            };
            AppStreamer.sendMessage(message);
        } catch (error) {
            console.warn('Failed to send custom message:', error);
        }
    };

    useEffect(() => {
        setMessageSender(sendCustomMessage);
        return () => setMessageSender(null);
    }, [streamReady]);

    // Pointer gesture handler: tap = pick request, hold+drag = touch look (camera rotation).
    // Works with both mouse (left button) and touch for mobile-first UX.
    // Bird-eye-only: a 2-finger pinch drives birdEyeZoomLevel (Kit-side
    // session-layer focal length override), and the wheel does the same on
    // desktop. While pinch is active, single-finger drag-pan is suppressed.
    useEffect(() => {
        if (!streamReady || isViewer) return;

        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;

        const DRAG_THRESHOLD_PX = 8;
        // Match BirdEyeZoomService.{MIN,MAX}_LEVEL — keep these in sync.
        const ZOOM_MIN = 1.0;
        const ZOOM_MAX = 4.0;
        const ZOOM_WHEEL_STEP = 0.12;
        // Bird-eye rotation sensitivity. Mouse: 0.4°/px feels like a
        // standard 3D viewport tumble. Touch twist is 1:1 because the
        // gesture itself already provides degrees.
        const ROTATE_DEG_PER_PX = 0.4;
        let activePointerId: number | null = null;
        let startX = 0;
        let startY = 0;
        let lastX = 0;
        let lastY = 0;
        let isDragging = false;
        // True when the active pointer is a bird-eye rotation drag
        // (middle mouse OR Shift+left mouse) rather than a pan/touch-look.
        let isRotateDrag = false;

        // Multi-touch pinch + twist tracking (bird-eye only).
        // ``pinchPointers`` is iterated in insertion order so [first, second]
        // is stable across pointermove events — required for a meaningful
        // angle delta on the twist channel.
        const pinchPointers = new Map<number, { x: number; y: number }>();
        let pinchActive = false;
        let pinchStartDist = 0;
        let pinchStartLevel = 1.0;
        let zoomLevel = 1.0;
        // Twist tracks the previous frame's angle so we send the
        // *delta* (not the absolute angle) per pointermove. Reset on
        // every pinch promotion so a brand-new gesture starts at 0.
        let twistLastAngleRad: number | null = null;

        const sendZoomLevel = (level: number) => {
            const clamped = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, level));
            if (Math.abs(clamped - zoomLevel) < 0.01) return;
            zoomLevel = clamped;
            try {
                sendCustomMessage('birdEyeZoomLevel', { level: clamped });
            } catch {}
        };

        // Bird-eye yaw delta — fires for mouse drag and two-finger twist.
        // Kit-side ``BirdEyeYawService`` accumulates and writes to the
        // camera's local RotateXYZ.z. Sub-degree noise is dropped to keep
        // the data channel quiet while a finger is "still".
        const sendYawDelta = (deltaDeg: number) => {
            if (!isBirdEye) return;
            if (!isFinite(deltaDeg) || Math.abs(deltaDeg) < 0.05) return;
            try {
                sendCustomMessage('birdEyeYawDelta', { deltaDeg });
            } catch {}
        };

        // Signed angle of the line from ``a`` to ``b`` in *screen* coords.
        // Screen Y grows downward, so we negate Y to give a CCW-positive
        // mathematical angle that matches the user's intuition: rotating
        // the two-finger line clockwise on the screen produces a negative
        // delta which Kit applies as a negative camera-Z yaw — visually
        // the map rotates clockwise (mobile-map convention).
        const angleBetweenRad = (
            a: { x: number; y: number },
            b: { x: number; y: number },
        ) => Math.atan2(-(b.y - a.y), b.x - a.x);

        // Map a screen rotation delta into the shortest signed yaw delta.
        // Without this, crossing the ±π discontinuity would emit a ~360°
        // spike that snaps the camera around.
        const wrapAngle = (a: number) => {
            while (a > Math.PI) a -= 2 * Math.PI;
            while (a < -Math.PI) a += 2 * Math.PI;
            return a;
        };

        const handlePointerDown = (evt: PointerEvent) => {
            // Bird-eye rotation channel — middle mouse button (button 1)
            // OR Shift + left-mouse button. The latter is a fallback for
            // trackpads and laptops without a discrete middle button.
            // Both are mouse-only; touch uses two-finger twist below.
            const isRotateButton =
                isBirdEye &&
                evt.pointerType === 'mouse' &&
                (evt.button === 1 || (evt.button === 0 && evt.shiftKey));
            if (isRotateButton) {
                if (activePointerId !== null) return;
                evt.preventDefault();
                activePointerId = evt.pointerId;
                startX = lastX = evt.clientX;
                startY = lastY = evt.clientY;
                isDragging = true;          // skip the tap threshold — rotation has no tap meaning
                isRotateDrag = true;
                try { video.setPointerCapture(evt.pointerId); } catch {}
                return;
            }

            if (evt.button !== 0) return;
            // Track every pointer for pinch detection (bird-eye only).
            if (isBirdEye && (evt.pointerType === 'touch' || evt.pointerType === 'pen')) {
                pinchPointers.set(evt.pointerId, { x: evt.clientX, y: evt.clientY });
                if (pinchPointers.size === 2) {
                    // Promote to pinch+twist — abandon any in-flight drag/tap.
                    pinchActive = true;
                    isDragging = false;
                    activePointerId = null;
                    const pts = Array.from(pinchPointers.values());
                    const dx = pts[0].x - pts[1].x;
                    const dy = pts[0].y - pts[1].y;
                    pinchStartDist = Math.max(1, Math.hypot(dx, dy));
                    pinchStartLevel = zoomLevel;
                    twistLastAngleRad = angleBetweenRad(pts[0], pts[1]);
                    evt.preventDefault();
                    return;
                }
            }
            if (activePointerId !== null) return;
            evt.preventDefault();
            activePointerId = evt.pointerId;
            startX = lastX = evt.clientX;
            startY = lastY = evt.clientY;
            isDragging = false;
            isRotateDrag = false;
            video.setPointerCapture(evt.pointerId);
        };

        const handlePointerMove = (evt: PointerEvent) => {
            // Pinch + twist update: any tracked pointer moving while pinch is active.
            if (pinchActive && pinchPointers.has(evt.pointerId)) {
                pinchPointers.set(evt.pointerId, { x: evt.clientX, y: evt.clientY });
                if (pinchPointers.size >= 2) {
                    const pts = Array.from(pinchPointers.values()).slice(0, 2);
                    const dx = pts[0].x - pts[1].x;
                    const dy = pts[0].y - pts[1].y;
                    const dist = Math.max(1, Math.hypot(dx, dy));
                    sendZoomLevel(pinchStartLevel * (dist / pinchStartDist));
                    // Twist: incremental angle delta between successive frames.
                    const angle = angleBetweenRad(pts[0], pts[1]);
                    if (twistLastAngleRad !== null) {
                        const dRad = wrapAngle(angle - twistLastAngleRad);
                        sendYawDelta((dRad * 180) / Math.PI);
                    }
                    twistLastAngleRad = angle;
                    evt.preventDefault();
                }
                return;
            }
            if (evt.pointerId !== activePointerId) return;
            evt.preventDefault();

            const dx = evt.clientX - lastX;
            const dy = evt.clientY - lastY;
            lastX = evt.clientX;
            lastY = evt.clientY;

            // Bird-eye rotation drag (middle mouse / Shift+LMB) —
            // horizontal motion drives yaw; vertical is intentionally
            // ignored (yaw-only spec). Sign matches the bird-eye
            // drag-pan "grab the world" convention: dragging RIGHT
            // rotates the camera LEFT so the world swings right under
            // the cursor (consistent with how the pan branch inverts
            // touch deltas in PlayerInputController).
            if (isRotateDrag) {
                sendYawDelta(dx * ROTATE_DEG_PER_PX);
                return;
            }

            if (!isDragging) {
                const totalDx = evt.clientX - startX;
                const totalDy = evt.clientY - startY;
                if (Math.sqrt(totalDx * totalDx + totalDy * totalDy) > DRAG_THRESHOLD_PX) {
                    isDragging = true;
                } else {
                    return;
                }
            }

            if (vertexDragActive) {
                sendCustomMessage('usdEdit.dragVertex', { dx, dy });
                return;
            }

            const sx = invertTouchLook ? -dx : dx;
            const sy = invertTouchLook ? -dy : dy;

            if (activeFixedCamera && activeFixedCamera.startsWith('placed_cam_')) {
                sendCustomMessage('placedCameraRotate', { cameraId: activeFixedCamera, deltaYaw: -sx * 0.15, deltaPitch: -sy * 0.15 });
                return;
            }

            if (activeFixedCamera) return;

            sendCustomMessage('touchLookDelta', { dx: sx, dy: sy });
        };

        const handlePointerUp = (evt: PointerEvent) => {
            // Clean up pinch tracking first. Only suppress the normal tap/drag
            // path if this pointer was part of an *active* pinch — a single
            // tracked finger that never promoted to pinch must still dispatch
            // its tap/click (otherwise bird-eye pin + drag-pan break on touch).
            const wasTrackedForPinch = pinchPointers.delete(evt.pointerId);
            const endedPinch = wasTrackedForPinch && pinchActive;
            if (pinchPointers.size < 2) {
                pinchActive = false;
                twistLastAngleRad = null;
            }
            if (endedPinch) {
                return;
            }
            if (evt.pointerId !== activePointerId) return;
            const wasDragging = isDragging;
            const wasRotateDrag = isRotateDrag;
            activePointerId = null;
            isDragging = false;
            isRotateDrag = false;
            try { video.releasePointerCapture(evt.pointerId); } catch {}

            // Rotation drag never produces a tap — bail before the
            // pick-request branch below, which would otherwise fire a
            // navigation pick when the user releases the middle mouse
            // button or Shift+LMB.
            if (wasRotateDrag) return;
            if (wasDragging) return;

            // Quick tap — send pick request (NDC for object-fit: cover)
            const rect = video.getBoundingClientRect();
            const videoW = video.videoWidth || 1920;
            const videoH = video.videoHeight || 1080;
            const elementAspect = rect.width / rect.height;
            const videoAspect = videoW / videoH;

            // With cover the video fills the element and overflows on one axis.
            let videoDisplayW: number, videoDisplayH: number;
            if (elementAspect > videoAspect) {
                videoDisplayW = rect.width;
                videoDisplayH = rect.width / videoAspect;
            } else {
                videoDisplayH = rect.height;
                videoDisplayW = rect.height * videoAspect;
            }

            const videoLeft = rect.left - (videoDisplayW - rect.width) / 2;
            const videoTop = rect.top - (videoDisplayH - rect.height) / 2;

            const xInVideo = Math.min(Math.max(startX - videoLeft, 0), videoDisplayW);
            const yInVideo = Math.min(Math.max(startY - videoTop, 0), videoDisplayH);
            const ndcX = (xInVideo / videoDisplayW) * 2 - 1;
            const ndcY = 1 - (yInVideo / videoDisplayH) * 2;

            const isViewingPlacedCam = activeFixedCamera && activeFixedCamera.startsWith('placed_cam_');

            try {
                const base = `${Date.now()}_${Math.random().toString(16).slice(2)}`;
                if (usdEditIntent) {
                    sendCustomMessage("younite.pick.request", {
                        requestId: `usdEdit_${base}`, intent: usdEditIntent, ndcX, ndcY,
                    });
                } else if (nextClickPlacesCamera) {
                    sendCustomMessage("younite.pick.request", {
                        requestId: `cam_${base}`, intent: "cameraPlacement", ndcX, ndcY,
                        cameraYaw: 0, cameraPitch: -15,
                    });
                    onCameraClickConsumed?.();
                } else if (isViewingPlacedCam) {
                    // No navigation/picking while viewing through a placed camera
                } else if (nextClickPlacesMarker || nextClickPlacesIncident) {
                    if (nextClickPlacesMarker) {
                        sendCustomMessage("younite.pick.request", { requestId: `marker_${base}`, intent: "marker", ndcX, ndcY });
                        onMarkerClickConsumed?.();
                    }
                    if (nextClickPlacesIncident) {
                        const sizeLookup: Record<string, { width: number; depth: number }> = {
                            '1x1': { width: 100, depth: 100 },
                            '2x2': { width: 200, depth: 200 },
                            '2x1': { width: 200, depth: 100 },
                        };
                        const dims = sizeLookup[incidentSizePreset] || sizeLookup['1x1'];
                        sendCustomMessage("younite.pick.request", {
                            requestId: `incident_${base}`, intent: "incident", ndcX, ndcY,
                            incidentWidth: dims.width, incidentDepth: dims.depth,
                            incidentShape: incidentShape,
                        });
                        onIncidentClickConsumed?.();
                    }
                } else if (osmNavigateActive) {
                    sendCustomMessage("younite.pick.request", {
                        requestId: `osmnav_${base}`,
                        intent: "osmNavigate",
                        ndcX,
                        ndcY,
                    });
                } else if (osmRouteOverlayActive && pointClickEnabled && !isBirdEye) {
                    sendCustomMessage("younite.pick.request", {
                        requestId: `osmrouteoverlay_${base}`,
                        intent: "osmRouteOverlayMarker",
                        ndcX,
                        ndcY,
                        allowNavigation: true,
                    });
                } else if (isBirdEye) {
                    // Pin-anywhere on the bird-eye map. Kit decides whether
                    // the click landed inside the navmesh (snap to nearest
                    // waypoint / spawn point) or outside (OSM bridge), and
                    // replies with `birdEyePinSheet` to open the sheet.
                    //
                    // Suppress while a route polyline is already drawn —
                    // the directions panel is locked to its target so
                    // re-pinning would silently mutate the active route
                    // (closest-waypoint snap) without any visible effect.
                    if (birdEyeRouteActive) {
                        return;
                    }
                    sendCustomMessage("younite.pick.request", {
                        requestId: `bep_${base}`,
                        intent: "birdEyePin",
                        ndcX,
                        ndcY,
                    });
                } else {
                    sendCustomMessage("younite.pick.request", {
                        requestId: `pc_${base}`,
                        intent: "pointClick",
                        ndcX,
                        ndcY,
                        allowNavigation: pointClickEnabled,
                    });
                }
            } catch (error) {
                console.warn('Failed to send pick request:', error);
            }
        };

        const handlePointerCancel = (evt: PointerEvent) => {
            pinchPointers.delete(evt.pointerId);
            if (pinchPointers.size < 2) {
                pinchActive = false;
                twistLastAngleRad = null;
            }
            if (evt.pointerId !== activePointerId) return;
            activePointerId = null;
            isDragging = false;
            isRotateDrag = false;
            try { video.releasePointerCapture(evt.pointerId); } catch {}
        };

        const handleWheel = (evt: WheelEvent) => {
            if (!isBirdEye) return;
            evt.preventDefault();
            // Wheel up (deltaY < 0) = zoom in. Trackpad pinch on macOS surfaces
            // as ctrlKey + wheel — give it a finer step so it doesn't snap.
            const stepScale = evt.ctrlKey ? 0.4 : 1.0;
            const sign = evt.deltaY < 0 ? 1 : -1;
            sendZoomLevel(zoomLevel + sign * ZOOM_WHEEL_STEP * stepScale);
        };

        video.addEventListener('pointerdown', handlePointerDown);
        video.addEventListener('pointermove', handlePointerMove);
        video.addEventListener('pointerup', handlePointerUp);
        video.addEventListener('pointercancel', handlePointerCancel);
        video.addEventListener('wheel', handleWheel, { passive: false });

        return () => {
            video.removeEventListener('pointerdown', handlePointerDown);
            video.removeEventListener('pointermove', handlePointerMove);
            video.removeEventListener('pointerup', handlePointerUp);
            video.removeEventListener('pointercancel', handlePointerCancel);
            video.removeEventListener('wheel', handleWheel);
        };
    }, [streamReady, isViewer, nextClickPlacesMarker, nextClickPlacesIncident, nextClickPlacesCamera, incidentSizePreset, incidentShape, onMarkerClickConsumed, onIncidentClickConsumed, onCameraClickConsumed, pointClickEnabled, osmNavigateActive, isBirdEye, birdEyeRouteActive, activeFixedCamera, invertTouchLook, usdEditIntent, vertexDragActive]);

    // ui.ready is sent by handleStreamStarted (useStreamConnection) when onStarted()
    // fires below. Do NOT send a second ui.ready here — each reconnection (e.g. resize)
    // would double-count toward the Kit-side streaming watchdog threshold (5 in 30s).

    // Resolution sync: push the browser's aligned resolution to Kit once connected.
    // The livestream app's resizeAppWindow handles the actual renderer resize; the
    // changeResolutionRequest is belt-and-suspenders confirmation via our ResolutionService.
    // Viewers skip — they observe the host's framebuffer as-is.
    useEffect(() => {
        if (!streamReady) return;

        if (isViewer) {
            setResolutionSynced(true);
            startedRef.current = true;
            onStarted();
            return;
        }

        onLoadingStatus?.(`Syncing resolution to ${desiredResolution.width}×${desiredResolution.height}…`);

        const t1 = window.setTimeout(() => {
            console.log(`[resolution] pushing ${desiredResolution.width}x${desiredResolution.height} to Kit`);
            sendCustomMessage('changeResolutionRequest', {
                width: desiredResolution.width,
                height: desiredResolution.height,
            });
        }, 50);

        // First sync: wait for Kit renderer to apply before showing stream
        if (!startedRef.current) {
            const t2 = window.setTimeout(() => {
                console.log(`[resolution] synced ${desiredResolution.width}x${desiredResolution.height}`);
                startedRef.current = true;
                resizeReconnectingRef.current = false;
                setResolutionSynced(true);
                onStarted();
            }, 400);
            return () => { window.clearTimeout(t1); window.clearTimeout(t2); };
        }

        return () => window.clearTimeout(t1);
    }, [streamReady, desiredResolution]);

    // Reconnect at the new aligned resolution when the browser viewport changes.
    // The NVST encoder max is set at connect time — resize requires a fresh connection
    // so the livestream app's resizeAppWindow sets the Kit renderer to the new size.
    //
    // A cooldown prevents rapid orientation flips from flooding Kit with ui.ready
    // messages (each reconnect sends one). The Kit-side streaming watchdog resets
    // all livestream extensions if 5+ ui.ready arrive within 30s, so we cap
    // reconnection frequency. If a resize fires during cooldown it is deferred
    // and applied once the cooldown expires.
    useEffect(() => {
        if (isViewer) return;

        let debounceTimer: number | null = null;

        const applyResize = () => {
            const next = getAlignedResolution(window.innerWidth, window.innerHeight);
            setDesiredResolution((prev) => {
                if (prev.width === next.width && prev.height === next.height) {
                    resizeReconnectingRef.current = false;
                    setResolutionSynced(true);
                    return prev;
                }
                lastResizeReconnectRef.current = Date.now();
                console.log(`[resolution] viewport changed: ${prev.width}x${prev.height} -> ${next.width}x${next.height}`);
                onLoadingStatus?.(`Resolution changed to ${next.width}×${next.height}, reconnecting…`);
                return next;
            });
        };

        const handleResize = () => {
            const next = getAlignedResolution(window.innerWidth, window.innerHeight);
            const cur = desiredResolutionRef.current;
            if (next.width !== cur.width || next.height !== cur.height) {
                resizeReconnectingRef.current = true;
                setResolutionSynced(false);
            }

            if (debounceTimer) window.clearTimeout(debounceTimer);
            debounceTimer = window.setTimeout(() => {
                const elapsed = Date.now() - lastResizeReconnectRef.current;
                if (elapsed < RESIZE_RECONNECT_COOLDOWN_MS) {
                    if (deferredResizeRef.current) window.clearTimeout(deferredResizeRef.current);
                    deferredResizeRef.current = window.setTimeout(applyResize, RESIZE_RECONNECT_COOLDOWN_MS - elapsed);
                    return;
                }
                applyResize();
            }, ORIENTATION_DEBOUNCE_MS);
        };

        window.addEventListener('resize', handleResize);
        window.addEventListener('orientationchange', handleResize);

        return () => {
            window.removeEventListener('resize', handleResize);
            window.removeEventListener('orientationchange', handleResize);
            if (debounceTimer) window.clearTimeout(debounceTimer);
            if (deferredResizeRef.current) window.clearTimeout(deferredResizeRef.current);
        };
    }, []);


    const source = StreamConfig.source;

    if (source === 'gfn') {
        return (
            <div
                id="view"
                style={{
                    backgroundColor: streamReady ? 'white': '#dddddd',
                    display: 'flex', justifyContent: 'space-between',
                    height: "100%",
                    width: "100%",
                    ...style
                }}
            />
        );
    } else if (source === 'local' || source === 'stream') {
        const showStream = streamReady && resolutionSynced;
        const resolutionAdjusting = !showStream && resizeReconnectingRef.current;
        return (
            <>
            {resolutionAdjusting && (
                <LoadingScreen message={t('loading.readjustingResolution')} />
            )}
            <div
                key={'stream-canvas'}
                id={'main-div'}
                className="stream-main-div"
                style={{
                    backgroundColor: showStream ? 'transparent' : '#dddddd',
                    visibility: showStream ? 'visible' : 'hidden',
                    ...style
                }}
            >
                <video
                    key={'video-canvas'}
                    id={'remote-video'}
                    style={{
                        position: 'absolute',
                        left: 0,
                        top: 0,
                        width: '100%',
                        height: '100%',
                        objectFit: 'cover',
                        objectPosition: 'center',
                        touchAction: 'none',
                        zIndex: 0,
                    }}
                    tabIndex={-1}
                    playsInline muted
                    autoPlay
                    draggable={false}
                />
                {!isViewer && <BirdEyeRouteOverlay />}
                <audio id="remote-audio" muted></audio>
                <h3 style={{ visibility: 'hidden' }} id="message-display">...</h3>

                {isViewer && (
                    <div className="viewer-overlay" />
                )}

                {!isViewer && seatArrivalCelebrationVisible && (
                    <div className="stream-seat-arrival-celebration" aria-hidden="true">
                        <img
                            src={seatArrivalCelebrationImg}
                            alt=""
                            draggable={false}
                        />
                    </div>
                )}

                {!isViewer && seatArrivalCelebrationVisible && seatArrivalLabel && (
                    <div className="stream-seat-nav-info">
                        <div className="stream-seat-nav-info__shell">
                            <div className="stream-seat-nav-info__route-row">
                                <div className="stream-seat-nav-info__header-row">
                                    <div className="stream-seat-nav-info__title-block">
                                        <FlagPennantIcon className="stream-seat-nav-info__route-flag" />
                                        <div className="cu-seat-panel__status">
                                            {formatSeatLabel(seatArrivalLabel, t)}
                                        </div>
                                    </div>
                                    <div className="stream-seat-nav-info__actions">
                                        <button
                                            type="button"
                                            className={`stream-seat-nav-info__speaker${
                                                seatRouteStreamAudioMuted
                                                    ? ' stream-seat-nav-info__speaker--muted'
                                                    : ''
                                            }`}
                                            aria-label={
                                                seatRouteStreamAudioMuted
                                                    ? t('seat.unmuteAudio')
                                                    : t('seat.muteAudio')
                                            }
                                            onClick={() => {
                                                const a = document.getElementById(
                                                    'remote-audio',
                                                ) as HTMLAudioElement | null;
                                                if (!a) return;
                                                a.muted = !a.muted;
                                                setSeatRouteStreamAudioMuted(a.muted);
                                            }}
                                        >
                                            <img
                                                src={
                                                    seatRouteStreamAudioMuted
                                                        ? speakerSimpleHighMutedSvg
                                                        : speakerSimpleHighActiveSvg
                                                }
                                                alt=""
                                                className="stream-seat-nav-info__speaker-icon"
                                                width={20}
                                                height={20}
                                                draggable={false}
                                            />
                                        </button>
                                        <button
                                            type="button"
                                            className="stream-seat-nav-info__close"
                                            title={t('seat.dismissArrival')}
                                            aria-label={t('seat.dismissArrival')}
                                            onClick={() => onArrivalDismiss?.()}
                                        >
                                            <StreamCloseXIcon className="stream-seat-nav-info__close-icon" />
                                        </button>
                                    </div>
                                </div>
                                <div className="stream-seat-nav-info__arrival-pill">
                                    {t('seat.arrived')}
                                </div>
                            </div>
                        </div>
                    </div>
                )}

                {!isViewer && poiArrivalVisible && poiArrivalLabel && (
                    <div className="stream-seat-nav-info">
                        <div className="stream-seat-nav-info__shell">
                            <div className="stream-seat-nav-info__route-row">
                                <div className="stream-seat-nav-info__header-row">
                                    <div className="stream-seat-nav-info__title-block">
                                        <FlagPennantIcon className="stream-seat-nav-info__route-flag" />
                                        <div className="cu-seat-panel__status">
                                            {poiArrivalLabel}
                                        </div>
                                    </div>
                                    <div className="stream-seat-nav-info__actions">
                                        <button
                                            type="button"
                                            className={`stream-seat-nav-info__speaker${
                                                seatRouteStreamAudioMuted
                                                    ? ' stream-seat-nav-info__speaker--muted'
                                                    : ''
                                            }`}
                                            aria-label={
                                                seatRouteStreamAudioMuted
                                                    ? t('seat.unmuteAudio')
                                                    : t('seat.muteAudio')
                                            }
                                            onClick={() => {
                                                const a = document.getElementById(
                                                    'remote-audio',
                                                ) as HTMLAudioElement | null;
                                                if (!a) return;
                                                a.muted = !a.muted;
                                                setSeatRouteStreamAudioMuted(a.muted);
                                            }}
                                        >
                                            <img
                                                src={
                                                    seatRouteStreamAudioMuted
                                                        ? speakerSimpleHighMutedSvg
                                                        : speakerSimpleHighActiveSvg
                                                }
                                                alt=""
                                                className="stream-seat-nav-info__speaker-icon"
                                                width={20}
                                                height={20}
                                                draggable={false}
                                            />
                                        </button>
                                        <button
                                            type="button"
                                            className="stream-seat-nav-info__close"
                                            title={t('seat.dismissArrival')}
                                            aria-label={t('seat.dismissArrival')}
                                            onClick={() => onPoiArrivalDismiss?.()}
                                        >
                                            <StreamCloseXIcon className="stream-seat-nav-info__close-icon" />
                                        </button>
                                    </div>
                                </div>
                                <div className="stream-seat-nav-info__arrival-pill">
                                    {t('seat.arrived')}
                                </div>
                            </div>
                        </div>
                    </div>
                )}

                {!isViewer && !seatArrivalCelebrationVisible && !poiArrivalVisible && (
                    <>
                        <InteractionButtons
                            isActive={streamReady}
                            onCustomEvent={handleCustomEvent}
                        />
                        <ChatWidget isActive={streamReady} onCustomEvent={handleCustomEvent} />
                    </>
                )}

                {seatNavigationOverlay && !isViewer && !seatArrivalCelebrationVisible && !poiArrivalVisible && (
                    <>
                        <div className="stream-seat-nav-info">
                            <div className="stream-seat-nav-info__shell">
                                <div className="stream-seat-nav-info__route-row">
                                    <div className="stream-seat-nav-info__header-row">
                                        <div className="stream-seat-nav-info__title-block">
                                            <FlagPennantIcon className="stream-seat-nav-info__route-flag" />
                                            <div className="cu-seat-panel__status">
                                                {seatNavigationOverlay.displayLabel ??
                                                    formatSeatLabel(seatNavigationOverlay.seatLabel, t)}
                                            </div>
                                        </div>
                                        <div className="stream-seat-nav-info__actions">
                                            <button
                                                type="button"
                                                className={`stream-seat-nav-info__speaker${
                                                    seatRouteStreamAudioMuted
                                                        ? ' stream-seat-nav-info__speaker--muted'
                                                        : ''
                                                }`}
                                                aria-label={
                                                    seatRouteStreamAudioMuted
                                                        ? t('seat.unmuteAudio')
                                                        : t('seat.muteAudio')
                                                }
                                                onClick={() => {
                                                    const a = document.getElementById(
                                                        'remote-audio',
                                                    ) as HTMLAudioElement | null;
                                                    if (!a) return;
                                                    a.muted = !a.muted;
                                                    setSeatRouteStreamAudioMuted(a.muted);
                                                }}
                                            >
                                                <img
                                                    src={
                                                        seatRouteStreamAudioMuted
                                                            ? speakerSimpleHighMutedSvg
                                                            : speakerSimpleHighActiveSvg
                                                    }
                                                    alt=""
                                                    className="stream-seat-nav-info__speaker-icon"
                                                    width={20}
                                                    height={20}
                                                    draggable={false}
                                                />
                                            </button>
                                            <button
                                                type="button"
                                                className="stream-seat-nav-info__close"
                                                title={t('seat.closeSeatRoute')}
                                                aria-label={t('seat.closeSeatRoute')}
                                                onClick={() => seatNavigationOverlay.onDismiss()}
                                            >
                                                <StreamCloseXIcon className="stream-seat-nav-info__close-icon" />
                                            </button>
                                        </div>
                                    </div>
                                    <div
                                        className="stream-seat-nav-info__metrics-block"
                                        aria-live="polite"
                                        aria-atomic="false"
                                    >
                                        {(() => {
                                            const rmEnabled =
                                                seatNavigationOverlay.routeMeasureEnabled !== false;
                                            const rm = seatNavigationOverlay.routeMeasure;
                                            const hasMeasure =
                                                rmEnabled &&
                                                rm?.success &&
                                                (rm.distanceMetersBase > 0 ||
                                                    (rm.distanceMetersActual ?? 0) > 0);
                                            if (!hasMeasure || !rm) return null;
                                            const secondsLeft =
                                                rm.estimatedTimeSecondsActual ??
                                                rm.estimatedTimeSecondsBase;
                                            const metersLeft = Math.max(
                                                1,
                                                Math.round(
                                                    rm.distanceMetersActual ??
                                                        rm.distanceMetersBase,
                                                ),
                                            );
                                            return (
                                                <div className="cu-seat-panel__measure">
                                                    <div className="stream-seat-nav-info__metric-list">
                                                        <div className="stream-seat-nav-info__metric-row">
                                                            <img
                                                                src={clockSvg}
                                                                alt=""
                                                                className="stream-seat-nav-info__metric-icon"
                                                                width={16}
                                                                height={16}
                                                                draggable={false}
                                                            />
                                                            <span className="stream-seat-nav-info__metric-text">
                                                                {formatSeatNavTimeRemainingLabel(
                                                                    secondsLeft,
                                                                    t,
                                                                )}
                                                            </span>
                                                        </div>
                                                        <div className="stream-seat-nav-info__metric-row">
                                                            <img
                                                                src={mapPinSimpleAreaSvg}
                                                                alt=""
                                                                className="stream-seat-nav-info__metric-icon"
                                                                width={16}
                                                                height={16}
                                                                draggable={false}
                                                            />
                                                            <span className="stream-seat-nav-info__metric-text">
                                                                {t('seat.metersLeft', { count: metersLeft })}
                                                            </span>
                                                        </div>
                                                    </div>
                                                </div>
                                            );
                                        })()}
                                    </div>
                                    {(() => {
                                        const rmEnabled =
                                            seatNavigationOverlay.routeMeasureEnabled !== false;
                                        const rm = seatNavigationOverlay.routeMeasure;
                                        if (!rmEnabled || !rm) return null;
                                        const pillText = seatNavigationPillText(
                                            rm,
                                            t,
                                            !!seatNavigationOverlay.approachUsesGenericLabel,
                                        );
                                        if (!pillText) return null;
                                        const act = rm.navigationNextAction;
                                        const firstStep = rm.navigationSteps?.[0];
                                        const showPin =
                                            act === 'approach' ||
                                            (!act && firstStep?.action === 'approach');
                                        const iconClass = showPin
                                            ? 'stream-seat-nav-info__turns-icon'
                                            : act === 'turn_left'
                                              ? 'stream-seat-nav-info__turns-icon stream-seat-nav-info__turns-icon--mirror'
                                              : 'stream-seat-nav-info__turns-icon';
                                        return (
                                            <div
                                                className="stream-seat-nav-info__turns-hint"
                                                aria-live="polite"
                                                aria-atomic="true"
                                                aria-label={pillText}
                                            >
                                                <img
                                                    src={showPin ? mapPinSimpleAreaSvg : arrowElbowUpRightSvg}
                                                    alt=""
                                                    className={iconClass}
                                                    width={24}
                                                    height={24}
                                                    draggable={false}
                                                />
                                                <span className="stream-seat-nav-info__turns-text">
                                                    {pillText}
                                                </span>
                                            </div>
                                        );
                                    })()}
                                    <div
                                        id="stream-seat-nav-cu-controls-root"
                                        className="stream-seat-nav-info__cu-slot"
                                    />
                                </div>
                            </div>
                        </div>
                        <div className="stream-seat-nav-overlay" role="presentation">
                            <button
                                type="button"
                                className="stream-seat-nav-overlay__btn"
                                onClick={() =>
                                    seatNavigationOverlay.isMoving
                                        ? seatNavigationOverlay.onStop()
                                        : seatNavigationOverlay.onPlay()
                                }
                                title={
                                    seatNavigationOverlay.isMoving
                                        ? t('seat.pauseMovement')
                                        : t('seat.moveTo', {
                                              label:
                                                  seatNavigationOverlay.displayLabel ??
                                                  formatSeatLabel(seatNavigationOverlay.seatLabel, t),
                                          })
                                }
                                aria-label={
                                    seatNavigationOverlay.isMoving
                                        ? 'Pause navigation'
                                        : t('seat.playMoveTo', {
                                              label:
                                                  seatNavigationOverlay.displayLabel ??
                                                  formatSeatLabel(seatNavigationOverlay.seatLabel, t),
                                          })
                                }
                            >
                                <img
                                    src={seatNavigationOverlay.isMoving ? seatNavPauseIcon : seatNavPlayIcon}
                                    alt=""
                                    width={32}
                                    height={32}
                                    draggable={false}
                                    className="stream-seat-nav-overlay__icon"
                                />
                            </button>
                        </div>
                    </>
                )}
            </div>
            </>
        );
    }

    return null;
};

// Static methods for backward compatibility
(AppStream as any).sendMessage = (message: any) => {
    AppStreamer.sendMessage(message);
};

(AppStream as any).stop = () => {
    safeTerminateStream();
};

export default AppStream;
