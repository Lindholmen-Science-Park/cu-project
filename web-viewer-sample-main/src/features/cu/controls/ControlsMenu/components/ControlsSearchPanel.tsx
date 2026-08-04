import React from 'react';
import { useTranslation } from 'react-i18next';
import ControlsSearchAssistant from './ControlsSearchAssistant';
import ControlsSearchChips from './ControlsSearchChips';
import type { CUControlsSearchChipIntent } from '../../../types';

interface ControlsSearchPanelProps {
    showAssistant: boolean;
    avatarUrl: string;
    aiTyping: boolean;
    lastAIResponseText: string | null | undefined;
    lastAIResponseIsError: boolean;
    onOpenAssistantChat: () => void;
    chips: readonly {
        labelKey: string;
        intent: CUControlsSearchChipIntent;
        icon: string;
        comingSoon?: boolean;
    }[];
    searchText: string;
    activeSearchChipIntent: CUControlsSearchChipIntent | null;
    onChipClick: (chipLabelKey: string, intent: CUControlsSearchChipIntent) => void;
}

const ControlsSearchPanel: React.FC<ControlsSearchPanelProps> = ({
    showAssistant,
    avatarUrl,
    aiTyping,
    lastAIResponseText,
    lastAIResponseIsError,
    onOpenAssistantChat,
    chips,
    searchText,
    activeSearchChipIntent,
    onChipClick,
}) => {
    const { t } = useTranslation();

    return (
        <div
            className="cu-controls-search-panel"
            role="region"
            aria-labelledby="cu-controls-search-panel-heading"
            onClick={(e) => e.stopPropagation()}
        >
            <div className="cu-controls-search-panel-inner">
                <h2
                    className="cu-controls-search-panel-title"
                    id="cu-controls-search-panel-heading"
                >
                    {t('common.search')}
                </h2>
            </div>

            {showAssistant && (
                <ControlsSearchAssistant
                    avatarUrl={avatarUrl}
                    aiTyping={aiTyping}
                    lastAIResponseText={lastAIResponseText}
                    lastAIResponseIsError={lastAIResponseIsError}
                    onOpenAssistantChat={onOpenAssistantChat}
                />
            )}

            <ControlsSearchChips
                chips={chips}
                searchText={searchText}
                activeSearchChipIntent={activeSearchChipIntent}
                onChipClick={onChipClick}
            />
        </div>
    );
};

export default ControlsSearchPanel;
