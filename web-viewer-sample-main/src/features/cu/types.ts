import React from 'react';

export type CUControlsSearchChipIntent = 'seat' | 'restroom' | 'quiet';

export type SettingsLanguageId = 'english' | 'french' | 'castellano' | 'svenska';

export type WeatherOption = 'sun' | 'rain' | 'fog' | 'snow';

export type SeasonOption = 'summer' | 'spring' | 'autumn' | 'winter';

export type ControlsMenuCardId = 'explore';

export interface SettingsSwitchProps {
    id: string;
    label: string;
    checked: boolean;
    onChange: (next: boolean) => void;
    leftContent?: React.ReactNode;
    rightContent?: React.ReactNode;
    /** Wide Dark/Light theme control; omit for compact OFF/ON rows */
    variant?: 'default' | 'theme';
    /** Hide OFF/ON text inside the pill (use external label/state only) */
    hideSegmentLabels?: boolean;
}

export type NavmeshMovementMode = 'wheelchair' | 'walking';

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
    navmeshMode: NavmeshMovementMode;
    navmeshBaking: boolean;
    onNavmeshModeChange: (mode: NavmeshMovementMode) => void;
    cameraHeight: number;
    onCameraHeightChange: (heightCm: number) => void;
    peopleVisible: boolean;
    onPeopleToggle: () => void;
    weather: WeatherOption;
    onWeatherChange: (w: WeatherOption) => void;
    season: SeasonOption;
    onSeasonChange: (s: SeasonOption) => void;
    timeOfDayMinutes: number;
    onTimeOfDayChange: (mins: number) => void;
}
