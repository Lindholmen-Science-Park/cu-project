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
    tts: {
        languages: string[];
        default_engine: string;
        engines: string[];
        voices: SpeechVoiceCapability[];
        max_text_chars: number;
        max_active_requests: number;
        max_queue_size: number;
        cache_dir: string;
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

export interface SpeechVoiceCapability {
    id: string;
    language: string;
    engine: string;
    package_sha256?: string | null;
}

export type SpeechSynthesisAudioFormat = 'ogg_opus' | 'wav';

export interface SpeechSynthesisResponse {
    audio_url: string;
    language: string;
    voice_id: string;
    engine: string;
    cached: boolean;
    duration_ms: number | null;
    format: SpeechSynthesisAudioFormat;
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

function querySpeechServiceBaseUrl(): string | null {
    if (typeof window === 'undefined') return null;
    const raw = new URLSearchParams(window.location.search).get('speech');
    if (!raw) return null;
    return trimTrailingSlash(raw.trim());
}

export function getSpeechServiceBaseUrl(): string {
    const fromQuery = querySpeechServiceBaseUrl();
    if (fromQuery) return fromQuery;

    const configured = String(import.meta.env.VITE_SPEECH_SERVICE_URL || '').trim();
    if (configured) return trimTrailingSlash(configured);

    if (typeof window !== 'undefined') {
        const hostname = window.location.hostname;
        const isLoopback = hostname === 'localhost' || hostname === '127.0.0.1' || hostname === '::1';
        if (window.location.protocol === 'https:') {
            return trimTrailingSlash(window.location.origin);
        }
        if (hostname && !isLoopback) {
            // Same origin so the office viewer can proxy /speech/v1 through the
            // port that is already forwarded to the phone. The gateway stays on 8088.
            return trimTrailingSlash(window.location.origin);
        }
    }

    return 'http://127.0.0.1:8088';
}

function speechSessionHeaders(): Record<string, string> {
    if (typeof window === 'undefined') return {};
    const params = new URLSearchParams(window.location.search);
    const sessionId = params.get('sessionId')?.trim() || '';
    const generation = params.get('generation')?.trim() || '';
    const connectionToken = params.get('connectionToken')?.trim() || '';
    const server = params.get('server')?.trim() || '';
    const signalingPort = params.get('signalingPort')?.trim() || '49100';
    if (!sessionId || !generation || !connectionToken || !server) return {};
    return {
        'X-Goteverse-Session-Id': sessionId,
        'X-Goteverse-Session-Generation': generation,
        'X-Goteverse-Connection-Token': connectionToken,
        'X-Goteverse-Worker': server,
        'X-Goteverse-Signaling-Port': signalingPort,
    };
}

function speechFetchInit(init: RequestInit = {}): RequestInit {
    return {
        ...init,
        headers: {
            ...speechSessionHeaders(),
            ...(init.headers as Record<string, string> | undefined),
        },
    };
}

function speechUrl(path: string): string {
    return `${getSpeechServiceBaseUrl()}${path.startsWith('/') ? path : `/${path}`}`;
}

export function resolveSpeechServiceUrl(pathOrUrl: string): string {
    const value = String(pathOrUrl || '').trim();
    if (!value) return getSpeechServiceBaseUrl();
    if (/^https?:\/\//i.test(value)) return value;
    return speechUrl(value);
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
        const response = await fetch(speechUrl('/speech/v1/capabilities'), speechFetchInit({
            method: 'GET',
            signal: options.signal,
        }));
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
        const response = await fetch(speechUrl('/speech/v1/stt/transcriptions'), speechFetchInit({
            method: 'POST',
            body: form,
            signal: options.signal,
        }));
        return checkedJson<SpeechTranscriptionResponse>(response, 'Speech recognition failed.');
    } catch (err) {
        if (err instanceof SpeechServiceClientError || isAbortError(err)) throw err;
        throw new SpeechServiceClientError('Speech recognition is unavailable.', {
            code: 'network_error',
            status: 0,
        });
    }
}

export async function synthesizeSpeechText(options: {
    text: string;
    language: string;
    voiceId?: string;
    engine?: string;
    format: SpeechSynthesisAudioFormat;
    requestId: string;
    signal?: AbortSignal;
}): Promise<SpeechSynthesisResponse> {
    const payload: Record<string, string> = {
        text: options.text,
        language: options.language,
        format: options.format,
        request_id: options.requestId,
    };
    if (options.voiceId) payload.voice_id = options.voiceId;
    if (options.engine) payload.engine = options.engine;

    try {
        const response = await fetch(speechUrl('/speech/v1/tts'), speechFetchInit({
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(payload),
            signal: options.signal,
        }));
        return checkedJson<SpeechSynthesisResponse>(response, 'Speech synthesis failed.');
    } catch (err) {
        if (err instanceof SpeechServiceClientError || isAbortError(err)) throw err;
        throw new SpeechServiceClientError('Speech synthesis is unavailable.', {
            code: 'network_error',
            status: 0,
        });
    }
}

export async function fetchSpeechAudio(
    pathOrUrl: string,
    signal?: AbortSignal,
): Promise<Blob> {
    const audioUrl = resolveSpeechServiceUrl(pathOrUrl);
    try {
        const response = await fetch(audioUrl, speechFetchInit({
            method: 'GET',
            signal,
        }));
        if (!response.ok) {
            throw await readError(response, 'Speech audio download failed.');
        }
        return response.blob();
    } catch (err) {
        if (err instanceof SpeechServiceClientError || isAbortError(err)) throw err;
        throw new SpeechServiceClientError('Speech audio download failed.', {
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
