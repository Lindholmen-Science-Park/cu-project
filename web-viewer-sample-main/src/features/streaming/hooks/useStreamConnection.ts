import { useState, useCallback, useRef, useEffect } from 'react';
import { KIT_BOOT_PHASES } from '../components/loading/loadingProgress';
import { sendMessage } from '../messaging';
import StreamConfig from '../../../config/stream.config.json';
import { isVisualCaptureMode } from '../../../services/visualCapture';
import { connectTimeoutMs, isNewerIosSafari, maxConnectRetries } from '../appStreamResolution';

function userFacingConnectTimeoutMs(): number {
    if (isNewerIosSafari()) {
        return connectTimeoutMs() * maxConnectRetries();
    }
    return 10000;
}

export interface LoadingPhase {
    phase: string;
    message: string;
}

export function useStreamConnection(userId: string | undefined, onStreamFailedProp?: () => void, isViewer = false) {
    const visualCapture = isVisualCaptureMode();
    const [streamReady, setStreamReady] = useState(visualCapture);
    const [loadingText, setLoadingText] = useState(
        visualCapture
            ? 'Visual capture'
            : StreamConfig.source === 'local'
              ? 'Connecting to local stream...'
              : `User ${userId} connecting to stream...`,
    );
    const [appStreamKey, setAppStreamKey] = useState(Date.now());
    const [sceneLoading, setSceneLoading] = useState(false);
    const [loadingPhase, setLoadingPhase] = useState<LoadingPhase>(
        visualCapture ? { phase: 'ready', message: 'Ready' } : { phase: 'idle', message: '' },
    );

    const timeoutRef = useRef<number | null>(null);
    const uiReadyRetryRef = useRef<number | null>(null);
    const sceneLoadedOnceRef = useRef(visualCapture);
    const sceneLoadingRef = useRef(false);
    sceneLoadingRef.current = sceneLoading;

    const stopUiReadyRetry = useCallback(() => {
        if (uiReadyRetryRef.current) {
            window.clearInterval(uiReadyRetryRef.current);
            uiReadyRetryRef.current = null;
        }
    }, []);

    const handleStreamStarted = useCallback(() => {
        console.log('The streaming session has started!');

        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current);
            timeoutRef.current = null;
        }

        setStreamReady(true);
        setLoadingText(`User ${userId} stream connected!`);

        if (isViewer || isVisualCaptureMode()) {
            sceneLoadedOnceRef.current = true;
            setSceneLoading(false);
            setLoadingPhase({ phase: 'ready', message: 'Ready' });
            return;
        }

        if (!sceneLoadedOnceRef.current) {
            setSceneLoading(true);
            setLoadingPhase({ phase: 'connecting', message: 'Stream connected, syncing with Kit...' });
        }

        try { sendMessage('ui.ready', {}); } catch {}
    }, [userId, isViewer]);

    const handleStreamFailed = useCallback(() => {
        console.log('Stream connection failed');

        if (timeoutRef.current) { clearTimeout(timeoutRef.current); timeoutRef.current = null; }
        stopUiReadyRetry();

        setStreamReady(false);
        setSceneLoading(false);
        setLoadingPhase({ phase: 'idle', message: '' });
        sceneLoadedOnceRef.current = false;
        setLoadingText(`User ${userId} connection failed. Cleaning up...`);

        if (onStreamFailedProp) onStreamFailedProp();

        setTimeout(() => {
            setLoadingText(`User ${userId} connection failed. Click retry to try again.`);
        }, 1000);
    }, [userId, onStreamFailedProp, stopUiReadyRetry]);

    const retryConnection = useCallback(() => {
        console.log('Manual retry connection');
        if (timeoutRef.current) { clearTimeout(timeoutRef.current); timeoutRef.current = null; }
        stopUiReadyRetry();

        setStreamReady(false);
        setLoadingText(StreamConfig.source === 'local' ? 'Retrying connection to local stream...' : `User ${userId} retrying connection to stream...`);
        setAppStreamKey((prev) => prev + 1);

        timeoutRef.current = window.setTimeout(() => {
            setLoadingText(`User ${userId} connection timeout. Please check if the stream server is running.`);
        }, userFacingConnectTimeoutMs());
    }, [userId, stopUiReadyRetry]);

    const handleRerequestSceneStatus = useCallback(() => {
        setLoadingPhase({ phase: 'waiting', message: 'Re-requesting scene status...' });
        try { sendMessage('ui.ready', {}); } catch {}
    }, []);

    const handleSceneSwitch = useCallback((sceneId: string) => {
        console.log(`Switching scene to: ${sceneId}`);
        setSceneLoading(true);
        setLoadingPhase({ phase: 'loading', message: 'Loading scene...' });
        sendMessage('switchScene', { scene: sceneId });
    }, []);

    /** Handles scene lifecycle events (scene.loading, scene.loaded, loading.phase). */
    const processSceneEvent = useCallback((event: any) => {
        try {
            if (event.event_type === 'scene.loading') {
                setSceneLoading(true);
                return true;
            }
            if (event.event_type === 'scene.loaded') {
                const isReconnect = sceneLoadedOnceRef.current;
                sceneLoadedOnceRef.current = true;
                setSceneLoading(false);
                setLoadingPhase({ phase: 'ready', message: 'Ready' });
                // Only arm entry auto-move on the first load. Resize reconnects send
                // ui.ready → Kit re-dispatches scene.loaded; re-sending autoMove: true
                // sets interactions `_auto_move_active` and stops projectables — bird-eye
                // map pins and the user-location arrow vanish until the user toggles camera.
                if (!isReconnect) {
                    sendMessage('navigationStateSet', { movementMode: 'pointClick', navigationEnabled: true, drawPath: false, autoMove: true, routeId: 'player' });
                    console.log('Default navigation state sent: point-and-click mode');
                    try { sendMessage('seatLayoutChange', { variant: '' }); } catch {}
                    try { sendMessage('seatedCrowdLayoutChange', { variant: '' }); } catch {}
                }
                // Player may have spawned inside an NPC zone before Kit/web synced.
                try { sendMessage('npcProximityRefreshRequest', {}); } catch {}
                return true;
            }
            if (event.event_type === 'loading.phase') {
                const payload = event.payload || {};
                const phase = String(payload.phase || 'idle');
                const message = String(payload.message || phase);
                setLoadingPhase({ phase, message });
                // Kit responded — data channel is bidirectional; stop periodic ui.ready retries.
                stopUiReadyRetry();
                if (phase === 'finalizing_world') {
                    setSceneLoading(true);
                }
                if (phase === 'ready') {
                    sceneLoadedOnceRef.current = true;
                    setSceneLoading(false);
                    try { sendMessage('npcProximityRefreshRequest', {}); } catch {}
                }
                return true;
            }
        } catch {}
        return false;
    }, [stopUiReadyRetry]);

    // Periodic ui.ready retry — handles late-connect scenarios where the
    // WebRTC data channel isn't ready for custom messages when the initial
    // ui.ready is sent (video stream starts before data channel is bidirectional).
    const UI_READY_RETRY_MS = 3000;
    const UI_READY_MAX_RETRIES = 20;
    const uiReadyRetryCountRef = useRef(0);

    useEffect(() => {
        if (!streamReady || !sceneLoading || isViewer) return;

        uiReadyRetryCountRef.current = 0;

        uiReadyRetryRef.current = window.setInterval(() => {
            uiReadyRetryCountRef.current += 1;
            if (uiReadyRetryCountRef.current > UI_READY_MAX_RETRIES) {
                stopUiReadyRetry();
                setLoadingPhase((p) => ({ ...p, message: 'Loading is taking longer than expected. Try "Re-request scene status" or refresh the page.' }));
                return;
            }
            console.log(`[useStreamConnection] ui.ready retry ${uiReadyRetryCountRef.current}/${UI_READY_MAX_RETRIES}`);
            setLoadingPhase((p) => {
                if (KIT_BOOT_PHASES.has(p.phase)) {
                    return p;
                }
                return {
                    phase: 'connecting',
                    message: `Syncing with Kit (${uiReadyRetryCountRef.current}/${UI_READY_MAX_RETRIES})…`,
                };
            });
            try { sendMessage('ui.ready', {}); } catch {}
        }, UI_READY_RETRY_MS);

        return () => {
            stopUiReadyRetry();
        };
    }, [streamReady, sceneLoading, isViewer, stopUiReadyRetry]);

    // Timeout on mount + cleanup
    useEffect(() => {
        if (visualCapture) return;

        timeoutRef.current = window.setTimeout(() => {
            if (!streamReady) {
                setLoadingText(`User ${userId} connection timeout. Please check if the stream server is running.`);
            }
        }, userFacingConnectTimeoutMs());

        return () => {
            if (timeoutRef.current) { clearTimeout(timeoutRef.current); timeoutRef.current = null; }
            stopUiReadyRetry();
        };
    }, [streamReady, userId, stopUiReadyRetry]);

    return {
        streamReady,
        loadingText,
        setLoadingText,
        appStreamKey,
        sceneLoading,
        sceneLoadingRef,
        loadingPhase,
        setSceneLoading,
        handleStreamStarted,
        handleStreamFailed,
        retryConnection,
        handleRerequestSceneStatus,
        handleSceneSwitch,
        processSceneEvent,
    };
}
