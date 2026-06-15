export type SpeechGatewayErrorCode =
    | 'unsupported_language'
    | 'unsupported_engine'
    | 'unsupported_voice'
    | 'unsupported_format'
    | 'audio_decode_failed'
    | 'vad_no_speech'
    | 'too_long'
    | 'payload_too_large'
    | 'queue_full'
    | 'rate_limited'
    | 'model_unavailable'
    | 'auth_required'
    | 'internal'
    | 'network_error';

export interface SpeechCapabilitiesResponse {
    stt: {
        languages: string[];
        auto_detect: boolean;
        streaming: boolean;
        default_engine: string;
        engines: string[];
        max_duration_s: number;
        max_upload_mb: number;
        status: string;
    };
}

export interface SpeechTranscriptionResponse {
    id: string;
    request_id: string;
    status: 'completed';
    text: string;
    language: string;
    duration_ms: number;
    latency_ms: number;
    model: string;
    segments: unknown[];
}

interface SpeechGatewayErrorPayload {
    error?: {
        code?: SpeechGatewayErrorCode;
        message?: string;
        retry_after_ms?: number | null;
    };
}

export class SpeechServiceClientError extends Error {
    readonly code: SpeechGatewayErrorCode;
    readonly status: number;
    readonly retryAfterMs?: number;

    constructor(
        message: string,
        options: {
            code?: SpeechGatewayErrorCode;
            status?: number;
            retryAfterMs?: number | null;
        } = {},
    ) {
        super(message);
        this.name = 'SpeechServiceClientError';
        this.code = options.code ?? 'internal';
        this.status = options.status ?? 0;
        this.retryAfterMs = options.retryAfterMs ?? undefined;
    }
}

function trimTrailingSlash(value: string): string {
    return value.replace(/\/+$/, '');
}

export function getSpeechServiceBaseUrl(): string {
    const configured = String(import.meta.env.VITE_SPEECH_SERVICE_URL || '').trim();
    if (configured) return trimTrailingSlash(configured);

    if (typeof window !== 'undefined') {
        const hostname = window.location.hostname;
        if (hostname && hostname !== 'localhost' && hostname !== '127.0.0.1' && hostname !== '::1') {
            return `http://${hostname}:8088`;
        }
    }

    return 'http://127.0.0.1:8088';
}

function speechUrl(path: string): string {
    return `${getSpeechServiceBaseUrl()}${path.startsWith('/') ? path : `/${path}`}`;
}

async function readError(response: Response, fallbackMessage: string): Promise<SpeechServiceClientError> {
    let payload: SpeechGatewayErrorPayload | undefined;
    try {
        payload = await response.json();
    } catch {
        payload = undefined;
    }

    const err = payload?.error;
    return new SpeechServiceClientError(err?.message || fallbackMessage, {
        code: err?.code ?? 'internal',
        status: response.status,
        retryAfterMs: err?.retry_after_ms,
    });
}

async function checkedJson<T>(response: Response, fallbackMessage: string): Promise<T> {
    if (!response.ok) {
        throw await readError(response, fallbackMessage);
    }
    return response.json() as Promise<T>;
}

function filenameForMimeType(mimeType: string): string {
    const normalized = mimeType.split(';', 1)[0].trim().toLowerCase();
    if (normalized === 'audio/ogg' || normalized === 'audio/opus') return 'avatar-voice.ogg';
    if (normalized === 'audio/wav') return 'avatar-voice.wav';
    if (normalized === 'audio/mp4' || normalized === 'audio/aac' || normalized === 'audio/x-m4a') {
        return 'avatar-voice.m4a';
    }
    return 'avatar-voice.webm';
}

export async function fetchSpeechCapabilities(options: {
    signal?: AbortSignal;
} = {}): Promise<SpeechCapabilitiesResponse> {
    try {
        const response = await fetch(speechUrl('/speech/v1/capabilities'), {
            method: 'GET',
            signal: options.signal,
        });
        return checkedJson<SpeechCapabilitiesResponse>(response, 'Speech recognition is unavailable.');
    } catch (err) {
        if (err instanceof SpeechServiceClientError || isAbortError(err)) throw err;
        throw new SpeechServiceClientError('Speech recognition is unavailable.', {
            code: 'network_error',
            status: 0,
        });
    }
}

export async function transcribeSpeechAudio(options: {
    audio: Blob;
    mimeType: string;
    language?: string;
    requestId: string;
    signal?: AbortSignal;
}): Promise<SpeechTranscriptionResponse> {
    const form = new FormData();
    const audio =
        options.audio.type === options.mimeType
            ? options.audio
            : new Blob([options.audio], { type: options.mimeType });
    form.append('audio', audio, filenameForMimeType(options.mimeType));
    form.append('mode', 'final');
    form.append('request_id', options.requestId);
    if (options.language) form.append('language', options.language);

    try {
        const response = await fetch(speechUrl('/speech/v1/stt/transcriptions'), {
            method: 'POST',
            body: form,
            signal: options.signal,
        });
        return checkedJson<SpeechTranscriptionResponse>(response, 'Speech recognition failed.');
    } catch (err) {
        if (err instanceof SpeechServiceClientError || isAbortError(err)) throw err;
        throw new SpeechServiceClientError('Speech recognition is unavailable.', {
            code: 'network_error',
            status: 0,
        });
    }
}

export function isAbortError(err: unknown): boolean {
    return Boolean(
        err &&
        typeof err === 'object' &&
        'name' in err &&
        (err as { name?: string }).name === 'AbortError'
    );
}
