import React from 'react';

export type CUControlsSearchChipIntent = 'seat' | 'restroom' | 'quiet';

export type SettingsLanguageId = 'english' | 'french' | 'castellano' | 'svenska';

export type WeatherOption = 'sun' | 'rain' | 'fog';

export type SeasonOption = 'summer' | 'spring' | 'autumn' | 'winter';

export type ControlsMenuCardId = 'explore';

export interface SettingsSwitchProps {
    id: string;
    label: string;
    checked: boolean;
    onChange: (next: boolean) => void;
    leftContent?: React.ReactNode;
    rightContent?: React.ReactNode;
}

export interface CUControlsProps {
    isVisible: boolean;
    isViewer: boolean;
    onSearchChipNavigate?: (intent: CUControlsSearchChipIntent) => void;
    hasActiveConversation?: boolean;
    onOpenAssistantChat?: () => void;
    hidePeopleGroupsButton?: boolean;
    hideHamburgerButton?: boolean;
    embeddedInSeatRoute?: boolean;
    onSendToAI?: (text: string) => void;
    lastAIResponseText?: string;
    lastAIResponseIsError?: boolean;
    aiTyping?: boolean;
}
