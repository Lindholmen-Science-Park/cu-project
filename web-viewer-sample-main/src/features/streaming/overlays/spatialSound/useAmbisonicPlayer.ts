import { useCallback, useEffect, useRef, useState } from 'react';
import omnitoneScriptUrl from 'omnitone/build/omnitone.js?url';
import type { FOARenderer, OmnitoneApi } from '../../../../types/omnitone';
import { getSharedAudioContext, unlockSharedAudioContext } from '../../audio/sharedAudioContext';

/*
 * Omnitone ships as a UMD/IIFE script with no ESM exports, so we cannot
 * `import Omnitone from 'omnitone'` (the production Rollup build rejects it).
 * Inject the bundled script once, then read the global `window.Omnitone`.
 */
let omnitonePromise: Promise<OmnitoneApi> | null = null;
function loadOmnitone(): Promise<OmnitoneApi> {
    if (window.Omnitone) return Promise.resolve(window.Omnitone);
    if (omnitonePromise) return omnitonePromise;
    omnitonePromise = new Promise<OmnitoneApi>((resolve, reject) => {
        const existing = document.querySelector(
            `script[data-omnitone="1"]`,
        ) as HTMLScriptElement | null;
        const onResolve = () => {
            if (window.Omnitone) resolve(window.Omnitone);
            else reject(new Error('Omnitone script loaded but window.Omnitone is undefined'));
        };
        if (existing) {
            existing.addEventListener('load', onResolve, { once: true });
            existing.addEventListener('error', () => reject(new Error('Omnitone script failed to load')), { once: true });
            return;
        }
        const s = document.createElement('script');
        s.src = omnitoneScriptUrl;
        s.async = true;
        s.dataset.omnitone = '1';
        s.onload = onResolve;
        s.onerror = () => reject(new Error('Omnitone script failed to load'));
        document.head.appendChild(s);
    }).catch((err) => {
        omnitonePromise = null;
        throw err;
    });
    return omnitonePromise;
}

/**
 * React hook that owns the audio graph for the Spatial Sound Overlay.
 *
 * Pipeline:
 *   fetch(url) -> ArrayBuffer -> ctx.decodeAudioData -> AudioBuffer
 *     4 channels (AmbiX FOA) -> AudioBufferSourceNode -> FOARenderer -> destination
 *     1 / 2 channels         -> AudioBufferSourceNode -> destination (no spatialization)
 *
 * `setRotation(yawDeg, pitchDeg)` rotates the sound field so the listener's
 * head tracks the same drag / device-orientation deltas that are sent to Kit
 * as `touchLookDelta`. The matrix passed to Omnitone is the **world-to-listener**
 * rotation in Three.js Y-up convention, flattened **column-major** — see the
 * comment in `buildRotationMatrix3` for the gotcha.
 */

const DEG_TO_RAD = Math.PI / 180;

export type AmbisonicPlayerApi = {
    load: (url: string) => Promise<void>;
    play: () => Promise<void>;
    pause: () => void;
    seek: (seconds: number) => void;
    setRotation: (yawDeg: number, pitchDeg: number) => void;
    isPlaying: boolean;
    currentTime: number;
    duration: number;
    isSpatial: boolean;
    isReady: boolean;
};

function buildRotationMatrix3(yawRad: number, pitchRad: number): Float32Array {
    const cy = Math.cos(yawRad);
    const sy = Math.sin(yawRad);
    const cp = Math.cos(pitchRad);
    const sp = Math.sin(pitchRad);
    // World->listener rotation = Ry(yaw) * Rx(pitch) in Three.js Y-up convention.
    // Matrix rows:
    //   row 0: [ cy,     sy*sp,   sy*cp ]
    //   row 1: [ 0,      cp,     -sp    ]
    //   row 2: [-sy,     cy*sp,   cy*cp ]
    // Omnitone reads the Float32Array as a Three.js-style column-major 3x3
    // (FOARenderer.setRotationMatrixFromCamera inverts a camera matrix and
    // feeds .elements into setRotationMatrix4, which is column-major). Flatten
    // column-by-column or the rotation comes out transposed (= inverse) and
    // listener head movement barely affects the sound field.
    return new Float32Array([
        cy,        0,    -sy,        // column 0
        sy * sp,   cp,    cy * sp,   // column 1
        sy * cp,  -sp,    cy * cp,   // column 2
    ]);
}

export function useAmbisonicPlayer(): AmbisonicPlayerApi {
    const [isPlaying, setIsPlaying] = useState(false);
    const [currentTime, setCurrentTime] = useState(0);
    const [duration, setDuration] = useState(0);
    const [isSpatial, setIsSpatial] = useState(false);
    const [isReady, setIsReady] = useState(false);

    const ctxRef = useRef<AudioContext | null>(null);
    const bufferRef = useRef<AudioBuffer | null>(null);
    const sourceRef = useRef<AudioBufferSourceNode | null>(null);
    const foaRef = useRef<FOARenderer | null>(null);
    const foaReadyRef = useRef(false);
    const pauseOffsetRef = useRef(0);
    const startCtxTimeRef = useRef(0);
    const isPlayingRef = useRef(false);
    const rafRef = useRef<number | null>(null);
    const rotYawRef = useRef(0);
    const rotPitchRef = useRef(0);
    const loadPromiseRef = useRef<Promise<void> | null>(null);

    const stopRafLoop = useCallback(() => {
        if (rafRef.current != null) {
            cancelAnimationFrame(rafRef.current);
            rafRef.current = null;
        }
    }, []);

    const tick = useCallback(() => {
        if (!isPlayingRef.current) {
            rafRef.current = null;
            return;
        }
        const ctx = ctxRef.current;
        const buf = bufferRef.current;
        if (ctx && buf) {
            const t = pauseOffsetRef.current + (ctx.currentTime - startCtxTimeRef.current);
            const clamped = Math.min(Math.max(t, 0), buf.duration);
            setCurrentTime(clamped);
        }
        rafRef.current = requestAnimationFrame(tick);
    }, []);

    const startRafLoop = useCallback(() => {
        if (rafRef.current == null) {
            rafRef.current = requestAnimationFrame(tick);
        }
    }, [tick]);

    const ensureContext = useCallback(async () => {
        if (!ctxRef.current) {
            ctxRef.current = getSharedAudioContext();
        }
        await unlockSharedAudioContext();
    }, []);

    const ensureFoa = useCallback(async () => {
        if (foaRef.current && foaReadyRef.current) return;
        const ctx = ctxRef.current!;
        const Omnitone = await loadOmnitone();
        const foa = Omnitone.createFOARenderer(ctx, { ambisonicOrder: 1 });
        await foa.initialize();
        foa.output.connect(ctx.destination);
        foaRef.current = foa;
        foaReadyRef.current = true;
        const yaw = rotYawRef.current * DEG_TO_RAD;
        const pitch = rotPitchRef.current * DEG_TO_RAD;
        foa.setRotationMatrix3(buildRotationMatrix3(yaw, pitch));
    }, []);

    const stopCurrentSource = useCallback(() => {
        const src = sourceRef.current;
        if (src) {
            src.onended = null;
            try { src.stop(); } catch { /* already stopped */ }
            try { src.disconnect(); } catch { /* already disconnected */ }
        }
        sourceRef.current = null;
    }, []);

    const load = useCallback(async (url: string) => {
        setIsReady(false);
        const loadTask = (async () => {
            await ensureContext();

            let response: Response;
            try {
                response = await fetch(url);
            } catch (err) {
                console.error('[useAmbisonicPlayer] fetch failed', err);
                return;
            }
            const arrayBuf = await response.arrayBuffer();
            const audioBuf = await ctxRef.current!.decodeAudioData(arrayBuf);

            bufferRef.current = audioBuf;
            setDuration(audioBuf.duration);
            pauseOffsetRef.current = 0;
            setCurrentTime(0);

            const channels = audioBuf.numberOfChannels;
            const spatial = channels === 4;
            setIsSpatial(spatial);
            if (spatial) {
                try {
                    await ensureFoa();
                } catch (err) {
                    console.warn('[useAmbisonicPlayer] FOA init failed, falling back to stereo', err);
                    setIsSpatial(false);
                }
            } else if (channels !== 1 && channels !== 2) {
                console.warn(`[useAmbisonicPlayer] unexpected channel count ${channels}; playing as-is without spatialization`);
            }

            setIsReady(true);
        })();
        loadPromiseRef.current = loadTask;
        await loadTask;
    }, [ensureContext, ensureFoa]);

    const play = useCallback(async () => {
        // Files can be large (100+ MB); if a user clicks the start button before
        // the fetch/decode has finished, wait for the in-flight load so we don't
        // silently no-op and leave the user staring at a stuck pause button.
        if (loadPromiseRef.current) {
            try { await loadPromiseRef.current; } catch { /* errors already logged in load */ }
        }
        const ctx = ctxRef.current;
        const buf = bufferRef.current;
        if (!ctx || !buf) return;
        await unlockSharedAudioContext();

        stopCurrentSource();

        const src = ctx.createBufferSource();
        src.buffer = buf;

        const spatial = isSpatial && foaRef.current && foaReadyRef.current;
        if (spatial) {
            // Keep the 4 channels discrete into the FOA renderer
            (src as any).channelCount = 4;
            (src as any).channelCountMode = 'explicit';
            (src as any).channelInterpretation = 'discrete';
            src.connect(foaRef.current!.input);
        } else {
            src.connect(ctx.destination);
        }

        const offset = Math.min(Math.max(pauseOffsetRef.current, 0), buf.duration);
        src.onended = () => {
            if (sourceRef.current !== src) return;
            // Natural end (we clear onended manually on pause/seek)
            sourceRef.current = null;
            isPlayingRef.current = false;
            pauseOffsetRef.current = 0;
            setIsPlaying(false);
            setCurrentTime(buf.duration);
            stopRafLoop();
        };
        src.start(0, offset);
        sourceRef.current = src;
        startCtxTimeRef.current = ctx.currentTime;
        isPlayingRef.current = true;
        setIsPlaying(true);
        startRafLoop();
    }, [isSpatial, stopCurrentSource, startRafLoop, stopRafLoop]);

    const pause = useCallback(() => {
        const ctx = ctxRef.current;
        const buf = bufferRef.current;
        if (!ctx || !buf || !isPlayingRef.current) return;
        const elapsed = ctx.currentTime - startCtxTimeRef.current;
        pauseOffsetRef.current = Math.min(Math.max(pauseOffsetRef.current + elapsed, 0), buf.duration);
        stopCurrentSource();
        isPlayingRef.current = false;
        setIsPlaying(false);
        setCurrentTime(pauseOffsetRef.current);
        stopRafLoop();
    }, [stopCurrentSource, stopRafLoop]);

    const seek = useCallback((seconds: number) => {
        const buf = bufferRef.current;
        if (!buf) return;
        const target = Math.min(Math.max(seconds, 0), buf.duration);
        const wasPlaying = isPlayingRef.current;
        if (wasPlaying) stopCurrentSource();
        isPlayingRef.current = false;
        pauseOffsetRef.current = target;
        setCurrentTime(target);
        if (wasPlaying) {
            void play();
        } else {
            setIsPlaying(false);
            stopRafLoop();
        }
    }, [play, stopCurrentSource, stopRafLoop]);

    const setRotation = useCallback((yawDeg: number, pitchDeg: number) => {
        rotYawRef.current = yawDeg;
        rotPitchRef.current = pitchDeg;
        const foa = foaRef.current;
        if (foa && foaReadyRef.current) {
            const yaw = yawDeg * DEG_TO_RAD;
            const pitch = pitchDeg * DEG_TO_RAD;
            foa.setRotationMatrix3(buildRotationMatrix3(yaw, pitch));
        }
    }, []);

    useEffect(() => {
        return () => {
            stopCurrentSource();
            stopRafLoop();
            const foa = foaRef.current;
            if (foa) {
                try { foa.output.disconnect(); } catch { /* ignore */ }
            }
            foaRef.current = null;
            foaReadyRef.current = false;
            bufferRef.current = null;
        };
    }, [stopCurrentSource, stopRafLoop]);

    return {
        load,
        play,
        pause,
        seek,
        setRotation,
        isPlaying,
        currentTime,
        duration,
        isSpatial,
        isReady,
    };
}
