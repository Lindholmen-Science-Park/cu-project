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
    const panelRef = useRef<HTMLDivElement>(null);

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

    const handleSend = () => {
        const text = input.trim();
        if (!text) return;
        setMessages(prev => [...prev, { role: 'user', text }]);
        setInput('');
        onSend?.(text);
        inputRef.current?.focus();
    };

    const handleQuickAction = (actionId: string, label: string) => {
        setMessages(prev => [...prev, { role: 'user', text: label }]);
        onQuickAction?.(actionId);
    };

    const handleBackdropClick = (e: React.MouseEvent) => {
        if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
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
                    ref={panelRef}
                    className="avatar-chat-panel"
                    onClick={e => e.stopPropagation()}
                    onKeyDown={e => e.stopPropagation()}
                    onKeyUp={e => e.stopPropagation()}
                >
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

                    <form
                        className="avatar-chat-input-bar"
                        onSubmit={e => { e.preventDefault(); e.stopPropagation(); handleSend(); }}
                    >
                        <div className="avatar-chat-input-wrapper">
                            <input
                                ref={inputRef}
                                className="avatar-chat-input"
                                type="text"
                                value={input}
                                onChange={e => setInput(e.target.value)}
                                placeholder="Ask your question"
                                onKeyDownCapture={e => { e.nativeEvent?.stopImmediatePropagation?.(); e.stopPropagation(); }}
                                onKeyUpCapture={e => { e.nativeEvent?.stopImmediatePropagation?.(); e.stopPropagation(); }}
                            />
                        </div>
                        <button type="button" className="avatar-chat-mic-btn" title="Voice input" aria-label="Voice input">
                            &#x1F3A4;
                        </button>
                        <button type="button" className="avatar-chat-close-btn" onClick={onClose} title="Close chat" aria-label="Close chat">
                            &times;
                        </button>
                    </form>
                </div>
            </div>
        </>
    );
};

export default AvatarChatOverlay;
