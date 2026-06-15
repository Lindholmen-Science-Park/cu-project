import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { flushSync } from 'react-dom';
import './AvatarChatOverlay.css';
import { MicButton } from '../../../../components/mic/MicButton';
import avatarChatSendDarkSvg from '@icons/chat/Send-dark.svg';
import cuListSvg from '@icons/search-bar/List.svg';
import PanelCloseButton from '../../../cu/controls/PanelCloseButton';
import { useDocumentDarkMode } from '../../../cu/hooks/useDocumentDarkMode';
import { useVisualViewportInsets } from '../../hooks/useVisualViewportInsets';
import { useModalAccessibility } from '../../hooks/useModalAccessibility';
import { useChat, useControl } from '../../contexts';
import { sendMessage } from '../../messaging';
import {
    applyCuLanguageChange,
    settingsLanguageIdForI18nCode,
} from '../../../../services/applyCuLanguageChange';
import {
    speakText,
    type AvatarVoiceProfile,
    type SpeechController,
} from '../../../../services/speechSynthesis';
import {
    fetchSpeechCapabilities,
    isAbortError,
    SpeechServiceClientError,
    transcribeSpeechAudio,
} from '../../../../services/speechService';
import { speechSttLanguageFor } from '../../../../services/speechLanguage';
import LanguageDropdown from '../../../cu/controls/LanguageDropdown';
import { SETTINGS_LANGUAGES, settingsLanguageLabel } from '../../../cu/constants';
import type { SettingsLanguageId } from '../../../cu/types';
import { npcPortraitIconUrl } from '@icons/npcPortraitIcons';
import TtsSpeakerIcon from '../TtsSpeakerIcon';

const MAX_WORD_LENGTH = 60;
const AVATAR_MIC_MIME_TYPES = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/ogg',
    'audio/mp4',
];

type AvatarMicStatus = 'idle' | 'recording' | 'transcribing';
type AvatarMicErrorKey =
    | 'avatar.voiceInputServiceUnavailable'
    | 'avatar.voiceInputPermissionDenied'
    | 'avatar.voiceInputNoSpeech'
    | 'avatar.voiceInputBusy'
    | 'avatar.voiceInputRecordingUnsupported'
    | 'avatar.voiceInputFailed';

function getPreferredAvatarMicMimeType(): string | undefined {
    if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') {
        return undefined;
    }
    return AVATAR_MIC_MIME_TYPES.find((mimeType) => MediaRecorder.isTypeSupported(mimeType));
}

function isDomErrorNamed(err: unknown, names: string[]): boolean {
    return Boolean(
        err &&
        typeof err === 'object' &&
        'name' in err &&
        names.includes(String((err as { name?: string }).name || ''))
    );
}

function avatarMicErrorKeyFor(err: unknown): AvatarMicErrorKey {
    if (isDomErrorNamed(err, ['NotAllowedError', 'PermissionDeniedError', 'SecurityError'])) {
        return 'avatar.voiceInputPermissionDenied';
    }

    if (err instanceof SpeechServiceClientError) {
        if (err.code === 'queue_full' || err.code === 'rate_limited') return 'avatar.voiceInputBusy';
        if (err.code === 'vad_no_speech') return 'avatar.voiceInputNoSpeech';
        if (
            err.code === 'network_error' ||
            err.code === 'model_unavailable' ||
            err.code === 'auth_required' ||
            err.status === 503
        ) {
            return 'avatar.voiceInputServiceUnavailable';
        }
    }

    return 'avatar.voiceInputFailed';
}

function createAvatarSpeechRequestId(): string {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
        return `avatar_${crypto.randomUUID()}`;
    }
    return `avatar_${Date.now()}_${Math.random().toString(16).slice(2)}`;
}

/** Visible assistant copy for screen-reader status announcements (WCAG 4.1.3). */
function assistantAnnounceText(m: AvatarChatMessage): string {
    return (m.languageSwitchConfirmText ?? m.text).trim();
}

/** Figma language-confirm row: 16×16 left arrow, inherits `currentColor`. */
function LangConfirmArrowIcon({ className }: { className?: string }) {
    return (
        <svg
            className={className}
            width={16}
            height={16}
            viewBox="0 0 16 16"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden
            focusable="false"
        >
            <path
                d="M13.333 8H4.276l2.724 2.724a.667.667 0 0 1-.943.943l-3.667-3.667a.667.667 0 0 1 0-.943l3.667-3.667a.667.667 0 1 1 .943.943L4.276 7.333H13.333a.667.667 0 1 1 0 1.334Z"
                fill="currentColor"
            />
        </svg>
    );
}

function truncateLongWords(text: string): string {
    return text.replace(/\S+/g, (word) =>
        word.length > MAX_WORD_LENGTH ? word.slice(0, MAX_WORD_LENGTH) + '\u2026' : word
    );
}

const chatBgModules: Record<string, string> = {};
const rawChatBgModules = import.meta.glob('../../../../icons/chat/backgrounds/*.{png,jpg,webp,svg}', {
    eager: true,
    import: 'default',
});
for (const [path, url] of Object.entries(rawChatBgModules)) {
    const filename = path.split('/').pop();
    if (filename) chatBgModules[filename] = url as string;
}

function resolveChatBackgroundImage(filename: string | undefined): string | undefined {
    if (!filename) return undefined;
    return chatBgModules[filename];
}

/** 32×32 circular NPC portrait (precomposed SVG from design export). */
const AvatarPortrait = React.forwardRef<HTMLSpanElement, { src: string; alt: string }>(
    function AvatarPortrait({ src, alt }, ref) {
        return (
            <span
                ref={ref}
                className="avatar-chat-portrait"
                role="img"
                aria-label={alt}
                tabIndex={-1}
            >
                <img
                    src={src}
                    alt=""
                    width={32}
                    height={32}
                    draggable={false}
                    className="avatar-chat-portrait-img"
                />
            </span>
        );
    },
);


export interface QuickAction {
    id: string;
    label: string;
}

export interface AvatarChatMessage {
    role: 'user' | 'assistant';
    text: string;
    quickActions?: QuickAction[];
    isError?: boolean;
    /**
     * BCP-47 language tag of `text`. Set this when the message text isn't in
     * the UI language — currently only AI replies in fr/es UIs, where the AI
     * backend forces en/sv (see {@link aiLanguageFor}). Used by the "Listen"
     * button so a French UI doesn't try to pronounce English text with a
     * French voice. When unset, the listen button assumes the message is in
     * the current UI language.
     */
    lang?: string;
    /** When true, render the in-bubble language picker (switch_language flow). */
    showLanguagePicker?: boolean;
    /** Localized "are you sure…" question while confirming a language switch. */
    languageSwitchConfirmText?: string;
    /** UI locale used for `languageSwitchConfirmText` (TTS). */
    languageSwitchConfirmLang?: string;
    languageSwitchPendingId?: SettingsLanguageId;
    /** Set after the user taps Yes — keeps confirm row visible with Yes highlighted. */
    languageSwitchConfirmed?: 'yes';
}

export interface AvatarChatConfig {
    avatarId: string;
    avatarName: string;
    avatarImage?: string;
    greeting: string;
    quickActions?: QuickAction[];
    /** USD prim path of the NPC in the scene (e.g. "/World/Saga"). Used to hide the 3D avatar while the chat overlay is open. */
    primPath?: string;
    /** Full-body character image shown behind the chat when opened from NPC click (not search). Per-avatar so each NPC can have its own. */
    chatBackgroundImage?: string;
    /**
     * Per-character voice settings for the "Listen" buttons. Keeps a given
     * avatar consistent across UI languages (e.g. Saga sounds female in both
     * English and Swedish). Sourced from `engine.json`'s `npcConfig.voice`
     * on the Kit side — when omitted, the shared TTS layer falls back to the
     * neutral profile (OS default voice for the spoken language).
     */
    voiceProfile?: AvatarVoiceProfile;
}

const AvatarChatOverlayInner: React.FC = () => {
    const ctrl = useControl();
    const chat = useChat();
    const config = ctrl.avatarChatConfig!;
    const onClose = chat.handleChatClose;
    const onBack = chat.handleChatBack;
    const onSend = chat.handleChatSend;
    const onQuickAction = chat.handleChatQuickAction;
    const externalMessages = chat.conversation.getMessages(config.avatarId);
    const onUserMessage = chat.handleChatUserMessage;
    const typing = chat.avatarAgentTyping;
    const hideBackdrop = chat.chatOpenSource === 'search';
    const showCharacterBackground = chat.chatOpenSource === 'npc';
    const { t, i18n } = useTranslation();
    const [input, setInput] = useState('');
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const messagesContainerRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLInputElement>(null);
    const overlayRootRef = useRef<HTMLDivElement>(null);
    const sheetRef = useRef<HTMLDivElement>(null);
    const greetingSeeded = useRef(false);
    const avatarFocusRef = useRef<HTMLSpanElement>(null);
    useModalAccessibility(overlayRootRef);
    const previouslyFocusedRef = useRef<HTMLElement | null>(null);
    const speechControllerRef = useRef<SpeechController | null>(null);
    const avatarMicRecorderRef = useRef<MediaRecorder | null>(null);
    const avatarMicChunksRef = useRef<Blob[]>([]);
    const avatarMicMimeTypeRef = useRef('application/octet-stream');
    const avatarMicDiscardStopRef = useRef(false);
    const avatarMicStreamRef = useRef<MediaStream | null>(null);
    const avatarMicAbortRef = useRef<AbortController | null>(null);
    const avatarMicMaxTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const [avatarMicStatus, setAvatarMicStatus] = useState<AvatarMicStatus>('idle');
    const [avatarMicStarting, setAvatarMicStarting] = useState(false);
    const [avatarMicErrorKey, setAvatarMicErrorKey] = useState<AvatarMicErrorKey | null>(null);
    const [ttsPlayingMessageIndex, setTtsPlayingMessageIndex] = useState<number | null>(null);
    const isDarkMode = useDocumentDarkMode();
    const visualViewport = useVisualViewportInsets();
    const fixedViewportStyle = useMemo(
        () => ({
            top: visualViewport.top,
            left: visualViewport.left,
            width: visualViewport.width,
            height: visualViewport.height,
        }),
        [visualViewport.top, visualViewport.left, visualViewport.width, visualViewport.height],
    );
    /** Dark mode: Lemon press — luokka + flushSync, ei pelkkä :active (selain voi jättää :active jumiin). */
    const [pressedQuickActionId, setPressedQuickActionId] = useState<string | null>(null);
    const [liveAnnouncement, setLiveAnnouncement] = useState('');
    const announcedMessageCountRef = useRef<number | null>(null);
    const prevTypingForAnnounceRef = useRef(false);

    const avatarImgUrl = npcPortraitIconUrl(config.avatarId);
    const chatBgUrl = showCharacterBackground
        ? resolveChatBackgroundImage(config.chatBackgroundImage)
        : undefined;
    const normalizedGreeting = String(config.greeting || '').trim() || t('interactions.avatar_saga.greeting');
    const avatarMicRecording = avatarMicStatus === 'recording';
    const avatarMicTranscribing = avatarMicStatus === 'transcribing';
    const avatarMicDisabled = avatarMicStarting || avatarMicTranscribing;
    const avatarMicStatusText = avatarMicErrorKey
        ? t(avatarMicErrorKey)
        : avatarMicRecording
            ? t('avatar.voiceInputRecording')
            : avatarMicTranscribing
                ? t('avatar.voiceInputTranscribing')
                : '';

    // Seed the greeting into the store if this avatar has no messages yet.
    useEffect(() => {
        if (greetingSeeded.current) return;
        if (!externalMessages || externalMessages.length === 0) {
            greetingSeeded.current = true;
            onUserMessage?.({
                role: 'assistant',
                text: normalizedGreeting,
                quickActions: config.quickActions,
            });
        }
    }, [externalMessages, normalizedGreeting, config.quickActions, onUserMessage]);

    // Always reflect the current language for the initial greeting and quick actions.
    // The conversation store keeps the original seeded text, but we override the
    // first assistant message so a language switch takes effect immediately.
    const messages = useMemo(() => {
        const rawMessages = externalMessages ?? [];
        if (!rawMessages.length) return rawMessages;
        const first = rawMessages[0];
        if (first.role !== 'assistant') return rawMessages;
        return [
            { ...first, text: normalizedGreeting, quickActions: config.quickActions },
            ...rawMessages.slice(1),
        ];
    }, [externalMessages, normalizedGreeting, config.quickActions]);

    const mountedRef = useRef(false);

    const scrollToBottom = (instant: boolean) => {
        const el = messagesContainerRef.current;
        if (el) el.scrollTop = el.scrollHeight;
        else messagesEndRef.current?.scrollIntoView({ behavior: instant ? 'instant' : 'smooth' });
    };

    // Show scrollbar only while user is actively scrolling
    const scrollTimerRef = useRef<ReturnType<typeof setTimeout>>();
    const handleScroll = useCallback(() => {
        messagesContainerRef.current?.classList.add('is-scrolling');
        clearTimeout(scrollTimerRef.current);
        scrollTimerRef.current = setTimeout(() => {
            messagesContainerRef.current?.classList.remove('is-scrolling');
        }, 800);
    }, []);

    useEffect(() => {
        const el = messagesContainerRef.current;
        if (!el) return;
        el.addEventListener('scroll', handleScroll, { passive: true });
        return () => {
            el.removeEventListener('scroll', handleScroll);
            clearTimeout(scrollTimerRef.current);
        };
    }, [handleScroll]);

    // On mount: force scroll to bottom after layout settles
    useEffect(() => {
        const t = setTimeout(() => scrollToBottom(true), 80);
        return () => clearTimeout(t);
    }, []);

    useEffect(() => {
        if (!mountedRef.current) {
            mountedRef.current = true;
            scrollToBottom(true);
        } else {
            messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
        }
    }, [messages, typing]);

    // WCAG 4.1.3 — announce new assistant replies and typing without moving focus.
    useEffect(() => {
        if (announcedMessageCountRef.current === null) {
            announcedMessageCountRef.current = messages.length;
            prevTypingForAnnounceRef.current = typing;
            return;
        }

        const prevCount = announcedMessageCountRef.current;
        if (messages.length > prevCount) {
            const newMessages = messages.slice(prevCount);
            const lastAssistant = [...newMessages].reverse().find((m) => m.role === 'assistant');
            if (lastAssistant) {
                const text = assistantAnnounceText(lastAssistant);
                if (text) {
                    setLiveAnnouncement(
                        t('avatar.messageFrom', { name: config.avatarName, text }),
                    );
                }
            }
            announcedMessageCountRef.current = messages.length;
            prevTypingForAnnounceRef.current = typing;
            return;
        }

        if (messages.length < prevCount) {
            announcedMessageCountRef.current = messages.length;
        }

        if (typing && !prevTypingForAnnounceRef.current) {
            setLiveAnnouncement(t('avatar.typing', { name: config.avatarName }));
        }
        prevTypingForAnnounceRef.current = typing;
    }, [messages, typing, t, config.avatarName]);

    // Shrink-wrap user bubbles to the width of their longest wrapped line
    useLayoutEffect(() => {
        const container = messagesContainerRef.current;
        if (!container) return;

        container
            .querySelectorAll<HTMLElement>('.avatar-chat-msg.user .avatar-chat-bubble')
            .forEach((el) => {
                el.style.width = '';
                const textNode = Array.from(el.childNodes).find(
                    (n) => n.nodeType === Node.TEXT_NODE && n.textContent?.trim()
                );
                if (!textNode) return;

                const range = document.createRange();
                range.selectNodeContents(textNode);
                const rects = Array.from(range.getClientRects()).filter((r) => r.width > 0);
                if (rects.length <= 1) return;

                const maxLine = Math.max(...rects.map((r) => r.width));
                const cs = getComputedStyle(el);
                const pad =
                    (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
                const border =
                    (parseFloat(cs.borderLeftWidth) || 0) + (parseFloat(cs.borderRightWidth) || 0);
                el.style.width = `${Math.ceil(maxLine + pad + border + 2)}px`;
            });
    }, [messages, typing]);

    useEffect(() => {
        // WCAG 2.4.3 (Focus Order) + APG dialog pattern: remember the element
        // that opened the chat so we can restore focus to it on close.
        previouslyFocusedRef.current =
            (document.activeElement as HTMLElement | null) ?? null;
        // Opening focus: chrome (back/close) first so Tab reaches header controls before messages.
        requestAnimationFrame(() => {
            const root = overlayRootRef.current;
            const chrome =
                root?.querySelector<HTMLElement>('.avatar-chat-back-btn') ??
                root?.querySelector<HTMLElement>('.avatar-chat-close-btn, .cu-panel-close-btn');
            if (chrome) {
                chrome.focus({ preventScroll: true });
                return;
            }
            inputRef.current?.focus({ preventScroll: true });
        });
        sendMessage('movementInputControl', { enabled: false });
        return () => {
            sendMessage('movementInputControl', { enabled: true });
            const opener = previouslyFocusedRef.current;
            if (opener && document.body.contains(opener)) {
                try { opener.focus({ preventScroll: true }); } catch { opener.focus(); }
            }
        };
    }, []);

    const handleDismiss = onBack ?? onClose;

    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') handleDismiss();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [handleDismiss]);

    useEffect(() => {
        // Cancel any in-flight utterance when the overlay unmounts.
        return () => {
            speechControllerRef.current?.cancel();
            speechControllerRef.current = null;
        };
    }, []);

    const clearAvatarMicMaxTimer = useCallback(() => {
        if (avatarMicMaxTimerRef.current) {
            clearTimeout(avatarMicMaxTimerRef.current);
            avatarMicMaxTimerRef.current = null;
        }
    }, []);

    const releaseAvatarMicStream = useCallback(() => {
        const stream = avatarMicStreamRef.current;
        if (stream) {
            stream.getTracks().forEach((t) => t.stop());
            avatarMicStreamRef.current = null;
        }
    }, []);

    const submitAvatarMicAudio = useCallback(async (blob: Blob, mimeType: string) => {
        const controller = new AbortController();
        avatarMicAbortRef.current?.abort();
        avatarMicAbortRef.current = controller;
        setAvatarMicStatus('transcribing');
        setAvatarMicErrorKey(null);

        try {
            const result = await transcribeSpeechAudio({
                audio: blob,
                mimeType,
                language: speechSttLanguageFor(i18n.language),
                requestId: createAvatarSpeechRequestId(),
                signal: controller.signal,
            });
            const transcript = String(result.text || '').trim();
            if (!transcript) {
                setAvatarMicErrorKey('avatar.voiceInputNoSpeech');
                return;
            }
            setInput(transcript);
            setAvatarMicErrorKey(null);
            requestAnimationFrame(() => inputRef.current?.focus());
        } catch (err) {
            if (!isAbortError(err)) {
                setAvatarMicErrorKey(avatarMicErrorKeyFor(err));
            }
        } finally {
            if (avatarMicAbortRef.current === controller) avatarMicAbortRef.current = null;
            setAvatarMicStatus('idle');
        }
    }, [i18n.language]);

    const handleAvatarMicRecorderStop = useCallback(() => {
        clearAvatarMicMaxTimer();
        releaseAvatarMicStream();

        const discard = avatarMicDiscardStopRef.current;
        const chunks = avatarMicChunksRef.current;
        const mimeType = avatarMicMimeTypeRef.current || 'application/octet-stream';
        avatarMicDiscardStopRef.current = false;
        avatarMicChunksRef.current = [];
        avatarMicRecorderRef.current = null;

        if (discard) {
            setAvatarMicStatus('idle');
            return;
        }

        const blob = new Blob(chunks, { type: mimeType });
        if (!blob.size) {
            setAvatarMicStatus('idle');
            setAvatarMicErrorKey('avatar.voiceInputNoSpeech');
            return;
        }

        void submitAvatarMicAudio(blob, mimeType);
    }, [clearAvatarMicMaxTimer, releaseAvatarMicStream, submitAvatarMicAudio]);

    const stopAvatarVoiceInput = useCallback((discard = false) => {
        clearAvatarMicMaxTimer();
        const recorder = avatarMicRecorderRef.current;
        if (recorder && recorder.state !== 'inactive') {
            avatarMicDiscardStopRef.current = discard;
            try {
                recorder.stop();
            } catch {
                avatarMicRecorderRef.current = null;
                avatarMicChunksRef.current = [];
                releaseAvatarMicStream();
                setAvatarMicStatus('idle');
                setAvatarMicErrorKey('avatar.voiceInputFailed');
            }
            return;
        }

        releaseAvatarMicStream();
        avatarMicRecorderRef.current = null;
        avatarMicChunksRef.current = [];
        setAvatarMicStatus('idle');
    }, [clearAvatarMicMaxTimer, releaseAvatarMicStream]);

    const startAvatarVoiceInput = useCallback(async () => {
        if (
            typeof window === 'undefined' ||
            avatarMicStatus !== 'idle' ||
            avatarMicStarting
        ) {
            return;
        }
        if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
            setAvatarMicErrorKey('avatar.voiceInputRecordingUnsupported');
            return;
        }

        const controller = new AbortController();
        avatarMicAbortRef.current?.abort();
        avatarMicAbortRef.current = controller;
        setAvatarMicStarting(true);
        setAvatarMicErrorKey(null);

        try {
            const capabilities = await fetchSpeechCapabilities({ signal: controller.signal });
            if (capabilities.stt.status !== 'ready') {
                setAvatarMicErrorKey('avatar.voiceInputServiceUnavailable');
                return;
            }

            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            if (controller.signal.aborted) {
                stream.getTracks().forEach((track) => track.stop());
                return;
            }

            const preferredMimeType = getPreferredAvatarMicMimeType();
            avatarMicStreamRef.current = stream;
            const recorder = new MediaRecorder(
                stream,
                preferredMimeType ? { mimeType: preferredMimeType } : undefined,
            );
            avatarMicRecorderRef.current = recorder;
            avatarMicChunksRef.current = [];
            avatarMicMimeTypeRef.current =
                recorder.mimeType || preferredMimeType || 'application/octet-stream';
            avatarMicDiscardStopRef.current = false;

            recorder.ondataavailable = (event) => {
                if (event.data.size > 0) avatarMicChunksRef.current.push(event.data);
            };
            recorder.onstop = handleAvatarMicRecorderStop;
            recorder.onerror = () => {
                avatarMicDiscardStopRef.current = true;
                setAvatarMicErrorKey('avatar.voiceInputFailed');
                stopAvatarVoiceInput(true);
            };
            recorder.start();
            setAvatarMicStatus('recording');

            const maxDurationMs = Math.max(1, capabilities.stt.max_duration_s || 60) * 1000;
            avatarMicMaxTimerRef.current = setTimeout(() => {
                stopAvatarVoiceInput();
            }, maxDurationMs);
        } catch (err) {
            if (!isAbortError(err)) {
                releaseAvatarMicStream();
                setAvatarMicStatus('idle');
                setAvatarMicErrorKey(avatarMicErrorKeyFor(err));
            }
        } finally {
            if (avatarMicAbortRef.current === controller) avatarMicAbortRef.current = null;
            setAvatarMicStarting(false);
        }
    }, [
        avatarMicStarting,
        avatarMicStatus,
        handleAvatarMicRecorderStop,
        releaseAvatarMicStream,
        stopAvatarVoiceInput,
    ]);

    useEffect(() => () => {
        avatarMicAbortRef.current?.abort();
        stopAvatarVoiceInput(true);
    }, [stopAvatarVoiceInput]);

    const handleSend = () => {
        const text = input.trim();
        if (!text) return;
        onUserMessage?.({ role: 'user', text });
        setInput('');
        onSend?.(text);
        inputRef.current?.focus();
    };

    const canSend = input.trim().length > 0;

    const handleQuickAction = (actionId: string, label: string) => {
        onUserMessage?.({ role: 'user', text: label });
        onQuickAction?.(actionId);
    };

    const currentLanguageId = settingsLanguageIdForI18nCode(i18n.language);

    const handleLanguagePickerChange = useCallback(
        (messageIndex: number, id: SettingsLanguageId) => {
            if (id === currentLanguageId) {
                chat.conversation.updateMessage(config.avatarId, messageIndex, {
                    languageSwitchConfirmText: undefined,
                    languageSwitchConfirmLang: undefined,
                    languageSwitchPendingId: undefined,
                });
                return;
            }
            const languageName = settingsLanguageLabel(id);
            chat.conversation.updateMessage(config.avatarId, messageIndex, {
                languageSwitchConfirmText: t('avatar.languageSwitchConfirm', { language: languageName }),
                languageSwitchConfirmLang: i18n.language,
                languageSwitchPendingId: id,
            });
        },
        [chat.conversation, config.avatarId, currentLanguageId, i18n.language, t],
    );

    const handleLanguageSwitchYes = useCallback(
        (messageIndex: number) => {
            const msgs = chat.conversation.getMessages(config.avatarId);
            const msg = msgs[messageIndex];
            if (!msg || msg.languageSwitchConfirmed === 'yes') return;
            const pendingId = msg.languageSwitchPendingId;
            if (!pendingId) return;
            const langEntry = SETTINGS_LANGUAGES.find((o) => o.id === pendingId);
            applyCuLanguageChange(pendingId, i18n, { confirm: true });
            const newI18nCode = langEntry?.i18nCode ?? i18n.language.split('-')[0];
            const confirmText = msg.languageSwitchConfirmText ?? msg.text;
            chat.conversation.updateMessage(config.avatarId, messageIndex, {
                text: confirmText,
                lang: msg.languageSwitchConfirmLang ?? msg.lang,
                languageSwitchConfirmed: 'yes',
            });
            const successText = i18n.getFixedT(newI18nCode)('avatar.languageSwitchDone');
            chat.conversation.addMessage(config.avatarId, {
                role: 'assistant',
                text: successText,
                lang: newI18nCode,
            });
        },
        [chat.conversation, config.avatarId, i18n],
    );

    const handleLanguageSwitchNo = useCallback(
        (messageIndex: number) => {
            chat.conversation.updateMessage(config.avatarId, messageIndex, {
                languageSwitchConfirmText: undefined,
                languageSwitchConfirmLang: undefined,
                languageSwitchPendingId: undefined,
            });
        },
        [chat.conversation, config.avatarId],
    );

    const handleBackdropClick = (e: React.MouseEvent) => {
        if (hideBackdrop) return;
        if (sheetRef.current && !sheetRef.current.contains(e.target as Node)) {
            onClose();
        }
    };

    const showPortrait = (index: number): boolean => {
        if (messages[index]?.role !== 'assistant') return false;
        const next = messages[index + 1];
        return !next || next.role !== 'assistant';
    };

    const handleListenClick = (text: string, messageIndex: number, msgLang?: string) => {
        if (ttsPlayingMessageIndex === messageIndex) {
            speechControllerRef.current?.cancel();
            speechControllerRef.current = null;
            setTtsPlayingMessageIndex(null);
            return;
        }
        speechControllerRef.current?.cancel();
        const plain = text.replace(/\s*\n+\s*/g, ' ').trim();
        if (!plain) return;
        // Voice language must match the language of the *text*, not the UI:
        // AI replies in fr/es UIs come back in English (backend doesn't yet
        // support those locales), so pronouncing them with a French voice
        // would mangle the words. Fall back to UI language for everything
        // else (i18n greetings, user input, quick-action labels).
        speechControllerRef.current = speakText(plain, {
            uiLang: msgLang ?? i18n.language,
            voiceProfile: config.voiceProfile,
            onStart: () => setTtsPlayingMessageIndex(messageIndex),
            onEnd: () => setTtsPlayingMessageIndex(null),
            onError: () => setTtsPlayingMessageIndex(null),
        });
    };

    const keyboardOpenClass = visualViewport.keyboardLikelyOpen
        ? ' avatar-chat--keyboard-open'
        : '';

    return (
        <div ref={overlayRootRef} className="avatar-chat-overlay-root">
            <div
                className={`avatar-chat-backdrop${hideBackdrop ? ' avatar-chat-backdrop--solid' : ''}${keyboardOpenClass}`}
                style={fixedViewportStyle}
                onClick={handleBackdropClick}
            />
            {chatBgUrl && (
                <div
                    className={`avatar-chat-character-bg${keyboardOpenClass}`}
                    style={fixedViewportStyle}
                    aria-hidden="true"
                >
                    <img
                        src={chatBgUrl}
                        alt=""
                        className="avatar-chat-character-bg__img"
                        draggable={false}
                    />
                </div>
            )}
            {onBack && (
                <>
                    <button
                        type="button"
                        className="avatar-chat-back-btn"
                        onClick={onBack}
                        aria-label={t('avatar.backToSearch')}
                        title={t('avatar.back')}
                    >
                        <svg width={18} height={18} viewBox="0 0 18 18" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
                            <path d="M11.25 4.5L6.75 9L11.25 13.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                    </button>
                    <button
                        type="button"
                        className="avatar-chat-hamburger-btn"
                        onClick={() => {
                            onBack();
                            setTimeout(() =>
                                window.dispatchEvent(new Event('cu-controls-reopen-menu')), 120
                            );
                        }}
                        aria-label={t('controls.openControls')}
                        title={t('controls.openControls')}
                    >
                        <img src={cuListSvg} alt="" className="avatar-chat-hamburger-icon" draggable={false} />
                    </button>
                </>
            )}
            {!onBack && (
                <PanelCloseButton
                    className="avatar-chat-close-btn"
                    onClick={onClose}
                />
            )}
            <div
                className={`avatar-chat-container${hideBackdrop ? ' avatar-chat-container--above-controls' : ''}${keyboardOpenClass}`}
                style={fixedViewportStyle}
                onClick={handleBackdropClick}
            >
                <div
                    ref={sheetRef}
                    className="avatar-chat-sheet"
                    tabIndex={-1}
                    onClick={e => e.stopPropagation()}
                    onKeyDown={e => e.stopPropagation()}
                    onKeyUp={e => e.stopPropagation()}
                >
                    <div className={`avatar-chat-panel${showCharacterBackground ? ' avatar-chat-panel--with-character' : ''}`}>
                        <div ref={messagesContainerRef} className="avatar-chat-messages">
                            <div
                                className="sr-only"
                                role="status"
                                aria-live="polite"
                                aria-atomic="true"
                            >
                                {liveAnnouncement}
                            </div>
                            <div className="avatar-chat-messages-spacer" />
                            {messages.map((m, i) => {
                                const confirmText = m.languageSwitchConfirmText;
                                const showLanguageSwitchUi = Boolean(m.showLanguagePicker);
                                const showConfirmButtons =
                                    showLanguageSwitchUi && Boolean(confirmText);
                                const showPicker =
                                    showLanguageSwitchUi && !confirmText;
                                const yesSelected = m.languageSwitchConfirmed === 'yes';
                                const displayText = confirmText ?? m.text;
                                const displayLang = confirmText
                                    ? (m.languageSwitchConfirmLang ?? m.lang)
                                    : m.lang;
                                const confirmTextId = `avatar-chat-lang-confirm-${i}`;
                                const confirmLabels = confirmText
                                    ? i18n.getFixedT(
                                          m.languageSwitchConfirmLang ?? i18n.language,
                                      )
                                    : t;

                                return (
                                <div key={i} className={`avatar-chat-msg ${m.role}`}>
                                    {m.role === 'assistant' && showPortrait(i) && avatarImgUrl ? (
                                        <AvatarPortrait
                                            ref={i === 0 ? avatarFocusRef : undefined}
                                            src={avatarImgUrl}
                                            alt={config.avatarName}
                                        />
                                    ) : m.role === 'assistant' ? (
                                        <div className="avatar-chat-portrait-spacer" />
                                    ) : null}
                                    <div className="avatar-chat-msg-body">
                                        <div className={`avatar-chat-bubble${m.isError ? ' avatar-chat-bubble--error' : ''}`}>
                                            {m.role === 'assistant' ? (
                                                <>
                                                    <div className="avatar-chat-bubble-head">
                                                        <p
                                                            id={showConfirmButtons ? confirmTextId : undefined}
                                                            className="avatar-chat-bubble-text"
                                                        >
                                                            {displayText}
                                                        </p>
                                                        {!m.isError && (
                                                            <button
                                                                type="button"
                                                                className={`avatar-chat-speaker ${
                                                                    ttsPlayingMessageIndex === i
                                                                        ? 'avatar-chat-speaker--playing'
                                                                        : ''
                                                                }`}
                                                                title={t('avatar.listen')}
                                                                aria-label={t('avatar.listen')}
                                                                aria-pressed={ttsPlayingMessageIndex === i}
                                                                onClick={() =>
                                                                    handleListenClick(displayText, i, displayLang)
                                                                }
                                                            >
                                                                <TtsSpeakerIcon className="avatar-chat-speaker-icon" />
                                                            </button>
                                                        )}
                                                    </div>
                                                    {showConfirmButtons ? (
                                                        <div
                                                            role="group"
                                                            aria-labelledby={confirmTextId}
                                                            className="avatar-chat-actions avatar-chat-actions--in-bubble avatar-chat-actions--language-confirm"
                                                        >
                                                            <button
                                                                type="button"
                                                                className={`avatar-chat-lang-confirm-btn${
                                                                    yesSelected
                                                                        ? ' avatar-chat-lang-confirm-btn--selected'
                                                                        : ''
                                                                }`}
                                                                aria-describedby={confirmTextId}
                                                                aria-pressed={yesSelected}
                                                                disabled={yesSelected}
                                                                onClick={() => handleLanguageSwitchYes(i)}
                                                            >
                                                                <LangConfirmArrowIcon className="avatar-chat-lang-confirm-btn__arrow" />
                                                                <span className="avatar-chat-lang-confirm-btn__label">
                                                                    {confirmLabels('avatar.languageSwitchYes')}
                                                                </span>
                                                            </button>
                                                            <button
                                                                type="button"
                                                                className="avatar-chat-lang-confirm-btn"
                                                                aria-describedby={confirmTextId}
                                                                disabled={yesSelected}
                                                                onClick={() => handleLanguageSwitchNo(i)}
                                                            >
                                                                <LangConfirmArrowIcon className="avatar-chat-lang-confirm-btn__arrow" />
                                                                <span className="avatar-chat-lang-confirm-btn__label">
                                                                    {confirmLabels('avatar.languageSwitchNo')}
                                                                </span>
                                                            </button>
                                                        </div>
                                                    ) : null}
                                                    {showPicker ? (
                                                        <div className="avatar-chat-actions avatar-chat-actions--in-bubble avatar-chat-language-picker">
                                                            <LanguageDropdown
                                                                variant="chat"
                                                                value={currentLanguageId}
                                                                onChange={(id) =>
                                                                    handleLanguagePickerChange(i, id)
                                                                }
                                                            />
                                                        </div>
                                                    ) : null}
                                                    {m.quickActions && m.quickActions.length > 0 ? (
                                                        <div className="avatar-chat-actions avatar-chat-actions--in-bubble">
                                                            {m.quickActions.map(qa => (
                                                                <button
                                                                    key={qa.id}
                                                                    type="button"
                                                                    className={`avatar-chat-action-btn ${
                                                                        qa.label.length > 22
                                                                            ? 'avatar-chat-action-btn--long'
                                                                            : ''
                                                                    }${
                                                                        isDarkMode &&
                                                                        pressedQuickActionId === qa.id
                                                                            ? ' avatar-chat-action-btn--pressed'
                                                                            : ''
                                                                    }`}
                                                                    onPointerDown={() => {
                                                                        if (!isDarkMode) return;
                                                                        flushSync(() =>
                                                                            setPressedQuickActionId(qa.id)
                                                                        );
                                                                    }}
                                                                    onPointerUp={() => {
                                                                        setPressedQuickActionId(null);
                                                                    }}
                                                                    onPointerLeave={() => {
                                                                        setPressedQuickActionId(null);
                                                                    }}
                                                                    onPointerCancel={() => {
                                                                        setPressedQuickActionId(null);
                                                                    }}
                                                                    onClick={(e) => {
                                                                        handleQuickAction(
                                                                            qa.id,
                                                                            qa.label
                                                                        );
                                                                        setPressedQuickActionId(null);
                                                                        if (isDarkMode) {
                                                                            window.setTimeout(
                                                                                () =>
                                                                                    e.currentTarget.blur(),
                                                                                0
                                                                            );
                                                                        }
                                                                    }}
                                                                >
                                                                    {qa.label}
                                                                </button>
                                                            ))}
                                                        </div>
                                                    ) : null}
                                                </>
                                            ) : (
                                                truncateLongWords(m.text)
                                            )}
                                        </div>
                                    </div>
                                </div>
                                );
                            })}
                            {typing && (
                                <div className="avatar-chat-msg assistant">
                                    {avatarImgUrl ? (
                                        <AvatarPortrait src={avatarImgUrl} alt={config.avatarName} />
                                    ) : (
                                        <div className="avatar-chat-portrait-spacer" />
                                    )}
                                    <div className="avatar-chat-msg-body">
                                        <div className="avatar-chat-bubble avatar-chat-bubble--typing">
                                            <span className="avatar-chat-typing-dot" />
                                            <span className="avatar-chat-typing-dot" />
                                            <span className="avatar-chat-typing-dot" />
                                        </div>
                                    </div>
                                </div>
                            )}
                            <div ref={messagesEndRef} />
                        </div>
                    </div>

                    {/* Täysleveä pohja: reunat kiinni näyttöön, yläkulmat pyöristetyt */}
                    <div className="avatar-chat-input-dock">
                        <div className="avatar-chat-input-row">
                            <form
                                className="avatar-chat-input-bar"
                                onSubmit={e => {
                                    e.preventDefault();
                                    e.stopPropagation();
                                    handleSend();
                                }}
                            >
                                <div className="avatar-chat-input-wrapper">
                                    <input
                                        ref={inputRef}
                                        className="avatar-chat-input"
                                        type="text"
                                        value={input}
                                        onChange={e => setInput(e.target.value)}
                                        placeholder={t('avatar.askQuestion')}
                                        aria-label={t('avatar.askQuestion')}
                                        onKeyDownCapture={e => {
                                            e.nativeEvent?.stopImmediatePropagation?.();
                                            e.stopPropagation();
                                        }}
                                        onKeyUpCapture={e => {
                                            e.nativeEvent?.stopImmediatePropagation?.();
                                            e.stopPropagation();
                                        }}
                                    />
                                </div>
                                {canSend && !isDarkMode ? (
                                    <button
                                        type="submit"
                                        className="avatar-chat-send-btn"
                                        title={t('common.send')}
                                        aria-label={t('avatar.sendMessage')}
                                        onMouseDown={e => {
                                            e.preventDefault();
                                        }}
                                    >
                                        <svg
                                            className="avatar-chat-send-icon"
                                            viewBox="0 0 23 23"
                                            fill="none"
                                            xmlns="http://www.w3.org/2000/svg"
                                            aria-hidden
                                        >
                                            <path
                                                d="M21.563 11.4905C21.5636 11.7466 21.4958 11.9983 21.3666 12.2194C21.2374 12.4406 21.0515 12.6232 20.828 12.7483L5.74112 21.3744C5.52462 21.4972 5.2802 21.5621 5.03134 21.5631C4.80204 21.5619 4.57637 21.5058 4.37316 21.3996C4.16994 21.2934 3.99509 21.1401 3.86319 20.9525C3.73128 20.765 3.64616 20.5486 3.61493 20.3214C3.5837 20.0942 3.60726 19.8629 3.68365 19.6467L6.10949 12.4635C6.1332 12.3933 6.17804 12.3321 6.23787 12.2884C6.29771 12.2446 6.3696 12.2204 6.44371 12.2191H12.9378C13.0363 12.2194 13.1338 12.1993 13.2243 12.1603C13.3148 12.1212 13.3962 12.0639 13.4636 11.9921C13.531 11.9202 13.5829 11.8352 13.6161 11.7425C13.6493 11.6497 13.6631 11.5511 13.6565 11.4528C13.6402 11.2679 13.5547 11.0961 13.4171 10.9716C13.2795 10.8472 13.0999 10.7793 12.9144 10.7816H6.44551C6.37032 10.7816 6.29703 10.758 6.23594 10.7142C6.17485 10.6704 6.12906 10.6085 6.105 10.5372L3.67916 3.35495C3.5826 3.07966 3.5721 2.7815 3.64903 2.5001C3.72596 2.21869 3.88669 1.96735 4.10987 1.77946C4.33305 1.59158 4.60812 1.47604 4.89852 1.44821C5.18892 1.42037 5.48092 1.48156 5.73573 1.62363L20.8298 10.2389C21.052 10.3638 21.237 10.5455 21.3658 10.7655C21.4946 10.9854 21.5627 11.2356 21.563 11.4905Z"
                                                fill="currentColor"
                                            />
                                        </svg>
                                    </button>
                                ) : null}
                            </form>
                            {isDarkMode && canSend && !avatarMicRecording && !avatarMicTranscribing && !avatarMicStarting ? (
                                <button
                                    type="button"
                                    className="avatar-chat-dock-send-fab"
                                    title={t('common.send')}
                                    aria-label={t('avatar.sendMessage')}
                                    onClick={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        handleSend();
                                    }}
                                >
                                    <img
                                        src={avatarChatSendDarkSvg}
                                        alt=""
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        className="avatar-chat-dock-send-fab__icon"
                                    />
                                </button>
                            ) : (
                                <MicButton
                                    className="avatar-chat-mic-outside"
                                    title={avatarMicRecording ? t('avatar.voiceInputListening') : t('avatar.voiceInput')}
                                    aria-label={avatarMicRecording ? t('avatar.voiceInputListening') : t('avatar.voiceInput')}
                                    pressed={avatarMicRecording}
                                    disabled={avatarMicDisabled}
                                    onClick={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        if (avatarMicDisabled) return;
                                        if (avatarMicRecording) stopAvatarVoiceInput();
                                        else startAvatarVoiceInput();
                                    }}
                                />
                            )}
                        </div>
                        {avatarMicStatusText ? (
                            <div
                                className={`avatar-chat-voice-status${
                                    avatarMicErrorKey ? ' avatar-chat-voice-status--error' : ''
                                }`}
                                role={avatarMicErrorKey ? 'alert' : 'status'}
                                aria-live="polite"
                            >
                                {avatarMicStatusText}
                            </div>
                        ) : null}
                    </div>
                </div>
            </div>
        </div>
    );
};

const AvatarChatOverlay: React.FC = () => {
    const ctrl = useControl();
    if (!ctrl.avatarChatOpen || !ctrl.avatarChatConfig) return null;
    return <AvatarChatOverlayInner />;
};

export default AvatarChatOverlay;
