import React, { useLayoutEffect } from 'react';
import { createPortal } from 'react-dom';
import { CU_SETTINGS_TEXT_SIZE_KEY, THEME_STORAGE_KEY } from '../cu/constants';
import CUControls from '../cu/CUControls';
import type { CUControlsSearchChipIntent } from '../cu/CUControls';
import OnboardingOverlay from '../cu/overlays/onboarding/OnboardingOverlay';
import type { AvatarChatConfig } from './overlays/avatarChat/AvatarChatOverlay';
import type { useControlHandlers } from './hooks/useControlHandlers';
import type { useConversationStore } from './hooks/useConversationStore';
import type { NavmeshMovementMode } from '../cu/types';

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
    navmeshMode: NavmeshMovementMode;
    navmeshBaking: boolean;
    onNavmeshModeChange: (mode: NavmeshMovementMode) => void;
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
    navmeshMode,
    navmeshBaking,
    onNavmeshModeChange,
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

    const renderCuControls = (embeddedInSeatRoute: boolean) => (
        <CUControls
            embeddedInSeatRoute={embeddedInSeatRoute}
            isVisible={streamReady}
            isViewer={isViewer}
            hideHamburgerButton={seatStreamOverlayActive}
            hidePeopleGroupsButton={seatStreamOverlayActive}
            hideMovementModeButton={seatStreamOverlayActive}
            navmeshMode={navmeshMode}
            navmeshBaking={navmeshBaking}
            onNavmeshModeChange={onNavmeshModeChange}
            onSearchChipNavigate={onSearchChipNavigate}
            hasActiveConversation={conversation.hasConversation(welcomeAvatarChatConfig.avatarId)}
            onOpenAssistantChat={onOpenAssistantChat}
            onSendToAI={onSendToAI}
            lastAIResponseText={lastAIResponseText}
            lastAIResponseIsError={lastAIResponseIsError}
            aiTyping={avatarAgentTyping}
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
