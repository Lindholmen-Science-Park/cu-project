/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */

import {
    fetchSpeechAudio,
    fetchSpeechCapabilities,
    isAbortError,
    SpeechServiceClientError,
    synthesizeSpeechText,
    type SpeechCapabilitiesResponse,
    type SpeechSynthesisAudioFormat,
    type SpeechVoiceCapability,
} from './speechService';

const TTS_LANGUAGE_BY_BASE: Record<string, string> = {
    en: 'en-US',
    sv: 'sv-SE',
    fr: 'fr-FR',
    es: 'es-ES',
};

/**
 * Map UI/message language tags to gateway TTS languages. The AI request
 * language and the spoken-text language stay separate: callers pass the actual
 * message language when it is known.
 */
export function ttsLanguageFor(uiLang: string | undefined | null): string {
    if (!uiLang) return 'en-US';
    const normalized = String(uiLang).trim().replace('_', '-');
    if (!normalized) return 'en-US';
    const base = normalized.split('-', 1)[0].toLowerCase();
    return TTS_LANGUAGE_BY_BASE[base] ?? 'en-US';
}

// ---------------------------------------------------------------------------
// Voice profiles
// ---------------------------------------------------------------------------

export type VoiceGender = 'female' | 'male' | 'any';

/**
 * Per-character voice settings. Legacy browser voice fields are kept for data
 * compatibility, but gateway playback only uses the explicit TTS fields.
 */
export interface AvatarVoiceProfile {
    /** Legacy browser voice preference. Kept for old Kit payloads. */
    gender?: VoiceGender;
    /** Legacy browser utterance rate. Ignored by gateway TTS. */
    rate?: number;
    /** Legacy browser utterance pitch. Ignored by gateway TTS. */
    pitch?: number;
    /** Legacy browser voice-name preference. Ignored by gateway TTS. */
    voiceNameHints?: RegExp;
    /** Optional exact gateway voice id for all languages when configured. */
    ttsVoiceId?: string;
    /** Optional gateway voice ids keyed by language, e.g. "sv-SE" or "sv". */
    ttsVoiceIds?: Record<string, string>;
    /** Optional preferred gateway TTS engine. */
    ttsEngine?: string;
}

export const FEMALE_VOICE_PROFILE: AvatarVoiceProfile = {
    gender: 'female',
};

export const MALE_VOICE_PROFILE: AvatarVoiceProfile = {
    gender: 'male',
};

export const NEUTRAL_VOICE_PROFILE: AvatarVoiceProfile = {
    gender: 'any',
};

/**
 * Coerce a Kit-side voice descriptor into an {@link AvatarVoiceProfile}.
 *
 * Accepted shapes:
 * - string: "female" | "male" | "any"
 * - object: legacy browser fields plus optional `ttsVoiceId`, `ttsVoiceIds`,
 *   and `ttsEngine`.
 */
export function parseVoiceProfile(raw: unknown): AvatarVoiceProfile | undefined {
    if (!raw) return undefined;

    if (typeof raw === 'string') {
        const gender = raw.toLowerCase() as VoiceGender;
        if (gender === 'female') return FEMALE_VOICE_PROFILE;
        if (gender === 'male') return MALE_VOICE_PROFILE;
        if (gender === 'any') return NEUTRAL_VOICE_PROFILE;
        return undefined;
    }

    if (typeof raw !== 'object') return undefined;

    const obj = raw as Record<string, unknown>;
    const gender = (typeof obj.gender === 'string' ? obj.gender.toLowerCase() : 'any') as VoiceGender;
    const base =
        gender === 'female' ? FEMALE_VOICE_PROFILE :
        gender === 'male' ? MALE_VOICE_PROFILE :
        NEUTRAL_VOICE_PROFILE;
    const profile: AvatarVoiceProfile = { ...base };

    if (typeof obj.rate === 'number') profile.rate = obj.rate;
    if (typeof obj.pitch === 'number') profile.pitch = obj.pitch;
    if (typeof obj.voiceNameHints === 'string') {
        try {
            profile.voiceNameHints = new RegExp(obj.voiceNameHints, 'i');
        } catch {
            /* Invalid regex from data: ignore it. */
        }
    }

    const ttsVoiceId = stringValue(obj.ttsVoiceId) ?? stringValue(obj.voiceId);
    if (ttsVoiceId) profile.ttsVoiceId = ttsVoiceId;

    const ttsVoiceIds = recordOfStrings(obj.ttsVoiceIds);
    if (ttsVoiceIds) profile.ttsVoiceIds = ttsVoiceIds;

    const ttsEngine = stringValue(obj.ttsEngine) ?? stringValue(obj.engine);
    if (ttsEngine) profile.ttsEngine = ttsEngine;

    return profile;
}

// ---------------------------------------------------------------------------
// Gateway playback
// ---------------------------------------------------------------------------

export type TtsPlaybackStatus = 'preparing' | 'playing';

export type TtsErrorI18nKey =
    | 'common.ttsServiceUnavailable'
    | 'common.ttsBusy'
    | 'common.ttsTooLong'
    | 'common.ttsUnsupportedVoice'
    | 'common.ttsUnsupportedLanguage'
    | 'common.ttsFailed';

export function ttsErrorKeyForCode(code: string | undefined): TtsErrorI18nKey {
    switch (code) {
        case 'network_error':
        case 'model_unavailable':
        case 'auth_required':
            return 'common.ttsServiceUnavailable';
        case 'queue_full':
        case 'rate_limited':
            return 'common.ttsBusy';
        case 'too_long':
            return 'common.ttsTooLong';
        case 'unsupported_voice':
            return 'common.ttsUnsupportedVoice';
        case 'unsupported_language':
            return 'common.ttsUnsupportedLanguage';
        case 'unsupported_engine':
        case 'unsupported_format':
        case 'internal':
        default:
            return 'common.ttsFailed';
    }
}

export interface SpeechController {
    /** Cancels any in-flight synthesis request or audio playback. */
    cancel: (options?: { notify?: boolean }) => void;
}

export interface SpeakTextOptions {
    uiLang?: string | null;
    voiceProfile?: AvatarVoiceProfile;
    rate?: number;
    pitch?: number;
    onStart?: () => void;
    onStatus?: (status: TtsPlaybackStatus) => void;
    onEnd?: () => void;
    onError?: (error: SpeechServiceClientError) => void;
}

type ActivePlayback = SpeechController & {
    requestId: string;
};

type VoiceSelection = {
    language: string;
    engine: string;
    voiceId: string;
};

let activePlayback: ActivePlayback | null = null;

export function speakText(text: string, options: SpeakTextOptions = {}): SpeechController {
    const plain = String(text || '').replace(/\s*\n+\s*/g, ' ').trim();
    if (!plain) return { cancel: () => {} };

    activePlayback?.cancel();

    const requestId = `tts_${randomId()}`;
    const abortController = new AbortController();
    let audio: HTMLAudioElement | null = null;
    let objectUrl: string | null = null;
    let finished = false;
    let cancelled = false;
    let selection: Partial<VoiceSelection> = {
        language: ttsLanguageFor(options.uiLang),
        engine: options.voiceProfile?.ttsEngine,
        voiceId: explicitVoiceId(options.voiceProfile, ttsLanguageFor(options.uiLang)),
    };

    const cleanupAudio = () => {
        if (objectUrl) {
            URL.revokeObjectURL(objectUrl);
            objectUrl = null;
        }
        if (!audio) return;
        audio.pause();
        audio.removeAttribute('src');
        audio.onended = null;
        audio.onerror = null;
        audio = null;
    };

    const finish = (error?: SpeechServiceClientError, notify = true) => {
        if (finished) return;
        finished = true;
        abortController.abort();
        cleanupAudio();
        if (activePlayback === controller) activePlayback = null;
        if (notify && error && !cancelled) {
            logTtsFailure(requestId, error, selection);
            options.onError?.(error);
        }
        if (notify) options.onEnd?.();
    };

    const controller: ActivePlayback = {
        requestId,
        cancel: (cancelOptions) => {
            cancelled = true;
            finish(undefined, cancelOptions?.notify !== false);
        },
    };

    activePlayback = controller;
    options.onStart?.();
    options.onStatus?.('preparing');

    void (async () => {
        try {
            const capabilities = await fetchSpeechCapabilities({ signal: abortController.signal });
            if (cancelled) return;

            const selectedVoice = selectVoice(capabilities, options.uiLang, options.voiceProfile);
            selection = selectedVoice;
            const format = preferredTtsAudioFormat();
            const synthesized = await synthesizeSpeechText({
                text: plain,
                language: selectedVoice.language,
                voiceId: selectedVoice.voiceId,
                engine: selectedVoice.engine,
                format,
                requestId,
                signal: abortController.signal,
            });
            if (cancelled) return;

            const audioBlob = await fetchSpeechAudio(synthesized.audio_url, abortController.signal);
            if (cancelled) return;

            objectUrl = URL.createObjectURL(audioBlob);
            audio = new Audio(objectUrl);
            audio.preload = 'auto';
            audio.onended = () => finish();
            audio.onerror = () => {
                finish(new SpeechServiceClientError('Speech audio playback failed.', {
                    code: 'internal',
                    status: 0,
                }));
            };

            await audio.play();
            if (!cancelled && !finished) options.onStatus?.('playing');
        } catch (err) {
            if (cancelled || isAbortError(err)) {
                finish();
                return;
            }
            finish(toSpeechClientError(err));
        }
    })();

    return controller;
}

function selectVoice(
    capabilities: SpeechCapabilitiesResponse,
    uiLang: string | undefined | null,
    profile: AvatarVoiceProfile | undefined,
): VoiceSelection {
    const tts = capabilities.tts;
    if (!tts || tts.status !== 'ready') {
        throw new SpeechServiceClientError('Speech synthesis is unavailable.', {
            code: 'model_unavailable',
            status: 503,
        });
    }

    const language = supportedLanguage(ttsLanguageFor(uiLang), tts.languages);
    const requestedEngine = normalizeEngine(profile?.ttsEngine) || normalizeEngine(tts.default_engine);
    const explicitId = explicitVoiceId(profile, language);
    const voices = Array.isArray(tts.voices) ? tts.voices : [];

    if (explicitId) {
        const explicit = voices.find((voice) =>
            voice.id === explicitId &&
            normalizeLanguage(voice.language) === language
        );
        if (!explicit) {
            throw new SpeechServiceClientError('Requested speech synthesis voice is unavailable.', {
                code: 'unsupported_voice',
                status: 400,
            });
        }
        return {
            language,
            engine: normalizeEngine(explicit.engine) || requestedEngine,
            voiceId: explicit.id,
        };
    }

    const byRequestedEngine = requestedEngine
        ? findVoice(voices, language, requestedEngine)
        : undefined;
    const fallbackVoice = byRequestedEngine ?? voices.find((voice) =>
        normalizeLanguage(voice.language) === language
    );

    if (!fallbackVoice) {
        throw new SpeechServiceClientError('Speech synthesis voice is unavailable.', {
            code: 'unsupported_voice',
            status: 400,
        });
    }

    return {
        language,
        engine: normalizeEngine(fallbackVoice.engine) || requestedEngine,
        voiceId: fallbackVoice.id,
    };
}

function findVoice(
    voices: SpeechVoiceCapability[],
    language: string,
    engine: string,
): SpeechVoiceCapability | undefined {
    return voices.find((voice) =>
        normalizeLanguage(voice.language) === language &&
        normalizeEngine(voice.engine) === engine
    );
}

function supportedLanguage(requested: string, supported: string[]): string {
    const normalizedSupported = supported.map(normalizeLanguage).filter(Boolean);
    if (normalizedSupported.includes(requested)) return requested;
    if (normalizedSupported.includes('en-US')) return 'en-US';
    return normalizedSupported[0] ?? requested;
}

function normalizeLanguage(language: string | undefined | null): string {
    return ttsLanguageFor(language);
}

function normalizeEngine(engine: string | undefined | null): string {
    return String(engine || '').trim().toLowerCase();
}

function explicitVoiceId(profile: AvatarVoiceProfile | undefined, language: string): string | undefined {
    if (!profile) return undefined;
    const byLanguage = profile.ttsVoiceIds;
    const base = language.split('-', 1)[0].toLowerCase();
    return (
        byLanguage?.[language] ??
        byLanguage?.[language.toLowerCase()] ??
        byLanguage?.[base] ??
        profile.ttsVoiceId
    );
}

function preferredTtsAudioFormat(): SpeechSynthesisAudioFormat {
    if (typeof Audio === 'undefined') return 'wav';
    const audio = new Audio();
    const oggSupport =
        audio.canPlayType('audio/ogg; codecs="opus"') ||
        audio.canPlayType('audio/ogg; codecs=opus');
    return oggSupport ? 'ogg_opus' : 'wav';
}

function toSpeechClientError(err: unknown): SpeechServiceClientError {
    if (err instanceof SpeechServiceClientError) return err;
    if (err instanceof Error) {
        return new SpeechServiceClientError(err.message || 'Speech synthesis failed.', {
            code: 'internal',
            status: 0,
        });
    }
    return new SpeechServiceClientError('Speech synthesis failed.', {
        code: 'internal',
        status: 0,
    });
}

function logTtsFailure(
    requestId: string,
    error: SpeechServiceClientError,
    selection: Partial<VoiceSelection>,
): void {
    console.warn('[speech-tts] synthesis failed', {
        requestId,
        code: error.code,
        status: error.status,
        language: selection.language,
        engine: selection.engine,
        voiceId: selection.voiceId,
    });
}

function randomId(): string {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
        return crypto.randomUUID();
    }
    return `${Date.now().toString(36)}_${Math.random().toString(36).slice(2)}`;
}

function stringValue(value: unknown): string | undefined {
    if (typeof value !== 'string') return undefined;
    const trimmed = value.trim();
    return trimmed || undefined;
}

function recordOfStrings(value: unknown): Record<string, string> | undefined {
    if (!value || typeof value !== 'object') return undefined;
    const entries = Object.entries(value as Record<string, unknown>)
        .map(([key, item]) => [key, stringValue(item)] as const)
        .filter((entry): entry is readonly [string, string] => Boolean(entry[1]));
    return entries.length ? Object.fromEntries(entries) : undefined;
}
