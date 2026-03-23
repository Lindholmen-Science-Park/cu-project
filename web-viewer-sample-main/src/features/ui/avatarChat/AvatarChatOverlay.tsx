import React, { useEffect, useRef, useState } from 'react';
import './AvatarChatOverlay.css';

const avatarModules: Record<string, string> = {};
const rawModules = import.meta.glob(
    '@kit-avatars/*.{png,jpg,webp}',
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

export interface QuickAction {
    id: string;
    label: string;
}

export interface AvatarChatMessage {
    role: 'user' | 'assistant';
    text: string;
    quickActions?: QuickAction[];
}

export interface AvatarChatConfig {
    avatarId: string;
    avatarName: string;
    avatarImage?: string;
    greeting: string;
    quickActions?: QuickAction[];
}

interface AvatarChatOverlayProps {
    config: AvatarChatConfig;
    onClose: () => void;
    onSend?: (text: string) => void;
    onQuickAction?: (actionId: string) => void;
}

const AvatarChatOverlay: React.FC<AvatarChatOverlayProps> = ({
    config,
    onClose,
    onSend,
    onQuickAction,
}) => {
    const [messages, setMessages] = useState<AvatarChatMessage[]>([]);
    const [input, setInput] = useState('');
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLInputElement>(null);
    const sheetRef = useRef<HTMLDivElement>(null);

    const avatarImgUrl = resolveAvatarImage(config.avatarImage);

    useEffect(() => {
        setMessages([{
            role: 'assistant',
            text: config.greeting,
            quickActions: config.quickActions,
        }]);
    }, [config.greeting, config.quickActions]);

    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, [messages]);

    useEffect(() => {
        inputRef.current?.focus();
        if ((window as any).sendCustomMessage) {
            (window as any).sendCustomMessage('movementInputControl', { enabled: false });
        }
        return () => {
            if ((window as any).sendCustomMessage) {
                (window as any).sendCustomMessage('movementInputControl', { enabled: true });
            }
        };
    }, []);

    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onClose]);

    const handleSend = () => {
        const text = input.trim();
        if (!text) return;
        setMessages(prev => [...prev, { role: 'user', text }]);
        setInput('');
        onSend?.(text);
        inputRef.current?.focus();
    };

    const canSend = input.trim().length > 0;

    const handleQuickAction = (actionId: string, label: string) => {
        setMessages(prev => [...prev, { role: 'user', text: label }]);
        onQuickAction?.(actionId);
    };

    const handleBackdropClick = (e: React.MouseEvent) => {
        if (sheetRef.current && !sheetRef.current.contains(e.target as Node)) {
            onClose();
        }
    };

    const showPortrait = (index: number): boolean => {
        if (messages[index]?.role !== 'assistant') return false;
        const next = messages[index + 1];
        return !next || next.role !== 'assistant';
    };

    return (
        <>
            <div className="avatar-chat-backdrop" onClick={handleBackdropClick} />
            <div className="avatar-chat-container" onClick={handleBackdropClick}>
                <div
                    ref={sheetRef}
                    className="avatar-chat-sheet"
                    onClick={e => e.stopPropagation()}
                    onKeyDown={e => e.stopPropagation()}
                    onKeyUp={e => e.stopPropagation()}
                >
                    <div className="avatar-chat-panel">
                        <div className="avatar-chat-messages">
                            {messages.map((m, i) => (
                                <div key={i} className={`avatar-chat-msg ${m.role}`}>
                                    {m.role === 'assistant' && showPortrait(i) && avatarImgUrl ? (
                                        <img src={avatarImgUrl} alt={config.avatarName} className="avatar-chat-portrait" />
                                    ) : m.role === 'assistant' ? (
                                        <div className="avatar-chat-portrait-spacer" />
                                    ) : null}
                                    <div>
                                        <div className="avatar-chat-bubble">
                                            {m.text}
                                            {m.role === 'assistant' && (
                                                <button className="avatar-chat-speaker" title="Listen" aria-label="Listen">
                                                    &#x1F50A;
                                                </button>
                                            )}
                                        </div>
                                        {m.quickActions && m.quickActions.length > 0 && (
                                            <div className="avatar-chat-actions">
                                                {m.quickActions.map(qa => (
                                                    <button
                                                        key={qa.id}
                                                        className="avatar-chat-action-btn"
                                                        onClick={() => handleQuickAction(qa.id, qa.label)}
                                                    >
                                                        {qa.label}
                                                    </button>
                                                ))}
                                            </div>
                                        )}
                                    </div>
                                </div>
                            ))}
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
                                <button
                                    type="button"
                                    className="avatar-chat-mic-btn avatar-chat-mic-btn--in-field"
                                    title="Voice input"
                                    aria-label="Voice input"
                                >
                                    <svg
                                        className="avatar-chat-mic-icon"
                                        viewBox="0 0 14 14"
                                        fill="none"
                                        xmlns="http://www.w3.org/2000/svg"
                                        aria-hidden
                                    >
                                        <path
                                            d="M4.375 7V3.5C4.375 2.80381 4.65156 2.13613 5.14384 1.64384C5.63613 1.15156 6.30381 0.875 7 0.875C7.69619 0.875 8.36387 1.15156 8.85616 1.64384C9.34844 2.13613 9.625 2.80381 9.625 3.5V7C9.625 7.69619 9.34844 8.36387 8.85616 8.85616C8.36387 9.34844 7.69619 9.625 7 9.625C6.30381 9.625 5.63613 9.34844 5.14384 8.85616C4.65156 8.36387 4.375 7.69619 4.375 7ZM11.375 7C11.375 6.88397 11.3289 6.77269 11.2469 6.69064C11.1648 6.60859 11.0535 6.5625 10.9375 6.5625C10.8215 6.5625 10.7102 6.60859 10.6281 6.69064C10.5461 6.77269 10.5 6.88397 10.5 7C10.5 7.92826 10.1313 8.8185 9.47487 9.47487C8.8185 10.1313 7.92826 10.5 7 10.5C6.07174 10.5 5.1815 10.1313 4.52513 9.47487C3.86875 8.8185 3.5 7.92826 3.5 7C3.5 6.88397 3.45391 6.77269 3.37186 6.69064C3.28981 6.60859 3.17853 6.5625 3.0625 6.5625C2.94647 6.5625 2.83519 6.60859 2.75314 6.69064C2.67109 6.77269 2.625 6.88397 2.625 7C2.62633 8.0842 3.02964 9.1294 3.75695 9.93347C4.48425 10.7375 5.48387 11.2434 6.5625 11.3531V13.125C6.5625 13.241 6.60859 13.3523 6.69064 13.4344C6.77269 13.5164 6.88397 13.5625 7 13.5625C7.11603 13.5625 7.22731 13.5164 7.30936 13.4344C7.39141 13.3523 7.4375 13.241 7.4375 13.125V11.3531C8.51613 11.2434 9.51575 10.7375 10.2431 9.93347C10.9704 9.1294 11.3737 8.0842 11.375 7Z"
                                            fill="currentColor"
                                        />
                                    </svg>
                                </button>
                                <input
                                    ref={inputRef}
                                    className="avatar-chat-input"
                                    type="text"
                                    value={input}
                                    onChange={e => setInput(e.target.value)}
                                    placeholder="Ask me your question"
                                    aria-label="Ask me your question"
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
                            {canSend ? (
                                <button
                                    type="submit"
                                    className="avatar-chat-send-btn"
                                    title="Send"
                                    aria-label="Send message"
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
                    </div>
                </div>
            </div>
        </>
    );
};

export default AvatarChatOverlay;
