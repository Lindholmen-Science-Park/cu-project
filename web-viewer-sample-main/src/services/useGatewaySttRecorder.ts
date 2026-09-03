import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
    fetchSpeechCapabilities,
    isAbortError,
    SpeechServiceClientError,
    transcribeSpeechAudio,
} from './speechService';
import { speechSttLanguageFor } from './speechLanguage';

const GATEWAY_STT_MIME_TYPES = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/ogg',
    'audio/mp4',
];

const DEFAULT_MIN_RECORDING_MS = 700;

export type GatewaySttRecorderStatus = 'idle' | 'starting' | 'recording' | 'transcribing';
export type GatewaySttRecorderErrorCode =
    | 'service_unavailable'
    | 'permission_denied'
    | 'no_speech'
    | 'busy'
    | 'recording_unsupported'
    | 'failed';

export interface GatewaySttRecorderFailureLog {
    context: string;
    requestId: string | null;
    errorCode: GatewaySttRecorderErrorCode;
    gatewayErrorCode?: string;
    httpStatus?: number;
    audioSizeBytes?: number;
}

export interface UseGatewaySttRecorderOptions {
    context: string;
    uiLanguage: string | undefined | null;
    onTranscript: (text: string) => void;
    minRecordingMs?: number;
}

function getPreferredGatewaySttMimeType(): string | undefined {
    if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') {
        return undefined;
    }
    return GATEWAY_STT_MIME_TYPES.find((mimeType) => MediaRecorder.isTypeSupported(mimeType));
}

function hasSecureRecordingContext(): boolean {
    if (typeof window === 'undefined') return false;
    if (window.isSecureContext) return true;

    const hostname = window.location.hostname;
    return hostname === 'localhost' || hostname === '127.0.0.1' || hostname === '::1' || hostname === '[::1]';
}

function isDomErrorNamed(err: unknown, names: string[]): boolean {
    return Boolean(
        err &&
        typeof err === 'object' &&
        'name' in err &&
        names.includes(String((err as { name?: string }).name || ''))
    );
}

function gatewaySttErrorCodeFor(err: unknown): GatewaySttRecorderErrorCode {
    if (isDomErrorNamed(err, ['NotAllowedError', 'PermissionDeniedError', 'SecurityError'])) {
        return 'permission_denied';
    }

    if (err instanceof SpeechServiceClientError) {
        if (err.code === 'queue_full' || err.code === 'rate_limited') return 'busy';
        if (err.code === 'vad_no_speech') return 'no_speech';
        if (
            err.code === 'network_error' ||
            err.code === 'model_unavailable' ||
            err.code === 'auth_required' ||
            err.status === 503
        ) {
            return 'service_unavailable';
        }
    }

    return 'failed';
}

function createGatewaySttRequestId(context: string): string {
    const safeContext = context.replace(/[^a-z0-9_]+/gi, '_').replace(/^_+|_+$/g, '') || 'speech';
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
        return `${safeContext}_${crypto.randomUUID()}`;
    }
    return `${safeContext}_${Date.now()}_${Math.random().toString(16).slice(2)}`;
}

function logGatewaySttFailure(details: GatewaySttRecorderFailureLog): void {
    if (typeof console === 'undefined') return;
    console.warn('[Gateway STT] transcription failed', details);
}

function currentGatewaySttRecorderStatus(ref: { current: GatewaySttRecorderStatus }): GatewaySttRecorderStatus {
    return ref.current;
}

export function useGatewaySttRecorder({
    context,
    uiLanguage,
    onTranscript,
    minRecordingMs = DEFAULT_MIN_RECORDING_MS,
}: UseGatewaySttRecorderOptions) {
    const onTranscriptRef = useRef(onTranscript);
    const uiLanguageRef = useRef(uiLanguage);
    const contextRef = useRef(context);
    const mountedRef = useRef(true);
    const statusRef = useRef<GatewaySttRecorderStatus>('idle');
    const recorderRef = useRef<MediaRecorder | null>(null);
    const chunksRef = useRef<Blob[]>([]);
    const mimeTypeRef = useRef('application/octet-stream');
    const discardStopRef = useRef(false);
    const streamRef = useRef<MediaStream | null>(null);
    const abortRef = useRef<AbortController | null>(null);
    const maxTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const minTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const startFallbackTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
    const minStopReadyRef = useRef(true);

    const [status, setStatusState] = useState<GatewaySttRecorderStatus>('idle');
    const [errorCode, setErrorCodeState] = useState<GatewaySttRecorderErrorCode | null>(null);
    const [canStop, setCanStopState] = useState(true);

    onTranscriptRef.current = onTranscript;
    uiLanguageRef.current = uiLanguage;
    contextRef.current = context;

    const setStatus = useCallback((next: GatewaySttRecorderStatus) => {
        statusRef.current = next;
        if (mountedRef.current) setStatusState(next);
    }, []);

    const setErrorCode = useCallback((next: GatewaySttRecorderErrorCode | null) => {
        if (mountedRef.current) setErrorCodeState(next);
    }, []);

    const setCanStop = useCallback((next: boolean) => {
        minStopReadyRef.current = next;
        if (mountedRef.current) setCanStopState(next);
    }, []);

    const clearTimers = useCallback(() => {
        if (maxTimerRef.current) {
            clearTimeout(maxTimerRef.current);
            maxTimerRef.current = null;
        }
        if (minTimerRef.current) {
            clearTimeout(minTimerRef.current);
            minTimerRef.current = null;
        }
        startFallbackTimersRef.current.forEach((timer) => clearTimeout(timer));
        startFallbackTimersRef.current = [];
    }, []);

    const releaseStream = useCallback(() => {
        const stream = streamRef.current;
        if (stream) {
            stream.getTracks().forEach((track) => track.stop());
            streamRef.current = null;
        }
    }, []);

    const logFailure = useCallback((details: Omit<GatewaySttRecorderFailureLog, 'context'>) => {
        logGatewaySttFailure({
            context: contextRef.current,
            ...details,
        });
    }, []);

    const clearError = useCallback(() => {
        setErrorCode(null);
    }, [setErrorCode]);

    const submitAudio = useCallback(async (blob: Blob, mimeType: string) => {
        const controller = new AbortController();
        const requestId = createGatewaySttRequestId(contextRef.current);
        abortRef.current?.abort();
        abortRef.current = controller;
        setStatus('transcribing');
        setErrorCode(null);
        setCanStop(true);

        try {
            const result = await transcribeSpeechAudio({
                audio: blob,
                mimeType,
                language: speechSttLanguageFor(uiLanguageRef.current),
                requestId,
                signal: controller.signal,
            });
            const transcript = String(result.text || '').trim();
            if (!transcript) {
                logFailure({
                    requestId,
                    errorCode: 'no_speech',
                    audioSizeBytes: blob.size,
                });
                setErrorCode('no_speech');
                return;
            }
            onTranscriptRef.current(transcript);
            setErrorCode(null);
        } catch (err) {
            if (!isAbortError(err)) {
                const nextErrorCode = gatewaySttErrorCodeFor(err);
                logFailure({
                    requestId,
                    errorCode: nextErrorCode,
                    gatewayErrorCode: err instanceof SpeechServiceClientError ? err.code : undefined,
                    httpStatus: err instanceof SpeechServiceClientError ? err.status : undefined,
                    audioSizeBytes: blob.size,
                });
                setErrorCode(nextErrorCode);
            }
        } finally {
            if (abortRef.current === controller) abortRef.current = null;
            setStatus('idle');
        }
    }, [logFailure, setCanStop, setErrorCode, setStatus]);

    const handleRecorderStop = useCallback(() => {
        clearTimers();
        releaseStream();

        const discard = discardStopRef.current;
        const chunks = chunksRef.current;
        const mimeType = mimeTypeRef.current || 'application/octet-stream';
        discardStopRef.current = false;
        chunksRef.current = [];
        recorderRef.current = null;
        setCanStop(true);

        if (discard) {
            setStatus('idle');
            return;
        }

        const blob = new Blob(chunks, { type: mimeType });
        if (!blob.size) {
            logFailure({
                requestId: null,
                errorCode: 'no_speech',
                audioSizeBytes: 0,
            });
            setStatus('idle');
            setErrorCode('no_speech');
            return;
        }

        void submitAudio(blob, mimeType);
    }, [clearTimers, logFailure, releaseStream, setCanStop, setErrorCode, setStatus, submitAudio]);

    const stop = useCallback((discard = false) => {
        const recorder = recorderRef.current;
        if (recorder && recorder.state !== 'inactive') {
            if (!discard && !minStopReadyRef.current) return false;
            discardStopRef.current = discard;
            clearTimers();
            if (!discard) {
                setStatus('transcribing');
            }
            try {
                recorder.stop();
            } catch {
                recorderRef.current = null;
                chunksRef.current = [];
                releaseStream();
                setCanStop(true);
                setStatus('idle');
                setErrorCode('failed');
                logFailure({
                    requestId: null,
                    errorCode: 'failed',
                });
            }
            return true;
        }

        clearTimers();
        releaseStream();
        recorderRef.current = null;
        chunksRef.current = [];
        setCanStop(true);
        if (statusRef.current !== 'transcribing') setStatus('idle');
        return false;
    }, [clearTimers, logFailure, releaseStream, setCanStop, setErrorCode, setStatus]);

    const start = useCallback(async () => {
        if (
            typeof window === 'undefined' ||
            statusRef.current !== 'idle'
        ) {
            return;
        }
        if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
            setErrorCode('recording_unsupported');
            logFailure({
                requestId: null,
                errorCode: 'recording_unsupported',
            });
            return;
        }
        if (!hasSecureRecordingContext()) {
            setErrorCode('recording_unsupported');
            logFailure({
                requestId: null,
                errorCode: 'recording_unsupported',
            });
            return;
        }

        const controller = new AbortController();
        abortRef.current?.abort();
        abortRef.current = controller;
        setStatus('starting');
        setErrorCode(null);
        setCanStop(false);

        try {
            const capabilities = await fetchSpeechCapabilities({ signal: controller.signal });
            if (capabilities.stt.status !== 'ready') {
                setErrorCode('service_unavailable');
                logFailure({
                    requestId: null,
                    errorCode: 'service_unavailable',
                });
                setStatus('idle');
                setCanStop(true);
                return;
            }

            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            if (controller.signal.aborted) {
                stream.getTracks().forEach((track) => track.stop());
                return;
            }

            const preferredMimeType = getPreferredGatewaySttMimeType();
            streamRef.current = stream;
            const recorder = new MediaRecorder(
                stream,
                preferredMimeType ? { mimeType: preferredMimeType } : undefined,
            );
            recorderRef.current = recorder;
            chunksRef.current = [];
            mimeTypeRef.current = recorder.mimeType || preferredMimeType || 'application/octet-stream';
            discardStopRef.current = false;

            recorder.ondataavailable = (event) => {
                if (event.data.size > 0) chunksRef.current.push(event.data);
            };
            let recordingStarted = false;
            const beginRecording = () => {
                if (
                    recordingStarted ||
                    recorderRef.current !== recorder ||
                    recorder.state !== 'recording'
                ) {
                    return;
                }
                recordingStarted = true;
                startFallbackTimersRef.current.forEach((timer) => clearTimeout(timer));
                startFallbackTimersRef.current = [];
                setStatus('recording');
                setCanStop(false);
                minTimerRef.current = setTimeout(() => {
                    setCanStop(true);
                }, Math.max(0, minRecordingMs));

                const maxDurationMs = Math.max(1, capabilities.stt.max_duration_s || 60) * 1000;
                maxTimerRef.current = setTimeout(() => {
                    setCanStop(true);
                    stop();
                }, maxDurationMs);
            };
            const scheduleBeginRecordingFallback = (delayMs: number) => {
                const timer = setTimeout(() => {
                    startFallbackTimersRef.current = startFallbackTimersRef.current.filter(
                        (candidate) => candidate !== timer,
                    );
                    beginRecording();
                }, delayMs);
                startFallbackTimersRef.current.push(timer);
            };
            recorder.onstart = beginRecording;
            recorder.onstop = handleRecorderStop;
            recorder.onerror = () => {
                discardStopRef.current = true;
                setErrorCode('failed');
                logFailure({
                    requestId: null,
                    errorCode: 'failed',
                });
                stop(true);
            };
            recorder.start();
            scheduleBeginRecordingFallback(0);
            scheduleBeginRecordingFallback(50);
            scheduleBeginRecordingFallback(250);
            beginRecording();
        } catch (err) {
            if (!isAbortError(err)) {
                const nextErrorCode = gatewaySttErrorCodeFor(err);
                releaseStream();
                setStatus('idle');
                setCanStop(true);
                setErrorCode(nextErrorCode);
                logFailure({
                    requestId: null,
                    errorCode: nextErrorCode,
                    gatewayErrorCode: err instanceof SpeechServiceClientError ? err.code : undefined,
                    httpStatus: err instanceof SpeechServiceClientError ? err.status : undefined,
                });
            }
        } finally {
            if (abortRef.current === controller) abortRef.current = null;
            if (currentGatewaySttRecorderStatus(statusRef) === 'starting' && controller.signal.aborted) {
                setStatus('idle');
                setCanStop(true);
            }
        }
    }, [handleRecorderStop, logFailure, minRecordingMs, releaseStream, setCanStop, setErrorCode, setStatus, stop]);

    const toggle = useCallback(() => {
        const currentStatus = statusRef.current;
        if (currentStatus === 'recording') {
            stop();
            return;
        }
        if (currentStatus === 'starting') {
            const recorder = recorderRef.current;
            if (recorder && recorder.state !== 'inactive') {
                stop();
                return;
            }
            abortRef.current?.abort();
            abortRef.current = null;
            clearTimers();
            releaseStream();
            chunksRef.current = [];
            recorderRef.current = null;
            setCanStop(true);
            setStatus('idle');
            return;
        }
        if (currentStatus === 'idle') {
            void start();
        }
    }, [clearTimers, releaseStream, setCanStop, setStatus, start, stop]);

    const cleanup = useCallback(() => {
        abortRef.current?.abort();
        abortRef.current = null;
        stop(true);
        clearTimers();
        releaseStream();
        setCanStop(true);
        setStatus('idle');
    }, [clearTimers, releaseStream, setCanStop, setStatus, stop]);

    useEffect(() => {
        mountedRef.current = true;
        return () => {
            mountedRef.current = false;
            abortRef.current?.abort();
            abortRef.current = null;
            stop(true);
            clearTimers();
            releaseStream();
        };
    }, [clearTimers, releaseStream, stop]);

    return useMemo(() => ({
        status,
        errorCode,
        canStop,
        isStarting: status === 'starting',
        isRecording: status === 'recording',
        isTranscribing: status === 'transcribing',
        isActive: status !== 'idle',
        start,
        stop,
        toggle,
        cleanup,
        clearError,
    }), [canStop, cleanup, clearError, errorCode, start, status, stop, toggle]);
}
