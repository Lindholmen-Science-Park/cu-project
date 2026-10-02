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
import React, { useState, useEffect, useRef, useCallback } from 'react';
import { AppStreamer, StreamEvent, StreamProps, DirectConfig, GFNConfig, StreamType } from '@nvidia/omniverse-webrtc-streaming-library';
import StreamConfig from '../../config/stream.config.json';
import { isUserLeaveRequested, safeTerminateStream } from './streamUtils';
import { setMessageSender } from './messaging';
import './AppStream.css';
import '../cu/controls/PanelCloseButton.css';
import BirdEyeRouteOverlay from './overlays/birdEyeRoute/BirdEyeRouteOverlay';
import { ResolutionAdjustingOverlay } from './components/loading';
import AppStreamSeatOverlays from './AppStreamSeatOverlays';
import type { AppStreamCoreProps } from './appStreamTypes';
import {
    ORIENTATION_DEBOUNCE_MS,
    RESIZE_RECONNECT_COOLDOWN_MS,
    getEffectiveServer,
    getQueryStreamServer,
    getQueryMediaPort,
    getStreamConnectResolution,
    buildSignalingPath,
    shouldProxySignaling,
    isNewerIosSafari,
    streamConnectFps,
    connectTimeoutMs,
    maxConnectRetries,
    connectBackoffMs,
    formatIosStreamConnectStatus,
} from './appStreamResolution';
import { useRemoteVideoPointerGestures } from './useRemoteVideoPointerGestures';
import AccessibleStreamPointerOverlay from './overlays/accessibleStreamPointer/AccessibleStreamPointerOverlay';
import { isVisualCaptureMode } from '../../services/visualCapture';


const AppStreamCore: React.FC<AppStreamCoreProps> = ({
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
    usdEditIntent = null,
    copyLocationCoordinatesIntent = null,
    vertexDragActive = false,
    immersiveMediaOverlayOpen = false,
    accessibleStreamPointerEnabled = false,
    navTourStep = null,
    onNavTourLookDrag,
    onNavTourLookEnd,
    onNavTourMoveTap,
    positionAdjustEnabled = false,
    positionAdjustHint = '',
    onResolutionReconnect,
    sceneLoading = false,
}) => {
    const [streamReady, setStreamReady] = useState(false);
    const [resolutionSynced, setResolutionSynced] = useState(false);
    const [resolutionAdjusting, setResolutionAdjusting] = useState(false);
    const [desiredResolution, setDesiredResolution] = useState(() =>
        getStreamConnectResolution(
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
    const streamReadyRef = useRef(false);
    streamReadyRef.current = streamReady;
    const resizeReconnectingRef = useRef(false);
    /** Latest viewport size queued while initialization is in progress (not yet applied). */
    const queuedResolutionRef = useRef<{ width: number; height: number } | null>(null);
    const sceneLoadingRef = useRef(sceneLoading);
    sceneLoadingRef.current = sceneLoading;
    /** True while the tab is closing — skip auto-reconnect so Kit can free the NVST slot. */
    const pageUnloadingRef = useRef(false);
    /** Avoid re-syncing mute glyph from `#remote-audio` on every seat overlay object churn (route metrics). */
    const seatNavOverlaySeenRef = useRef(false);

    // Mobile Safari often skips React effect cleanup on tab close; force NVST terminate.
    useEffect(() => {
        const onPageHide = () => {
            pageUnloadingRef.current = true;
            console.log('[stream] pagehide/beforeunload — terminating WebRTC session');
            safeTerminateStream();
        };
        window.addEventListener('pagehide', onPageHide);
        window.addEventListener('beforeunload', onPageHide);
        return () => {
            window.removeEventListener('pagehide', onPageHide);
            window.removeEventListener('beforeunload', onPageHide);
        };
    }, []);

    const isInitializing = useCallback(
        () => !startedRef.current || sceneLoadingRef.current,
        [],
    );

    useEffect(() => {
        const active = seatNavigationOverlay != null;
        if (!active) {
            seatNavOverlaySeenRef.current = false;
            return;
        }
        if (seatNavOverlaySeenRef.current) return;
        seatNavOverlaySeenRef.current = true;
        const a = document.getElementById('remote-audio') as HTMLAudioElement | null;
        if (a) setSeatRouteStreamAudioMuted(a.muted);
    }, [seatNavigationOverlay]);

    // One-time iOS connect hint on the loading overlay (do not reset this on reconnect retries).
    useEffect(() => {
        if (!isNewerIosSafari()) return;
        onLoadingStatus?.(formatIosStreamConnectStatus(desiredResolutionRef.current));
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    useEffect(() => {
        if (isUserLeaveRequested()) return;
        if (isVisualCaptureMode()) {
            startedRef.current = true;
            setStreamReady(true);
            setResolutionSynced(true);
            onStarted?.();
            return;
        }

        const currentConnectionId = `conn_${Date.now()}_${Math.random()}`;
        connectionIdRef.current = currentConnectionId;
        connectRetryRef.current = 0;

        setStreamReady(false);
        setResolutionSynced(false);
        startedRef.current = false;
        streamReadyRef.current = false;

        safeTerminateStream();

        // When the Kit-side streaming layer restarts (e.g. watchdog recovery
        // after an incompatible browser poisoned the NVST session), the WebRTC
        // connection drops.  Reconnect automatically so the user doesn't have
        // to refresh. Skip when the tab is closing — a reconnect race leaves
        // Kit in NVST_R_BUSY and blocks the next device.
        const handleUnexpectedStop = () => {
            if (pageUnloadingRef.current || isUserLeaveRequested()) return;
            if (connectionIdRef.current !== currentConnectionId) return;
            if (!startedRef.current) return;
            console.warn('[stream] Unexpected stream stop — scheduling reconnect (delayed for NVST slot)');
            startedRef.current = false;
            setStreamReady(false);
            connectRetryRef.current = 0;
            safeTerminateStream();
            window.setTimeout(() => {
                if (pageUnloadingRef.current || isUserLeaveRequested()) return;
                setReconnectNonce((n) => n + 1);
            }, 2500);
        };

        const connectWithDelay = async () => {
            const retryCount = connectRetryRef.current;
            const delay = connectBackoffMs(reconnectNonce, retryCount);
            if (delay >= 4000) {
                onLoadingStatus?.(
                    `Waiting for Kit stream slot (${Math.round(delay / 1000)}s)…`,
                );
            }
            await new Promise(resolve => setTimeout(resolve, delay));

            if (connectionIdRef.current !== currentConnectionId) return;
            if (pageUnloadingRef.current) return;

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
                const queryServer = getQueryStreamServer();
                const server = queryServer || getEffectiveServer(StreamConfig.local.server);
                const sigPort = isViewer
                    ? (StreamConfig.local as any).spectatorSignalingPort ?? 49200
                    : StreamConfig.local.signalingPort;
                // Kit base.kit + office DNAT use UDP 49101. Library default is 47998 when
                // mediaPort is omitted — that breaks public demos (firewall has 49101-49200 only).
                const configuredMedia = isViewer
                    ? (StreamConfig.local as any).spectatorMediaPort ?? 48000
                    : StreamConfig.local.mediaPort;
                const queryMediaPort = getQueryMediaPort();
                const medPort = queryMediaPort
                    ?? (configuredMedia != null
                        ? configuredMedia
                        : (server !== '127.0.0.1' && server !== 'localhost' ? 49101 : null));
                // HTTPS public hosts (office demo / CloudFront): WSS on 443 via reverse proxy.
                // Path embeds media host + Kit signaling port for edge routing.
                const proxySignaling = shouldProxySignaling();
                streamSource = StreamType.DIRECT;
                streamConfig = {
                    videoElementId: 'remote-video',
                    audioElementId: 'remote-audio',
                    authenticate: false,
                    maxReconnects: 0,
                    signalingServer: proxySignaling ? window.location.hostname : server,
                    signalingPort: proxySignaling ? 443 : sigPort,
                    ...(proxySignaling && { signalingPath: buildSignalingPath(server, sigPort) }),
                    mediaServer: server,
                    ...(medPort != null && { mediaPort: medPort }),
                    nativeTouchEvents: !isViewer,
                    width: desiredResolution.width,
                    height: desiredResolution.height,
                    fps: streamConnectFps(),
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
                console.info(
                    `[stream] direct connect signaling=${proxySignaling ? window.location.hostname + ':443' : server + ':' + sigPort}`
                    + ` media=${server}:${medPort ?? '(library default)'}`,
                );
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
                    fps: streamConnectFps(),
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
                    if (connectionIdRef.current !== currentConnectionId) return;
                    if (pageUnloadingRef.current) return;
                    console.error('Connection failed:', error);
                    const detail = String((error as { info?: string; message?: string }).info
                        ?? (error as { message?: string }).message
                        ?? JSON.stringify(error));
                    onLoadingStatus?.(`Stream connect failed: ${detail}`);
                    // Kit single-client: previous session often leaves NVST_R_BUSY — retry with backoff.
                    const maxRetries = maxConnectRetries(true);
                    if (connectRetryRef.current >= maxRetries) {
                        onLoadingStatus?.(
                            'Stream slot busy — re-run startstream_office_demo.bat on the workstation, then refresh.',
                        );
                        return;
                    }
                    connectRetryRef.current += 1;
                    onLoadingStatus?.(
                        `Retrying connect (${connectRetryRef.current}/${maxRetries})…`,
                    );
                    safeTerminateStream();
                    setReconnectNonce((value) => value + 1);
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
            const timeoutMs = connectTimeoutMs();
            connectTimeoutRef.current = window.setTimeout(() => {
                if (connectionIdRef.current !== currentConnectionId) return;
                if (streamReadyRef.current) return;
                const maxRetries = maxConnectRetries(reconnectNonce > 0);
                if (connectRetryRef.current >= maxRetries) return;
                connectRetryRef.current += 1;
                console.warn(
                    `[stream] connect timeout (${timeoutMs}ms) — retry `
                    + `${connectRetryRef.current}/${maxRetries}`,
                );
                onLoadingStatus?.(
                    `Stream connect timeout — retry ${connectRetryRef.current}/${maxRetries}`,
                );
                safeTerminateStream();
                setReconnectNonce((value) => value + 1);
            }, timeoutMs);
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
            // Always terminate on effect teardown so Kit frees the single client slot.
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
        // Keep #remote-video out of the tab order (CU production). Dev-only WASD may focus it in StreamOnlyWindow.
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (video) {
            try {
                video.tabIndex = -1;
            } catch {
                /* ignore */
            }
            try {
                video.play().catch((e) => console.warn('[stream] video.play() after start:', e));
            } catch {
                /* ignore */
            }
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
    // iOS 18+ Safari: do NOT attach loadeddata/canplay handlers — repeated play() causes flicker.
    useEffect(() => {
        if (StreamConfig.source === 'gfn') return;
        if (!streamReady || !resolutionSynced) return;
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;
        if (isNewerIosSafari()) {
            video.setAttribute('playsinline', '');
            video.setAttribute('webkit-playsinline', '');
            void video.play().catch((e) => console.warn('[stream] iOS video.play() after sync:', e));
            return;
        }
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

    // Background / unfocused tabs: Chrome may reject autoplay or freeze the WebRTC
    // decoder. Overlay can still drop on Kit scene.loaded → black video until refresh.
    // Resume play() on focus/visibility; reconnect if frames never arrive.
    useEffect(() => {
        if (StreamConfig.source === 'gfn' || isViewer) return;
        if (!streamReady || !resolutionSynced) return;

        const ios = isNewerIosSafari();
        const videoOf = () => document.getElementById('remote-video') as HTMLVideoElement | null;
        const tryPlay = () => {
            const video = videoOf();
            if (!video) return;
            video.setAttribute('playsinline', '');
            void video.play().catch((e) => console.warn('[stream] video.play() on resume:', e));
        };

        let freezeTimer: number | null = null;
        const scheduleFreezeCheck = () => {
            if (freezeTimer) window.clearTimeout(freezeTimer);
            freezeTimer = window.setTimeout(() => {
                if (pageUnloadingRef.current) return;
                if (!streamReadyRef.current || !startedRef.current) return;
                if (isInitializing()) {
                    scheduleFreezeCheck();
                    return;
                }
                if (document.visibilityState !== 'visible') return;
                const video = videoOf();
                if (!video) return;
                if (video.paused) tryPlay();
                const noFrames = video.videoWidth === 0 || video.videoHeight === 0;
                if (!noFrames) return;
                const elapsed = Date.now() - lastResizeReconnectRef.current;
                if (elapsed < RESIZE_RECONNECT_COOLDOWN_MS) {
                    tryPlay();
                    return;
                }
                console.warn('[stream] Video frozen after tab/window resume — reconnecting');
                lastResizeReconnectRef.current = Date.now();
                startedRef.current = false;
                setStreamReady(false);
                setResolutionSynced(false);
                safeTerminateStream();
                window.setTimeout(() => {
                    if (pageUnloadingRef.current) return;
                    setReconnectNonce((n) => n + 1);
                }, 2500);
            }, 1500);
        };

        const onVisible = () => {
            if (document.visibilityState !== 'visible') return;
            tryPlay();
            scheduleFreezeCheck();
        };
        const onFocus = () => {
            tryPlay();
            scheduleFreezeCheck();
        };
        const onPause = () => {
            // iOS 18+: repeated play() from pause flickers the stream.
            if (ios) return;
            if (document.visibilityState !== 'visible') return;
            if (!streamReadyRef.current || !startedRef.current) return;
            tryPlay();
        };

        tryPlay();
        const video = videoOf();
        if (!ios) video?.addEventListener('pause', onPause);
        document.addEventListener('visibilitychange', onVisible);
        window.addEventListener('focus', onFocus);
        return () => {
            video?.removeEventListener('pause', onPause);
            document.removeEventListener('visibilitychange', onVisible);
            window.removeEventListener('focus', onFocus);
            if (freezeTimer) window.clearTimeout(freezeTimer);
        };
    }, [streamReady, resolutionSynced, isViewer, isInitializing]);

    // No pointer/keyboard lock; inputs remain free for desktop/mobile

    const onStart = (message: any) => {
        if (message.action === 'start' && message.status === 'success') {
            console.info('streamReady');
            streamReadyRef.current = true;
            setStreamReady(true);
            // Dismiss the WebRTC loading phase immediately — BootLoadingOverlay reads
            // streamReady from useStreamConnection, not this local flag.
            if (!isViewer && !startedRef.current) {
                startedRef.current = true;
                onStarted();
            }
            if (!isViewer) {
                try {
                    AppStreamer.sendMessage({ event_type: 'ui.ready', payload: {} });
                } catch (error) {
                    console.warn('[stream] early ui.ready failed:', error);
                }
            }
        }

        if (message.action === 'start' && message.status === 'error') {
            const info = String(message.info ?? message.message ?? 'unknown error');
            console.error('[stream] NVST start error:', info);
            onLoadingStatus?.(`Stream error: ${info}`);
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
        // Event logging is centralized in useCustomEventHandler (shouldLogEvent / DEBUG_VERBOSE).
        // Handle only non-input events (weather, interactions, etc.)
        // Movement is handled automatically by AppStreamer → WebRTC → carb.input
        try {
            handleCustomEvent(message);
        } catch {}
        // Events 2.0 messages from Kit are automatically forwarded via omni.kit.livestream.messaging
    }

    // Send custom messages via AppStreamer (Events 2.0 in Omniverse 109.0.2)
    const sendCustomMessage = useCallback((eventType: string, payload: any) => {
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
    }, [isViewer]);

    useEffect(() => {
        setMessageSender(sendCustomMessage);
        return () => setMessageSender(null);
    }, [streamReady, sendCustomMessage]);

    useRemoteVideoPointerGestures({
        streamReady,
        isViewer,
        sendCustomMessage,
        nextClickPlacesMarker,
        nextClickPlacesIncident,
        nextClickPlacesCamera,
        incidentSizePreset,
        incidentShape,
        onMarkerClickConsumed,
        onIncidentClickConsumed,
        onCameraClickConsumed,
        pointClickEnabled,
        osmNavigateActive,
        osmRouteOverlayActive,
        isBirdEye,
        birdEyeRouteActive,
        activeFixedCamera,
        usdEditIntent,
        copyLocationCoordinatesIntent,
        vertexDragActive,
        immersiveMediaOverlayOpen,
        pointerGesturesDisabled: accessibleStreamPointerEnabled,
        navTourStep,
        onNavTourLookDrag,
        onNavTourLookEnd,
        onNavTourMoveTap,
        positionAdjustEnabled,
        positionAdjustHint,
    });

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

        // First sync: wait for Kit renderer to apply before showing stream video
        if (!resolutionSynced) {
            const t2 = window.setTimeout(() => {
                console.log(`[resolution] synced ${desiredResolution.width}x${desiredResolution.height}`);
                resizeReconnectingRef.current = false;
                setResolutionAdjusting(false);
                setResolutionSynced(true);
            }, 400);
            return () => { window.clearTimeout(t1); window.clearTimeout(t2); };
        }

        return () => window.clearTimeout(t1);
    }, [streamReady, desiredResolution]);

    // After initialization, apply one reconnect if the viewport changed during loading.
    useEffect(() => {
        if (sceneLoading) return;

        const queued = queuedResolutionRef.current;
        if (!queued) return;
        queuedResolutionRef.current = null;

        const cur = desiredResolutionRef.current;
        if (queued.width === cur.width && queued.height === cur.height) return;

        console.log(
            `[resolution] applying final initialization size: `
            + `${cur.width}x${cur.height} -> ${queued.width}x${queued.height}`,
        );
        lastResizeReconnectRef.current = Date.now();
        resizeReconnectingRef.current = true;
        setResolutionAdjusting(true);
        setResolutionSynced(false);
        onLoadingStatus?.(`Resolution changed to ${queued.width}×${queued.height}, reconnecting…`);
        onResolutionReconnect?.();
        setDesiredResolution(queued);
    }, [sceneLoading, onLoadingStatus, onResolutionReconnect]);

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
            const next = getStreamConnectResolution(window.innerWidth, window.innerHeight);
            setDesiredResolution((prev) => {
                if (prev.width === next.width && prev.height === next.height) {
                    resizeReconnectingRef.current = false;
                    setResolutionAdjusting(false);
                    setResolutionSynced(true);
                    return prev;
                }
                lastResizeReconnectRef.current = Date.now();
                console.log(`[resolution] viewport changed: ${prev.width}x${prev.height} -> ${next.width}x${next.height}`);
                onLoadingStatus?.(`Resolution changed to ${next.width}×${next.height}, reconnecting…`);
                onResolutionReconnect?.();
                return next;
            });
        };

        const handleResize = () => {
            const next = getStreamConnectResolution(window.innerWidth, window.innerHeight);
            const cur = desiredResolutionRef.current;

            if (isInitializing()) {
                if (next.width !== cur.width || next.height !== cur.height) {
                    queuedResolutionRef.current = next;
                    console.log(
                        `[resolution] viewport ${next.width}x${next.height} `
                        + `queued during initialization (current ${cur.width}x${cur.height})`,
                    );
                }
                return;
            }

            if (next.width !== cur.width || next.height !== cur.height) {
                resizeReconnectingRef.current = true;
                setResolutionAdjusting(true);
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
        return (
            <>
            <ResolutionAdjustingOverlay active={resolutionAdjusting} />
            <div
                key={'stream-canvas'}
                id={'main-div'}
                className="stream-main-div stream-canvas-fill"
                style={{
                    backgroundColor: showStream ? 'transparent' : '#dddddd',
                    visibility: showStream ? 'visible' : 'hidden',
                    ...style
                }}
            >
                <video
                    key={'video-canvas'}
                    id={'remote-video'}
                    className={isNewerIosSafari() ? 'stream-video--ios-compat' : undefined}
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
                {!isViewer && accessibleStreamPointerEnabled && !immersiveMediaOverlayOpen && (
                    <AccessibleStreamPointerOverlay
                        enabled={accessibleStreamPointerEnabled}
                        sendCustomMessage={sendCustomMessage}
                        activeFixedCamera={activeFixedCamera}
                        isBirdEye={isBirdEye}
                        navTourStep={navTourStep}
                        onNavTourLookDrag={onNavTourLookDrag}
                        onNavTourLookEnd={onNavTourLookEnd}
                        onNavTourMoveTap={onNavTourMoveTap}
                        pickContext={{
                            nextClickPlacesMarker,
                            nextClickPlacesIncident,
                            nextClickPlacesCamera,
                            incidentSizePreset,
                            incidentShape,
                            onMarkerClickConsumed,
                            onIncidentClickConsumed,
                            onCameraClickConsumed,
                            pointClickEnabled,
                            osmNavigateActive,
                            osmRouteOverlayActive,
                            isBirdEye,
                            birdEyeRouteActive,
                            activeFixedCamera,
                            usdEditIntent,
                            copyLocationCoordinatesIntent,
                        }}
                    />
                )}
                <audio id="remote-audio" muted></audio>
                <h3 style={{ visibility: 'hidden' }} id="message-display">...</h3>

                {isViewer && (
                    <div className="viewer-overlay" />
                )}

                <AppStreamSeatOverlays
                    isViewer={!!isViewer}
                    seatRouteStreamAudioMuted={seatRouteStreamAudioMuted}
                    setSeatRouteStreamAudioMuted={setSeatRouteStreamAudioMuted}
                    seatArrivalCelebrationVisible={!!seatArrivalCelebrationVisible}
                    seatArrivalLabel={seatArrivalLabel}
                    onArrivalDismiss={onArrivalDismiss}
                    poiArrivalVisible={!!poiArrivalVisible}
                    poiArrivalLabel={poiArrivalLabel}
                    onPoiArrivalDismiss={onPoiArrivalDismiss}
                    seatNavigationOverlay={seatNavigationOverlay}
                />
            </div>
            </>
        );
    }

    return null;
};


// Static methods for backward compatibility
(AppStreamCore as any).sendMessage = (message: any) => {
    AppStreamer.sendMessage(message);
};

(AppStreamCore as any).stop = () => {
    safeTerminateStream();
};

export default AppStreamCore;
