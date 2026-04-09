import React, { type ReactElement } from 'react';
import { InteractionBoxesOverlay } from './overlays/interactionBoxes/InteractionBoxesOverlay';
import NpcBubbleOverlay from './overlays/npcBubble/NpcBubbleOverlay';
import IconBubbleOverlay from './overlays/iconBubble/IconBubbleOverlay';
import AvatarChatOverlay from './overlays/avatarChat/AvatarChatOverlay';
import VideoPlayerOverlay from './overlays/videoPlayer/VideoPlayerOverlay';
import VideoBookOverlay from '../cu/videobook/VideoBookOverlay';
import TriggerZoneToast from './components/TriggerZoneToast';
import SceneLoadingOverlay from './components/SceneLoadingOverlay';
import type { useControlHandlers } from './hooks/useControlHandlers';
import type { useEnvironmentHandlers } from './hooks/useEnvironmentHandlers';
import type { useStreamConnection } from './hooks/useStreamConnection';
import type { useInteractionActions } from './hooks/useInteractionActions';
import type { useConversationStore } from './hooks/useConversationStore';
import type { AvatarChatMessage } from './overlays/avatarChat/AvatarChatOverlay';

interface SharedOverlayLayerProps {
    ctrl: ReturnType<typeof useControlHandlers>;
    env: ReturnType<typeof useEnvironmentHandlers>;
    stream: ReturnType<typeof useStreamConnection>;
    interactionActions: ReturnType<typeof useInteractionActions>;
    conversation: ReturnType<typeof useConversationStore>;
    chatOpenSource: 'npc' | 'search' | null;
    onChatClose: () => void;
    onChatBack: (() => void) | undefined;
    onChatSend: (text: string) => void;
    onChatQuickAction: (actionId: string) => void;
    onChatUserMessage: (msg: AvatarChatMessage) => void;
    avatarAgentTyping: boolean;
    seatStreamOverlayActive: boolean;
    seatArrivalCelebrationVisible: boolean;
    viewTransitionOverlay: ReactElement | null;
}

const SharedOverlayLayer: React.FC<SharedOverlayLayerProps> = ({
    ctrl,
    env,
    stream,
    interactionActions,
    conversation,
    chatOpenSource,
    onChatClose,
    onChatBack,
    onChatSend,
    onChatQuickAction,
    onChatUserMessage,
    avatarAgentTyping,
    seatStreamOverlayActive,
    seatArrivalCelebrationVisible,
    viewTransitionOverlay,
}) => {
    if (seatArrivalCelebrationVisible) return null;

    return (
        <>
            <InteractionBoxesOverlay
                update={stream.sceneLoading ? null : ctrl.uiInteractionBoxes}
                videoElementId="remote-video"
                hiddenStyles={[
                    ...(env.currentCamera !== 'bird_eye' ? ['mapMarker'] : []),
                    ...(ctrl.avatarChatOpen ? ['interactivePointer'] : []),
                ]}
                autoMoveActive={seatStreamOverlayActive}
                onMapMarkerTeleport={() => env.setCurrentCamera('first_person')}
                onAction={(action, payload) => interactionActions.dispatch('overlay', action, payload)}
            />

            {!ctrl.avatarChatOpen && !stream.sceneLoading && ctrl.nearestNpc && (
                <NpcBubbleOverlay
                    npc={ctrl.nearestNpc}
                    autoMoveActive={seatStreamOverlayActive}
                    onAction={(action, payload) => interactionActions.dispatch('overlay', action, payload)}
                />
            )}

            {!ctrl.avatarChatOpen && !stream.sceneLoading && !ctrl.nearestNpc && ctrl.nearestIcon && !ctrl.videobookOpen && (
                <IconBubbleOverlay
                    icon={ctrl.nearestIcon}
                    autoMoveActive={seatStreamOverlayActive}
                    onAction={(action, payload) => {
                        if (action === 'videobook.open' && payload?.iconId) {
                            ctrl.setVideobookIconId(payload.iconId);
                            ctrl.setVideobookOpen(true);
                        }
                    }}
                />
            )}

            {ctrl.videobookOpen && ctrl.videobookIconId && (
                <VideoBookOverlay
                    iconId={ctrl.videobookIconId}
                    onBack={() => {
                        ctrl.setVideobookOpen(false);
                        ctrl.setVideobookIconId(null);
                    }}
                    onClose={() => {
                        ctrl.setVideobookOpen(false);
                        ctrl.setVideobookIconId(null);
                    }}
                />
            )}

            {ctrl.avatarChatOpen && ctrl.avatarChatConfig && (
                <AvatarChatOverlay
                    config={ctrl.avatarChatConfig}
                    onClose={onChatClose}
                    onBack={onChatBack}
                    onSend={onChatSend}
                    onQuickAction={onChatQuickAction}
                    messages={conversation.getMessages(ctrl.avatarChatConfig.avatarId)}
                    onUserMessage={onChatUserMessage}
                    typing={avatarAgentTyping}
                    hideBackdrop={chatOpenSource === 'search'}
                    showCharacterBackground={chatOpenSource === 'npc'}
                />
            )}

            {ctrl.videoPlayerOpen && ctrl.videoPlayerConfig && (
                <VideoPlayerOverlay
                    config={ctrl.videoPlayerConfig}
                    onClose={ctrl.handleVideoClose}
                    onComplete={ctrl.handleVideoComplete}
                />
            )}

            {ctrl.triggerZoneNotification && (
                <TriggerZoneToast
                    message={ctrl.triggerZoneNotification.message}
                    zoneType={ctrl.triggerZoneNotification.zoneType}
                    onDismiss={() => ctrl.setTriggerZoneNotification(null)}
                />
            )}

            {stream.sceneLoading && (
                <SceneLoadingOverlay
                    message={stream.loadingPhase.message}
                    phase={stream.loadingPhase.phase}
                    onRerequestStatus={stream.handleRerequestSceneStatus}
                />
            )}

            {stream.streamReady ? viewTransitionOverlay : null}
        </>
    );
};

export default SharedOverlayLayer;
