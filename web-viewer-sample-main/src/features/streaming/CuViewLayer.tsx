import React, { useLayoutEffect } from 'react';
import { createPortal } from 'react-dom';
import { CU_SETTINGS_TEXT_SIZE_KEY, THEME_STORAGE_KEY } from '../cu/constants';
import CUControls from '../cu/CUControls';
import type { CUControlsSearchChipIntent } from '../cu/CUControls';
import type { WeatherOption, SeasonOption } from '../cu/types';
import OnboardingOverlay from '../cu/overlays/onboarding/OnboardingOverlay';
import type { AvatarChatConfig } from './overlays/avatarChat/AvatarChatOverlay';
import type { useControlHandlers } from './hooks/useControlHandlers';
import type { useConversationStore } from './hooks/useConversationStore';
import type { useNavigationHandlers } from './hooks/navigationHandlers';
import type { useEnvironmentHandlers } from './hooks/useEnvironmentHandlers';

interface CuViewLayerProps {
    isViewer: boolean;
    streamReady: boolean;
    onboardingVisible: boolean;
    onOnboardingDone: () => void;
    seatArrivalCelebrationVisible: boolean;
    seatStreamOverlayActive: boolean;
    seatRouteCuPortalEl: HTMLElement | null;
    chatOpenSource: 'npc' | 'search' | null;
    avatarAgentTyping: boolean;
    ctrl: ReturnType<typeof useControlHandlers>;
    conversation: ReturnType<typeof useConversationStore>;
    welcomeAvatarChatConfig: AvatarChatConfig;
    onSearchChipNavigate: (intent: CUControlsSearchChipIntent) => void;
    onOpenAssistantChat: () => void;
    onSendToAI: (text: string) => void;
    lastAIResponseText?: string;
    lastAIResponseIsError?: boolean;
    sceneLoading: boolean;
    nav: Pick<
        ReturnType<typeof useNavigationHandlers>,
        'navmeshMode' | 'navmeshBaking' | 'handleNavmeshModeChange' | 'restroomWidgetOpen'
    >;
    env: Pick<ReturnType<typeof useEnvironmentHandlers>, 'cameraHeight' | 'handleCameraHeightChange'>;
    weather: WeatherOption;
    onWeatherChange: (w: WeatherOption) => void;
    season: SeasonOption;
    onSeasonChange: (s: SeasonOption) => void;
    timeOfDayMinutes: number;
    onTimeOfDayChange: (mins: number) => void;
}

const CuViewLayer: React.FC<CuViewLayerProps> = ({
    isViewer,
    streamReady,
    onboardingVisible,
    onOnboardingDone,
    seatArrivalCelebrationVisible,
    seatStreamOverlayActive,
    seatRouteCuPortalEl,
    chatOpenSource,
    avatarAgentTyping,
    ctrl,
    conversation,
    welcomeAvatarChatConfig,
    onSearchChipNavigate,
    onOpenAssistantChat,
    onSendToAI,
    lastAIResponseText,
    lastAIResponseIsError,
    sceneLoading,
    nav,
    env,
    weather,
    onWeatherChange,
    season,
    onSeasonChange,
    timeOfDayMinutes,
    onTimeOfDayChange,
}) => {
    useLayoutEffect(() => {
        if (typeof document === 'undefined') return;
        try {
            const raw = window.localStorage.getItem(CU_SETTINGS_TEXT_SIZE_KEY);
            const n = raw != null ? Number(raw) : 100;
            const pct = Number.isFinite(n) ? Math.min(115, Math.max(85, n)) : 100;
            document.documentElement.style.setProperty('--cu-app-font-scale', String(pct / 100));
        } catch {
            document.documentElement.style.setProperty('--cu-app-font-scale', '1');
        }
        try {
            const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
            if (saved === 'light' || saved === 'dark') {
                document.documentElement.setAttribute('data-theme', saved);
            }
        } catch {
            /* ignore */
        }
    }, []);

    const hideCuChrome = seatStreamOverlayActive || nav.restroomWidgetOpen;

    const renderCuControls = (embeddedInSeatRoute: boolean) => (
        <CUControls
            embeddedInSeatRoute={embeddedInSeatRoute}
            isVisible={streamReady}
            isViewer={isViewer}
            hideHamburgerButton={hideCuChrome}
            hidePeopleGroupsButton={hideCuChrome}
            onSearchChipNavigate={onSearchChipNavigate}
            hasActiveConversation={conversation.hasConversation(welcomeAvatarChatConfig.avatarId)}
            onOpenAssistantChat={onOpenAssistantChat}
            onSendToAI={onSendToAI}
            lastAIResponseText={lastAIResponseText}
            lastAIResponseIsError={lastAIResponseIsError}
            aiTyping={avatarAgentTyping}
            navmeshMode={nav.navmeshMode}
            navmeshBaking={nav.navmeshBaking}
            onNavmeshModeChange={nav.handleNavmeshModeChange}
            cameraHeight={env.cameraHeight}
            onCameraHeightChange={env.handleCameraHeightChange}
            peopleVisible={ctrl.peopleVisible}
            onPeopleToggle={ctrl.handlePeopleToggle}
            weather={weather}
            onWeatherChange={onWeatherChange}
            season={season}
            onSeasonChange={onSeasonChange}
            timeOfDayMinutes={timeOfDayMinutes}
            onTimeOfDayChange={onTimeOfDayChange}
        />
    );

    return (
        <>
            {!seatArrivalCelebrationVisible && !onboardingVisible && (!ctrl.avatarChatOpen || chatOpenSource === 'search') && (
                seatStreamOverlayActive && seatRouteCuPortalEl
                    ? createPortal(renderCuControls(true), seatRouteCuPortalEl)
                    : !seatStreamOverlayActive
                      ? renderCuControls(false)
                      : null
            )}

            {onboardingVisible && streamReady && !sceneLoading && (
                <OnboardingOverlay onDone={onOnboardingDone} />
            )}
        </>
    );
};

export default CuViewLayer;
