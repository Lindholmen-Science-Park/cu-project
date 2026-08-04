import React, { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import trashCanIcon from '@icons/settings/icon_trashcan.svg';
import { useChat } from '../../../../streaming/contexts';

const AiChatSettingsCard: React.FC = () => {
    const { t } = useTranslation();
    const chat = useChat();

    const handleClearChatHistory = useCallback(() => {
        chat.conversation.clearAllConversations();
    }, [chat.conversation]);

    return (
        <div className="cu-settings-section cu-settings-section--ai" aria-labelledby="cu-settings-grp-ai">
            <div className="cu-settings-switch-host cu-settings-switch-host--ai">
                <h3 className="cu-settings-card-title cu-settings-switch-host-title" id="cu-settings-grp-ai">
                    {t('settings.aiChat')}
                </h3>
                <button type="button" className="cu-settings-delete-chat-btn" onClick={handleClearChatHistory}>
                    <img
                        className="cu-settings-delete-chat-btn-icon"
                        src={trashCanIcon}
                        alt=""
                        width={17}
                        height={20}
                        aria-hidden
                    />
                    <span className="cu-settings-delete-chat-btn-label">{t('settings.deleteChatHistory')}</span>
                </button>
            </div>
        </div>
    );
};

export default AiChatSettingsCard;
