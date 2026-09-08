import React from 'react';
import { useTranslation } from 'react-i18next';
import chatsSvg from '@icons/figma/Chats.svg';

interface ControlsSearchAssistantProps {
    avatarUrl?: string;
    aiTyping: boolean;
    lastAIResponseText: string | null | undefined;
    lastAIResponseIsError: boolean;
    onOpenAssistantChat: () => void;
}

const ControlsSearchAssistant: React.FC<ControlsSearchAssistantProps> = ({
    avatarUrl,
    aiTyping,
    lastAIResponseText,
    lastAIResponseIsError,
    onOpenAssistantChat,
}) => {
    const { t } = useTranslation();

    return (
        <div className="cu-controls-search-assistant-strip">
            <div className="cu-controls-search-assistant" aria-label={t('controls.assistant')}>
                <blockquote className="cu-controls-search-assistant-bubble">
                    <div
                        className="cu-controls-search-assistant-avatar cu-controls-search-assistant-avatar--in-bubble"
                        aria-hidden="true"
                    >
                        {avatarUrl ? (
                            <img
                                src={avatarUrl}
                                alt=""
                                width={56}
                                height={56}
                                decoding="async"
                                draggable={false}
                                className="cu-controls-search-assistant-avatar-img"
                            />
                        ) : null}
                    </div>
                    <div className="cu-controls-search-assistant-bubble-main">
                        {aiTyping ? (
                            <div className="cu-controls-search-typing-indicator">
                                <span className="cu-controls-search-typing-dot" />
                                <span className="cu-controls-search-typing-dot" />
                                <span className="cu-controls-search-typing-dot" />
                            </div>
                        ) : (
                            <p
                                className={`cu-controls-search-assistant-bubble-text${lastAIResponseText && lastAIResponseIsError ? ' cu-controls-search-assistant-bubble-text--error' : ''}`}
                                role="status"
                                aria-live="polite"
                                aria-atomic="true"
                            >
                                {lastAIResponseText || t('controls.continueConversation')}
                            </p>
                        )}
                        {!aiTyping ? (
                            <button
                                type="button"
                                className="cu-controls-search-assistant-open-chat"
                                title={t('controls.openChatWithAssistant')}
                                aria-label={t('controls.openChat')}
                                onClick={(e) => {
                                    e.stopPropagation();
                                    onOpenAssistantChat();
                                }}
                            >
                                <span
                                    className="cu-controls-search-assistant-open-chat-icon"
                                    aria-hidden="true"
                                >
                                    <img
                                        src={chatsSvg}
                                        alt=""
                                        width={16}
                                        height={16}
                                        draggable={false}
                                        className="cu-controls-search-assistant-open-chat-img"
                                    />
                                </span>
                                <span className="cu-controls-search-assistant-open-chat-label">
                                    {t('controls.openChat')}
                                </span>
                            </button>
                        ) : null}
                    </div>
                </blockquote>
            </div>
        </div>
    );
};

export default ControlsSearchAssistant;
