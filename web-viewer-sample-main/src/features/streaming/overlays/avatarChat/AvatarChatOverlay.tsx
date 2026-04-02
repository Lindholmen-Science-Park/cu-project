import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { flushSync } from 'react-dom';
import './AvatarChatOverlay.css';
import avatarChatMicSvg from './Microphone.svg';
import avatarChatSendDarkSvg from './Send-dark.svg';
import avatarChatCloseSvg from './X.svg';
import cuListSvg from '../../../cu/List.svg';
import redAvatarImageUrl from '@kit-avatars/red_image.png';

const MAX_WORD_LENGTH = 60;
function truncateLongWords(text: string): string {
    return text.replace(/\S+/g, (word) =>
        word.length > MAX_WORD_LENGTH ? word.slice(0, MAX_WORD_LENGTH) + '\u2026' : word
    );
}

const avatarModules: Record<string, string> = {};
const rawModules = import.meta.glob(
    '@kit-avatars/*.{png,jpg,webp,svg}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawModules)) {
    const filename = path.split('/').pop();
    if (filename) avatarModules[filename] = url as string;
}

function resolveAvatarImage(filename: string | undefined): string | undefined {
    if (!filename) return undefined;
    return avatarModules[filename];
}

const chatBgModules: Record<string, string> = {};
const rawChatBgModules = import.meta.glob(
    './backgrounds/*.{png,jpg,webp,svg}',
    { eager: true, import: 'default' },
);
for (const [path, url] of Object.entries(rawChatBgModules)) {
    const filename = path.split('/').pop();
    if (filename) chatBgModules[filename] = url as string;
}

function resolveChatBackgroundImage(filename: string | undefined): string | undefined {
    if (!filename) return undefined;
    return chatBgModules[filename];
}

/** 32×32 Figma portrait: Lemon fill + circular clip (same structure as exported SVG, uses bundled PNG URL). */
const AvatarPortrait = React.forwardRef<HTMLSpanElement, { src: string; alt: string }>(
    function AvatarPortrait({ src, alt }, ref) {
        const clipId = React.useId().replace(/:/g, '');
        return (
            <span
                ref={ref}
                className="avatar-chat-portrait"
                role="img"
                aria-label={alt}
                tabIndex={-1}
            >
                <svg
                    width={32}
                    height={32}
                    viewBox="0 0 32 32"
                    fill="none"
                    xmlns="http://www.w3.org/2000/svg"
                    xmlnsXlink="http://www.w3.org/1999/xlink"
                    aria-hidden
                    focusable="false"
                    className="avatar-chat-portrait-svg"
                >
                    <defs>
                        <clipPath id={clipId}>
                            <circle cx={16} cy={16} r={16} />
                        </clipPath>
                    </defs>
                    <circle cx={16} cy={16} r={16} fill="#DCFF7D" />
                    <g clipPath={`url(#${clipId})`}>
                        {/* Figma: bg-size 163.125% 163.125%, position -9.8px 0 — 32 * 1.63125 ≈ 52.2 */}
                        <image
                            href={src}
                            x={-9.8}
                            y={0}
                            width={52.2}
                            height={52.2}
                            preserveAspectRatio="xMidYMid slice"
                        />
                    </g>
                </svg>
            </span>
        );
    },
);

/** Same female-preference TTS voice selection as `CUControls` search assistant */
function pickFemaleSpeechVoice(): SpeechSynthesisVoice | null {
    if (typeof window === 'undefined' || !window.speechSynthesis) return null;
    const voices = window.speechSynthesis.getVoices();
    if (!voices.length) return null;

    const nameHints =
        /female|woman|zira|samantha|karen|moira|fiona|serena|martha|victoria|amy|joanna|ivy|kimberly|linda|susan|hazel|sonia|mathilde|ines|celine/i;

    const byName = voices.find((v) => nameHints.test(v.name));
    if (byName) return byName;

    const enFemale = voices.find(
        (v) =>
            v.lang.toLowerCase().startsWith('en') &&
            (/female/i.test(v.name) || /woman/i.test(v.name))
    );
    if (enFemale) return enFemale;

    return (
        voices.find((v) => v.lang.toLowerCase().startsWith('en')) ??
        voices.find((v) => v.default) ??
        voices[0]
    );
}

/** SpeakerSimpleHigh — matches `SpeakerSimpleHigh.svg` (currentColor for button state) */
function AvatarChatSpeakerIcon() {
    return (
        <svg
            className="avatar-chat-speaker-icon"
            width={14}
            height={14}
            viewBox="0 0 14 14"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden
            focusable="false"
        >
            <path
                d="M9.1875 1.74992V12.2499C9.18744 12.3318 9.16441 12.412 9.12103 12.4814C9.07765 12.5508 9.01567 12.6067 8.94212 12.6426C8.86857 12.6786 8.78641 12.6932 8.70498 12.6848C8.62355 12.6763 8.54612 12.6452 8.48148 12.595L4.66211 9.62492H2.1875C1.95544 9.62492 1.73288 9.53273 1.56878 9.36863C1.40469 9.20454 1.3125 8.98198 1.3125 8.74992V5.24992C1.3125 5.01785 1.40469 4.79529 1.56878 4.6312C1.73288 4.4671 1.95544 4.37492 2.1875 4.37492H4.66211L8.48148 1.40484C8.54612 1.35459 8.62355 1.32349 8.70498 1.31507C8.78641 1.30664 8.86857 1.32123 8.94212 1.35718C9.01567 1.39313 9.07765 1.44899 9.12103 1.51842C9.16441 1.58785 9.18744 1.66805 9.1875 1.74992ZM10.9375 5.24992C10.8215 5.24992 10.7102 5.29601 10.6281 5.37806C10.5461 5.4601 10.5 5.57138 10.5 5.68742V8.31242C10.5 8.42845 10.5461 8.53973 10.6281 8.62178C10.7102 8.70382 10.8215 8.74992 10.9375 8.74992C11.0535 8.74992 11.1648 8.70382 11.2469 8.62178C11.3289 8.53973 11.375 8.42845 11.375 8.31242V5.68742C11.375 5.57138 11.3289 5.4601 11.2469 5.37806C11.1648 5.29601 11.0535 5.24992 10.9375 5.24992ZM12.6875 4.37492C12.5715 4.37492 12.4602 4.42101 12.3781 4.50306C12.2961 4.5851 12.25 4.69638 12.25 4.81242V9.18742C12.25 9.30345 12.2961 9.41473 12.3781 9.49678C12.4602 9.57882 12.5715 9.62492 12.6875 9.62492C12.8035 9.62492 12.9148 9.57882 12.9969 9.49678C13.0789 9.41473 13.125 9.30345 13.125 9.18742V4.81242C13.125 4.69638 13.0789 4.5851 12.9969 4.50306C12.9148 4.42101 12.8035 4.37492 12.6875 4.37492Z"
                fill="currentColor"
            />
        </svg>
    );
}

export interface QuickAction {
    id: string;
    label: string;
}

export interface AvatarChatMessage {
    role: 'user' | 'assistant';
    text: string;
    quickActions?: QuickAction[];
    isError?: boolean;
}

export interface AvatarChatConfig {
    avatarId: string;
    avatarName: string;
    avatarImage?: string;
    greeting: string;
    quickActions?: QuickAction[];
    /** USD prim path of the NPC in the scene (e.g. "/World/Red"). Used to hide the 3D avatar while the chat overlay is open. */
    primPath?: string;
    /** Full-body character image shown behind the chat when opened from NPC click (not search). Per-avatar so each NPC can have its own. */
    chatBackgroundImage?: string;
}

interface AvatarChatOverlayProps {
    config: AvatarChatConfig;
    onClose: () => void;
    onBack?: () => void;
    onSend?: (text: string) => void;
    onQuickAction?: (actionId: string) => void;
    /** Full message list managed by the parent conversation store. */
    messages?: AvatarChatMessage[];
    /** Called when the user adds a message (typed or quick action). */
    onUserMessage?: (msg: AvatarChatMessage) => void;
    typing?: boolean;
    /** When true, the frosted backdrop is not rendered (parent already provides one). */
    hideBackdrop?: boolean;
    /** When true, show the full-body character image (config.chatBackgroundImage) behind the chat. */
    showCharacterBackground?: boolean;
}

const AvatarChatOverlay: React.FC<AvatarChatOverlayProps> = ({
    config,
    onClose,
    onBack,
    onSend,
    onQuickAction,
    messages: externalMessages,
    onUserMessage,
    hideBackdrop = false,
    typing = false,
    showCharacterBackground = false,
}) => {
    const { t } = useTranslation();
    const [input, setInput] = useState('');
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const messagesContainerRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLInputElement>(null);
    const sheetRef = useRef<HTMLDivElement>(null);
    const greetingSeeded = useRef(false);
    const avatarFocusRef = useRef<HTMLSpanElement>(null);
    const avatarChatVoiceRef = useRef<SpeechSynthesisVoice | null>(null);
    const avatarMicRecognitionRef = useRef<{ stop: () => void } | null>(null);
    const avatarMicStreamRef = useRef<MediaStream | null>(null);
    const [avatarMicRecording, setAvatarMicRecording] = useState(false);
    const [ttsPlayingMessageIndex, setTtsPlayingMessageIndex] = useState<number | null>(null);
    const [isDarkMode, setIsDarkMode] = useState(false);
    /** Dark mode: Lemon press — luokka + flushSync, ei pelkkä :active (selain voi jättää :active jumiin). */
    const [pressedQuickActionId, setPressedQuickActionId] = useState<string | null>(null);

    const avatarImgUrl = resolveAvatarImage(config.avatarImage) ?? redAvatarImageUrl;
    const chatBgUrl = showCharacterBackground
        ? resolveChatBackgroundImage(config.chatBackgroundImage)
        : undefined;
    const normalizedGreeting = String(config.greeting || '').trim() || t('streaming.welcomeGreeting');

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

    const rawMessages = externalMessages ?? [];

    // Always reflect the current language for the initial greeting and quick actions.
    // The conversation store keeps the original seeded text, but we override the
    // first assistant message so a language switch takes effect immediately.
    const messages = useMemo(() => {
        if (!rawMessages.length) return rawMessages;
        const first = rawMessages[0];
        if (first.role !== 'assistant') return rawMessages;
        return [
            { ...first, text: normalizedGreeting, quickActions: config.quickActions },
            ...rawMessages.slice(1),
        ];
    }, [rawMessages, normalizedGreeting, config.quickActions]);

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
    }, []); // eslint-disable-line react-hooks/exhaustive-deps

    useEffect(() => {
        if (!mountedRef.current) {
            mountedRef.current = true;
            scrollToBottom(true);
        } else {
            messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
        }
    }, [messages, typing]);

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
        // Opening focus: avatar first (requested UX), then sheet/input fallback.
        requestAnimationFrame(() => {
            if (avatarFocusRef.current) {
                avatarFocusRef.current.focus();
                return;
            }
            if (sheetRef.current) {
                sheetRef.current.focus();
                return;
            }
            inputRef.current?.focus();
        });
        if ((window as any).sendCustomMessage) {
            (window as any).sendCustomMessage('movementInputControl', { enabled: false });
        }
        return () => {
            if ((window as any).sendCustomMessage) {
                (window as any).sendCustomMessage('movementInputControl', { enabled: true });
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
        if (typeof window === 'undefined' || !window.speechSynthesis) return;
        const synth = window.speechSynthesis;
        const warm = () => {
            const list = synth.getVoices();
            if (list.length) {
                avatarChatVoiceRef.current = pickFemaleSpeechVoice();
            }
        };
        warm();
        synth.addEventListener('voiceschanged', warm);
        return () => {
            synth.removeEventListener('voiceschanged', warm);
            try {
                synth.cancel();
            } catch {
                /* ignore */
            }
        };
    }, []);

    useEffect(() => {
        if (typeof window === 'undefined') return;

        const media = window.matchMedia('(prefers-color-scheme: dark)');
        const root = document.documentElement;
        const body = document.body;
        const computeDark = () => {
            const forcedTheme = root.getAttribute('data-theme') ?? body.getAttribute('data-theme');
            if (forcedTheme === 'dark') return true;
            if (forcedTheme === 'light') return false;
            return media.matches;
        };
        const sync = () => setIsDarkMode(computeDark());

        sync();
        media.addEventListener('change', sync);
        const observer = new MutationObserver(sync);
        observer.observe(root, { attributes: true, attributeFilter: ['data-theme'] });
        observer.observe(body, { attributes: true, attributeFilter: ['data-theme'] });
        return () => {
            media.removeEventListener('change', sync);
            observer.disconnect();
        };
    }, []);

    const startAvatarVoiceInput = useCallback(async () => {
        if (typeof window === 'undefined') return;
        type RecInstance = {
            lang: string;
            interimResults: boolean;
            continuous?: boolean;
            maxAlternatives: number;
            onresult: ((ev: { results: ArrayLike<{ 0: { transcript: string } }> }) => void) | null;
            onerror: (() => void) | null;
            onend: (() => void) | null;
            start: () => void;
            stop: () => void;
        };
        type RecCtor = new () => RecInstance;
        const w = window as typeof window & {
            SpeechRecognition?: RecCtor;
            webkitSpeechRecognition?: RecCtor;
        };
        const Ctor = w.SpeechRecognition ?? w.webkitSpeechRecognition;
        if (!Ctor) return;

        if (navigator.mediaDevices?.getUserMedia) {
            try {
                const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                avatarMicStreamRef.current = stream;
            } catch {
                // Continue anyway: some browsers handle mic permission inside SpeechRecognition.
                avatarMicStreamRef.current = null;
            }
        }

        try { avatarMicRecognitionRef.current?.stop(); } catch {}
        try {
            const rec = new Ctor();
            rec.lang = /^fi/i.test(navigator.language || '') ? 'fi-FI' : 'en-US';
            rec.interimResults = true;
            rec.continuous = true;
            rec.maxAlternatives = 1;
            rec.onresult = (event: any) => {
                const results = event?.results;
                if (!results) return;
                let text = '';
                for (let i = 0; i < results.length; i++) {
                    const alt = results[i]?.[0];
                    if (!alt?.transcript) continue;
                    text += `${alt.transcript} `;
                }
                const normalized = text.trim();
                if (normalized) setInput(normalized);
            };
            rec.onerror = () => { avatarMicRecognitionRef.current = null; };
            rec.onend = () => {
                avatarMicRecognitionRef.current = null;
                setAvatarMicRecording(false);
            };
            avatarMicRecognitionRef.current = rec;
            rec.start();
            setAvatarMicRecording(true);
        } catch {
            avatarMicRecognitionRef.current = null;
            setAvatarMicRecording(false);
        }
    }, []);

    const stopAvatarVoiceInput = useCallback(() => {
        try { avatarMicRecognitionRef.current?.stop(); } catch {}
        setAvatarMicRecording(false);
        const stream = avatarMicStreamRef.current;
        if (stream) {
            stream.getTracks().forEach((t) => t.stop());
            avatarMicStreamRef.current = null;
        }
    }, []);

    useEffect(() => () => {
        try { avatarMicRecognitionRef.current?.stop(); } catch {}
        const stream = avatarMicStreamRef.current;
        if (stream) {
            stream.getTracks().forEach((t) => t.stop());
            avatarMicStreamRef.current = null;
        }
    }, []);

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

    const handleListenClick = (text: string, messageIndex: number) => {
        if (typeof window === 'undefined' || !window.speechSynthesis) return;
        const synth = window.speechSynthesis;

        if (ttsPlayingMessageIndex === messageIndex) {
            try { synth.cancel(); } catch {}
            setTtsPlayingMessageIndex(null);
            return;
        }
        try { synth.cancel(); } catch {}
        synth.resume();
        const voices = synth.getVoices();
        let voice = avatarChatVoiceRef.current;
        const voiceStillValid =
            voice !== null && voices.some((v) => v.voiceURI === voice!.voiceURI);
        if (!voiceStillValid) {
            voice = pickFemaleSpeechVoice();
            avatarChatVoiceRef.current = voice;
        }
        const plain = text.replace(/\s*\n+\s*/g, ' ').trim();
        if (!plain) return;

        const utter = new SpeechSynthesisUtterance(plain);
        utter.rate = 0.92;
        utter.pitch = 1.06;
        if (voice) utter.voice = voice;
        utter.onend = () => setTtsPlayingMessageIndex(null);
        utter.onerror = () => setTtsPlayingMessageIndex(null);
        try {
            synth.speak(utter);
            setTtsPlayingMessageIndex(messageIndex);
        } catch {
            setTtsPlayingMessageIndex(null);
        }
    };

    return (
        <>
            <div className={`avatar-chat-backdrop${hideBackdrop ? ' avatar-chat-backdrop--solid' : ''}`} onClick={handleBackdropClick} />
            {chatBgUrl && (
                <div className="avatar-chat-character-bg" aria-hidden="true">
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
                <button
                    type="button"
                    className="avatar-chat-close-btn"
                    onClick={onClose}
                    aria-label={t('common.close')}
                    title={t('common.close')}
                >
                    <img
                        src={avatarChatCloseSvg}
                        alt=""
                        className="avatar-chat-close-icon"
                        draggable={false}
                    />
                </button>
            )}
            <div className={`avatar-chat-container${hideBackdrop ? ' avatar-chat-container--above-controls' : ''}`} onClick={handleBackdropClick}>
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
                            <div className="avatar-chat-messages-spacer" />
                            {messages.map((m, i) => (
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
                                                        <p className="avatar-chat-bubble-text">{m.text}</p>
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
                                                                onClick={() => handleListenClick(m.text, i)}
                                                            >
                                                                <AvatarChatSpeakerIcon />
                                                            </button>
                                                        )}
                                                    </div>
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
                            ))}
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
                        <button
                            type="button"
                            className={`avatar-chat-mic-btn avatar-chat-mic-btn--outside-form${avatarMicRecording ? ' avatar-chat-mic-btn--recording' : ''}${isDarkMode && canSend ? ' avatar-chat-mic-btn--send' : ''}`}
                            title={isDarkMode && canSend ? t('common.send') : t('avatar.voiceInput')}
                            aria-label={isDarkMode && canSend ? t('avatar.sendMessage') : t('avatar.voiceInput')}
                            aria-pressed={isDarkMode && canSend ? undefined : avatarMicRecording}
                            onClick={(e) => {
                                e.preventDefault();
                                e.stopPropagation();
                                if (isDarkMode && canSend) {
                                    handleSend();
                                    return;
                                }
                                if (avatarMicRecording) stopAvatarVoiceInput();
                                else startAvatarVoiceInput();
                            }}
                        >
                            <img
                                src={isDarkMode && canSend ? avatarChatSendDarkSvg : avatarChatMicSvg}
                                alt=""
                                width={20}
                                height={20}
                                draggable={false}
                                className="avatar-chat-mic-icon"
                            />
                        </button>
                    </div>
                </div>
            </div>
        </>
    );
};

export default AvatarChatOverlay;
