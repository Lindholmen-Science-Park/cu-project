import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { flushSync } from 'react-dom';
import './AvatarChatOverlay.css';
import { MicButton } from '../../../../components/mic/MicButton';
import { HourglassDurationIcon, MainMenuBarsIcon, sendDarkUrl } from '@icons/FigmaIcons';
import PanelCloseButton from '../../../cu/controls/PanelCloseButton';
import '../../../cu/controls/PanelCloseButton.css';
import { NavigationArrowLeftIcon } from '../../widgets/NavigationIcons';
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
    ttsErrorKeyForCode,
    type AvatarVoiceProfile,
    type SpeechController,
    type TtsErrorI18nKey,
    type TtsPlaybackStatus,
} from '../../../../services/speechSynthesis';
import {
    useGatewaySttRecorder,
    type GatewaySttRecorderErrorCode,
} from '../../../../services/useGatewaySttRecorder';
import LanguageDropdown from '../../../cu/controls/LanguageDropdown';
import type { SettingsLanguageId } from '../../../cu/types';
import { npcPortraitSrc, searchChatPortraitSrc } from '@icons/npcPortraitIcons';
import TtsSpeakerIcon from '../TtsSpeakerIcon';
import { resolveInteractionConfigString } from '../../utils/cmsLocalizedString';
import { supersededSettings, type AiChatActionEntry } from '../../../../services/aiChatActions';
import AiChatActionBlock from './AiChatActionBlock';

const MAX_WORD_LENGTH = 60;
type AvatarMicErrorKey =
    | 'avatar.voiceInputServiceUnavailable'
    | 'avatar.voiceInputPermissionDenied'
    | 'avatar.voiceInputNoSpeech'
    | 'avatar.voiceInputBusy'
    | 'avatar.voiceInputRecordingUnsupported'
    | 'avatar.voiceInputFailed';

function avatarMicErrorKeyForCode(code: GatewaySttRecorderErrorCode): AvatarMicErrorKey {
    switch (code) {
        case 'service_unavailable':
            return 'avatar.voiceInputServiceUnavailable';
        case 'permission_denied':
            return 'avatar.voiceInputPermissionDenied';
        case 'no_speech':
            return 'avatar.voiceInputNoSpeech';
        case 'busy':
            return 'avatar.voiceInputBusy';
        case 'recording_unsupported':
            return 'avatar.voiceInputRecordingUnsupported';
        case 'failed':
        default:
            return 'avatar.voiceInputFailed';
    }
}

/** Visible assistant copy for screen-reader status announcements (WCAG 4.1.3). */
function assistantAnnounceText(m: AvatarChatMessage): string {
    return m.text.trim();
}

function sameSagaAvatar(a: string, b: string): boolean {
    const norm = (id: string) => id.trim().toLowerCase().replace(/^avatar_/, '');
    return norm(a) === norm(b);
}

function truncateLongWords(text: string): string {
    return text.replace(/\S+/g, (word) =>
        word.length > MAX_WORD_LENGTH ? word.slice(0, MAX_WORD_LENGTH) + '\u2026' : word
    );
}

function resolveChatBackgroundImage(filename: string | undefined): string | undefined {
    if (!filename) return undefined;
    const raw = filename.trim();
    if (raw.startsWith('http://') || raw.startsWith('https://')) {
        return raw;
    }
    return undefined;
}

/** 32×32 circular NPC portrait (CMS iconUrl, or lemon empty circle). */
const AvatarPortrait = React.forwardRef<HTMLSpanElement, { src?: string; alt: string }>(
    function AvatarPortrait({ src, alt }, ref) {
        return (
            <span
                ref={ref}
                className="avatar-chat-portrait"
                role="img"
                aria-label={alt}
                tabIndex={-1}
            >
                {src ? (
                    <img
                        src={src}
                        alt=""
                        width={32}
                        height={32}
                        draggable={false}
                        className="avatar-chat-portrait-img"
                    />
                ) : null}
            </span>
        );
    },
);


export interface QuickAction {
    id: string;
    label: string | Record<string, string>;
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
    /** When true, render in-bubble language switch UI (picker or Yes/No confirm). */
    showLanguagePicker?: boolean;
    /** `picker` — dropdown, immediate switch; `confirm` — API from/to Yes/No. */
    languageSwitchMode?: 'picker' | 'confirm';
    /** UI locale for Yes/No labels and TTS in the confirm flow (`action_payload.from`). */
    languageSwitchConfirmLang?: string;
    /** Target language (`action_payload.to`) while awaiting Yes. */
    languageSwitchPendingId?: SettingsLanguageId;
    /** Set after the user taps Yes — keeps confirm row visible with Yes highlighted. */
    languageSwitchConfirmed?: 'yes';
    /** Saga `actions` for this reply. Absent on older language-switch replies. */
    chatActions?: AiChatActionEntry[];
}

export interface AvatarChatConfig {
    avatarId: string;
    avatarName: string;
    avatarImage?: string;
    greeting: string | Record<string, string>;
    quickActions?: QuickAction[];
    /** USD prim path of the NPC (CMS placement). Used to hide the 3D avatar while the chat overlay is open. */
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
    const messagesContainerRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLInputElement>(null);
    const overlayRootRef = useRef<HTMLDivElement>(null);
    const sheetRef = useRef<HTMLDivElement>(null);
    const greetingSeeded = useRef(false);
    const avatarFocusRef = useRef<HTMLSpanElement>(null);
    useModalAccessibility(overlayRootRef);
    const previouslyFocusedRef = useRef<HTMLElement | null>(null);
    const speechControllerRef = useRef<SpeechController | null>(null);
    const [ttsPlayingMessageIndex, setTtsPlayingMessageIndex] = useState<number | null>(null);
    const [ttsPlaybackStatus, setTtsPlaybackStatus] = useState<TtsPlaybackStatus | null>(null);
    const [ttsErrorKey, setTtsErrorKey] = useState<TtsErrorI18nKey | null>(null);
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

    const avatarImgUrl = chat.chatOpenSource === 'search'
        ? searchChatPortraitSrc(config.avatarImage)
        : npcPortraitSrc({
            avatarId: config.avatarId,
            avatarImage: config.avatarImage,
        });
    const chatBgUrl = showCharacterBackground
        ? resolveChatBackgroundImage(config.chatBackgroundImage)
        : undefined;
    const liveCmsConfig = sameSagaAvatar(config.avatarId, chat.welcomeAvatarChatConfig.avatarId)
        ? chat.welcomeAvatarChatConfig
        : config;
    const cmsQuickActions = (liveCmsConfig.quickActions && liveCmsConfig.quickActions.length > 0)
        ? liveCmsConfig.quickActions
        : config.quickActions;
    const normalizedGreeting =
        resolveInteractionConfigString(liveCmsConfig.greeting || config.greeting, i18n.language, t)
        || t('streaming.defaultGreeting');
    const handleAvatarTranscript = useCallback((transcript: string) => {
        setInput(transcript);
        requestAnimationFrame(() => inputRef.current?.focus());
    }, []);
    const avatarMic = useGatewaySttRecorder({
        context: 'avatar',
        uiLanguage: i18n.language,
        onTranscript: handleAvatarTranscript,
    });
    const avatarMicRecording = avatarMic.isRecording;
    const avatarMicTranscribing = avatarMic.isTranscribing;
    const avatarMicDisabled = avatarMicTranscribing;
    const avatarMicActive = avatarMic.isStarting || avatarMicRecording;
    const avatarMicStatusActive = avatarMicActive || avatarMicTranscribing;
    const avatarMicStatusText = avatarMic.errorCode
        ? t(avatarMicErrorKeyForCode(avatarMic.errorCode))
        : avatarMicTranscribing
            ? t('avatar.voiceInputTranscribing')
            : avatarMic.isStarting
                ? t('avatar.voiceInputStarting')
                : avatarMicRecording
                    ? t('common.recording')
                : '';
    const avatarMicButtonLabel = avatarMicTranscribing
        ? t('avatar.voiceInputTranscribing')
        : avatarMic.isStarting
            ? t('avatar.voiceInputStarting')
            : avatarMicRecording
                ? t('avatar.voiceInputListening')
                : t('avatar.voiceInput');
    const ttsStatusText = ttsErrorKey
        ? t(ttsErrorKey)
        : ttsPlaybackStatus === 'preparing'
            ? t('common.ttsPreparing')
            : ttsPlaybackStatus === 'playing'
                ? t('common.ttsPlaying')
                : '';

    // Seed the greeting into the store if this avatar has no messages yet.
    useEffect(() => {
        if (greetingSeeded.current) return;
        if (!externalMessages || externalMessages.length === 0) {
            greetingSeeded.current = true;
            onUserMessage?.({
                role: 'assistant',
                text: normalizedGreeting,
                quickActions: cmsQuickActions,
            });
        }
    }, [externalMessages, normalizedGreeting, cmsQuickActions, onUserMessage]);

    // Always reflect the current language for the initial greeting and quick actions.
    // The conversation store keeps the original seeded text, but we override the
    // first assistant message so a language switch takes effect immediately.
    const messages = useMemo(() => {
        const rawMessages = externalMessages ?? [];
        if (!rawMessages.length) return rawMessages;
        const first = rawMessages[0];
        if (first.role !== 'assistant') return rawMessages;
        return [
            { ...first, text: normalizedGreeting, quickActions: cmsQuickActions },
            ...rawMessages.slice(1),
        ];
    }, [externalMessages, normalizedGreeting, cmsQuickActions]);

    const mountedRef = useRef(false);

    const scrollToBottom = (instant: boolean) => {
        const el = messagesContainerRef.current;
        if (!el) return;
        const top = el.scrollHeight;
        if (instant) {
            el.scrollTop = top;
        } else {
            el.scrollTo({ top, behavior: 'smooth' });
        }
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
            scrollToBottom(false);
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
        // Cancel any in-flight TTS request/playback when the overlay unmounts.
        return () => {
            speechControllerRef.current?.cancel({ notify: false });
            speechControllerRef.current = null;
        };
    }, []);

    const handleSend = () => {
        const text = input.trim();
        if (!text) return;
        avatarMic.cleanup();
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
            if (id === currentLanguageId) return;
            applyCuLanguageChange(id, i18n, { confirm: true });
            chat.conversation.updateMessage(config.avatarId, messageIndex, {
                showLanguagePicker: false,
                languageSwitchMode: undefined,
            });
        },
        [chat.conversation, config.avatarId, currentLanguageId, i18n],
    );

    const handleLanguageSwitchYes = useCallback(
        (messageIndex: number) => {
            const msgs = chat.conversation.getMessages(config.avatarId);
            const msg = msgs[messageIndex];
            if (!msg || msg.languageSwitchConfirmed === 'yes') return;
            const pendingId = msg.languageSwitchPendingId;
            if (!pendingId) return;
            applyCuLanguageChange(pendingId, i18n, { confirm: true });
            chat.conversation.updateMessage(config.avatarId, messageIndex, {
                languageSwitchConfirmed: 'yes',
            });
        },
        [chat.conversation, config.avatarId, i18n],
    );

    const handleLanguageSwitchNo = useCallback(
        (messageIndex: number) => {
            chat.conversation.updateMessage(config.avatarId, messageIndex, {
                showLanguagePicker: false,
                languageSwitchMode: undefined,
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
            setTtsPlaybackStatus(null);
            setTtsErrorKey(null);
            return;
        }
        speechControllerRef.current?.cancel();
        setTtsErrorKey(null);
        setTtsPlaybackStatus(null);
        const plain = text.replace(/\s*\n+\s*/g, ' ').trim();
        if (!plain) return;
        // Gateway TTS language must match the text, not just the UI. AI replies
        // in fr/es UIs may be English because the AI backend maps unsupported
        // chat languages to en/sv, while localized greetings use the UI locale.
        speechControllerRef.current = speakText(plain, {
            uiLang: msgLang ?? i18n.language,
            voiceProfile: config.voiceProfile,
            onStart: () => {
                setTtsPlayingMessageIndex(messageIndex);
                setTtsPlaybackStatus('preparing');
            },
            onStatus: (status) => {
                setTtsPlayingMessageIndex(messageIndex);
                setTtsPlaybackStatus(status);
            },
            onEnd: () => {
                setTtsPlayingMessageIndex((prev) => (prev === messageIndex ? null : prev));
                setTtsPlaybackStatus(null);
            },
            onError: (error) => {
                setTtsErrorKey(ttsErrorKeyForCode(error.code));
            },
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
                        className="cu-round-icon-btn avatar-chat-back-btn"
                        onClick={onBack}
                        aria-label={t('avatar.backToSearch')}
                        title={t('avatar.back')}
                    >
                        <NavigationArrowLeftIcon
                            className="cu-round-icon-btn__icon"
                            width={23}
                            height={23}
                            aria-hidden
                        />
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
                        <MainMenuBarsIcon className="avatar-chat-hamburger-icon" width={23} height={23} aria-hidden />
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
                            {messages.map((m, i) => {
                                const showLanguageSwitchUi = Boolean(m.showLanguagePicker);
                                const showConfirmButtons =
                                    showLanguageSwitchUi && m.languageSwitchMode === 'confirm';
                                const showPicker =
                                    showLanguageSwitchUi && m.languageSwitchMode === 'picker';
                                const yesSelected = m.languageSwitchConfirmed === 'yes';
                                const displayText = m.text;
                                const displayLang = showConfirmButtons
                                    ? (m.languageSwitchConfirmLang ?? m.lang)
                                    : m.lang;
                                const confirmTextId = `avatar-chat-lang-confirm-${i}`;
                                const actionLabelId = `avatar-chat-actions-${i}`;
                                const confirmLabels = showConfirmButtons
                                    ? i18n.getFixedT(
                                          m.languageSwitchConfirmLang ?? i18n.language,
                                      )
                                    : t;

                                return (
                                <div key={i} className={`avatar-chat-msg ${m.role}`}>
                                    {m.role === 'assistant' && showPortrait(i) ? (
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
                                                            id={
                                                                showConfirmButtons
                                                                    ? confirmTextId
                                                                    : m.chatActions?.length
                                                                        ? actionLabelId
                                                                        : undefined
                                                            }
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
                                                                <TtsSpeakerIcon
                                                                    className="avatar-chat-speaker-icon"
                                                                    playing={ttsPlayingMessageIndex === i}
                                                                />
                                                            </button>
                                                        )}
                                                    </div>
                                                    {showConfirmButtons ? (
                                                        <div
                                                            role="group"
                                                            aria-labelledby={confirmTextId}
                                                            className={`avatar-chat-actions avatar-chat-actions--in-bubble avatar-chat-actions--language-confirm${
                                                                yesSelected
                                                                    ? ' avatar-chat-actions--language-confirm-settled'
                                                                    : ''
                                                            }`}
                                                        >
                                                            <button
                                                                type="button"
                                                                className={`avatar-chat-lang-confirm-btn${
                                                                    yesSelected
                                                                        ? ' avatar-chat-lang-confirm-btn--chosen'
                                                                        : ''
                                                                }`}
                                                                aria-describedby={confirmTextId}
                                                                aria-pressed={yesSelected}
                                                                disabled={yesSelected}
                                                                onClick={() => handleLanguageSwitchYes(i)}
                                                            >
                                                                <HourglassDurationIcon className="avatar-chat-lang-confirm-btn__icon" />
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
                                                                <HourglassDurationIcon className="avatar-chat-lang-confirm-btn__icon" />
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
                                                    {m.chatActions && m.chatActions.length > 0 ? (
                                                        <AiChatActionBlock
                                                            messageIndex={i}
                                                            entries={m.chatActions}
                                                            superseded={supersededSettings(messages, i)}
                                                            labelId={actionLabelId}
                                                        />
                                                    ) : null}
                                                    {m.quickActions && m.quickActions.length > 0 ? (
                                                        <div className="avatar-chat-actions avatar-chat-actions--in-bubble">
                                                            {m.quickActions.map(qa => {
                                                                const label = resolveInteractionConfigString(
                                                                    qa.label,
                                                                    i18n.language,
                                                                    t,
                                                                );
                                                                return (
                                                                <button
                                                                    key={qa.id}
                                                                    type="button"
                                                                    className={`avatar-chat-action-btn ${
                                                                        label.length > 22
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
                                                                            label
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
                                                                    {label}
                                                                </button>
                                                                );
                                                            })}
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
                                    <AvatarPortrait src={avatarImgUrl} alt={config.avatarName} />
                                    <div className="avatar-chat-msg-body">
                                        <div className="avatar-chat-bubble avatar-chat-bubble--typing essential-motion">
                                            <span className="avatar-chat-typing-dot essential-motion" />
                                            <span className="avatar-chat-typing-dot essential-motion" />
                                            <span className="avatar-chat-typing-dot essential-motion" />
                                        </div>
                                    </div>
                                </div>
                            )}
                        </div>
                    </div>

                    {/* Täysleveä pohja: reunat kiinni näyttöön, yläkulmat pyöristetyt */}
                    <div
                        className={`avatar-chat-input-dock${
                            avatarMicStatusActive ? ' avatar-chat-input-dock--voice-active' : ''
                        }`}
                    >
                        {ttsStatusText ? (
                            <div
                                className={`avatar-chat-tts-status${
                                    ttsErrorKey ? ' avatar-chat-tts-status--error' : ''
                                }`}
                                role={ttsErrorKey ? 'alert' : 'status'}
                                aria-live="polite"
                            >
                                {ttsStatusText}
                            </div>
                        ) : null}
                        {avatarMicStatusText && (avatarMic.errorCode || !avatarMicStatusActive) ? (
                            <div
                                className={`avatar-chat-voice-status${
                                    avatarMic.errorCode ? ' avatar-chat-voice-status--error' : ''
                                }${
                                    !avatarMic.errorCode && avatarMicStatusActive
                                        ? ' avatar-chat-voice-status--active'
                                        : ''
                                }${
                                    avatarMicTranscribing ? ' avatar-chat-voice-status--processing' : ''
                                }`}
                                role={avatarMic.errorCode ? 'alert' : 'status'}
                                aria-live="polite"
                            >
                                {avatarMicStatusText}
                            </div>
                        ) : null}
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
                                    {avatarMicStatusText && !avatarMic.errorCode && avatarMicStatusActive ? (
                                        <div
                                            className={`avatar-chat-voice-status avatar-chat-voice-status--active avatar-chat-voice-status--inline${
                                                avatarMicTranscribing ? ' avatar-chat-voice-status--processing' : ''
                                            }`}
                                            role="status"
                                            aria-live="polite"
                                        >
                                            {avatarMicStatusText}
                                        </div>
                                    ) : null}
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
                            {isDarkMode && canSend && !avatarMicStatusActive ? (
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
                                        src={sendDarkUrl}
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
                                    title={avatarMicButtonLabel}
                                    aria-label={avatarMicButtonLabel}
                                    pressed={avatarMicActive}
                                    activeIcon={avatarMicActive ? 'stop' : undefined}
                                    disabled={avatarMicDisabled}
                                    onClick={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        if (avatarMicDisabled) return;
                                        avatarMic.toggle();
                                    }}
                                />
                            )}
                        </div>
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
