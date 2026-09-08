import React, { createContext, useContext, useState, useCallback, useMemo, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { sendMessage } from '../messaging';
import { aiLanguageFor } from '../../../services/aiLanguage';
import { parseVoiceProfile, FEMALE_VOICE_PROFILE } from '../../../services/speechSynthesis';
import { useConversationStore } from '../hooks/useConversationStore';
import { useInteractionActions } from '../hooks/useInteractionActions';
import type { AvatarChatConfig, AvatarChatMessage, QuickAction } from '../overlays/avatarChat/AvatarChatOverlay';
import { useControl } from './ControlContext';
import { useNavigation } from './NavigationContext';
import { useStream } from './StreamContext';
import { useSpatialSound } from './SpatialSoundContext';
import { useVideo360 } from './Video360Context';
import {
    resolveInteractionConfigString,
    resolveMediaUrl,
    resolveCmsMediaUrl,
} from '../utils/cmsLocalizedString';
import { tryConsumeNavTourSagaClick } from '../../cu/overlays/onboarding/navTour/navTourInteractionBridge';
import type { InteractionPointDef } from '../types';

const CMS_GUIDE_POINT_ID = 'avatar_saga';

function cmsGuideNpcConfig(
    points: InteractionPointDef[],
    nearestId: string | undefined,
    nearestConfig: AvatarChatConfig | undefined,
): Record<string, any> | null {
    const pt = points.find((p) => p.id === CMS_GUIDE_POINT_ID) as
        | { npcConfig?: Record<string, any> }
        | undefined;
    if (pt?.npcConfig && typeof pt.npcConfig === 'object') {
        return pt.npcConfig;
    }
    if (nearestId === CMS_GUIDE_POINT_ID && nearestConfig) {
        return nearestConfig;
    }
    return null;
}

function chatConfigFromCmsNpc(
    npc: Record<string, any>,
    fallbackName: string,
): AvatarChatConfig {
    const avatarId = String(npc.avatarId || 'saga');
    const voiceProfile = parseVoiceProfile(npc.voice ?? npc.voiceProfile)
        ?? (avatarId.toLowerCase() === 'saga' ? FEMALE_VOICE_PROFILE : undefined);
    const greeting = npc.greeting;
    return {
        avatarId,
        avatarName: String(npc.avatarName || fallbackName),
        avatarImage: typeof npc.avatarImage === 'string' && npc.avatarImage.trim()
            ? npc.avatarImage.trim()
            : undefined,
        greeting: greeting ?? '',
        quickActions: Array.isArray(npc.quickActions) ? npc.quickActions as QuickAction[] : [],
        primPath: typeof npc.primPath === 'string' ? npc.primPath : undefined,
        chatBackgroundImage: typeof npc.chatBackgroundImage === 'string'
            ? npc.chatBackgroundImage
            : undefined,
        voiceProfile,
    };
}

export interface ChatContextType {
    conversation: ReturnType<typeof useConversationStore>;
    interactionActions: ReturnType<typeof useInteractionActions>;
    chatOpenSource: 'npc' | 'search' | null;
    setChatOpenSource: React.Dispatch<React.SetStateAction<'npc' | 'search' | null>>;
    avatarAgentTyping: boolean;
    welcomeAvatarChatConfig: AvatarChatConfig;
    lastAIResponseText?: string;
    lastAIResponseIsError?: boolean;
    handleChatClose: () => void;
    handleChatBack: (() => void) | undefined;
    handleChatSend: (text: string) => void;
    handleChatQuickAction: (actionId: string) => void;
    handleChatUserMessage: (msg: AvatarChatMessage) => void;
    handleSearchSendToAI: (text: string) => void;
    handleOpenAssistantChat: () => void;
    setAvatarAgentTyping: React.Dispatch<React.SetStateAction<boolean>>;
}

const ChatContext = createContext<ChatContextType | null>(null);

export function ChatProvider({ children }: { children: React.ReactNode }) {
    const { t, i18n } = useTranslation();
    const ctrl = useControl();
    const nav = useNavigation();
    const stream = useStream();
    const spatialSound = useSpatialSound();
    const video360 = useVideo360();

    const welcomeAvatarChatConfig = useMemo<AvatarChatConfig>(() => {
        const npc = cmsGuideNpcConfig(
            nav.interactionPointDefs,
            ctrl.nearestNpc?.id,
            ctrl.nearestNpc?.npcConfig,
        );
        if (npc) {
            return chatConfigFromCmsNpc(npc, t('streaming.defaultAvatarName'));
        }
        return {
            avatarId: 'saga',
            avatarName: 'Saga',
            greeting: '',
            quickActions: [],
            voiceProfile: FEMALE_VOICE_PROFILE,
        };
    }, [
        nav.interactionPointDefs,
        ctrl.nearestNpc?.id,
        ctrl.nearestNpc?.npcConfig,
        t,
    ]);

    const interactionActions = useInteractionActions();
    const conversation = useConversationStore();

    const [avatarAgentTyping, setAvatarAgentTyping] = useState(false);
    const [chatOpenSource, setChatOpenSource] = useState<'npc' | 'search' | null>(null);
    const [sentFromSearchView, setSentFromSearchView] = useState(false);
    /** Prim hidden for NPC chat — ref survives effect re-runs (e.g. onboarding dismiss). */
    const hiddenNpcPrimRef = useRef<string | null>(null);

    // Register avatarChat.open interaction
    useEffect(() => {
        interactionActions.register('avatarChat.open', (_interactableId: string, payload: any) => {
            if (payload?.chatEnabled === false) {
                return;
            }
            const avatarId = String(payload.avatarId || '');

            if (tryConsumeNavTourSagaClick(avatarId)) {
                return;
            }

            const name = String(payload.avatarName || t('streaming.defaultAvatarName'));
            ctrl.setAvatarChatConfig(chatConfigFromCmsNpc(payload, name));
            ctrl.setAvatarChatOpen(true);
            setChatOpenSource('npc');
        });
        return () => { interactionActions.unregister('avatarChat.open'); };
    }, [interactionActions, ctrl.setAvatarChatConfig, ctrl.setAvatarChatOpen, t]);

    // Register videobook.open interaction (3D ipad / interactable — same splash + 4s → autoplay as icon bubble)
    useEffect(() => {
        interactionActions.register('videobook.open', (_interactableId: string, payload: any) => {
            if (!payload || !payload.iconId) return;
            ctrl.setVideobookShowEntrySplash(true);
            const chapters = Array.isArray(payload.chapters) ? payload.chapters : [];
            ctrl.setVideobookEntry({
                id: String(payload.iconId),
                iconId: String(payload.iconId),
                title: resolveInteractionConfigString(payload.title, i18n.language, t),
                videoUrl: resolveCmsMediaUrl(payload.videoUrl),
                captionsUrl: resolveMediaUrl(payload.captionsUrl, i18n.language) || undefined,
                chapters: chapters.map((ch: { id?: string; label?: unknown; timestampSeconds?: number }) => ({
                    id: String(ch.id || ''),
                    label: resolveInteractionConfigString(ch.label, i18n.language, t),
                    timestampSeconds: Number(ch.timestampSeconds || 0),
                })),
            });
            ctrl.setVideobookOpen(true);
        });
        return () => { interactionActions.unregister('videobook.open'); };
    }, [interactionActions, ctrl.setVideobookEntry, ctrl.setVideobookOpen, ctrl.setVideobookShowEntrySplash, i18n.language, t]);

    // Register spatialSound.open interaction
    useEffect(() => {
        interactionActions.register('spatialSound.open', (_interactableId: string, payload: any) => {
            if (!payload || !payload.iconId) return;
            const primName = String(payload.iconName || payload.iconId || '');
            spatialSound.open({
                id: String(payload.iconId),
                iconId: String(payload.iconId),
                title: resolveInteractionConfigString(payload.title, i18n.language, t),
                soundUrl: resolveCmsMediaUrl(payload.soundUrl),
                soundTitle: resolveInteractionConfigString(payload.soundTitle, i18n.language, t),
                captionsUrl: resolveMediaUrl(payload.captionsUrl, i18n.language) || undefined,
                primPath: payload.primPath || (primName ? `/World/${primName}` : undefined),
            });
        });
        return () => { interactionActions.unregister('spatialSound.open'); };
    }, [interactionActions, spatialSound.open, i18n.language, t]);

    // Register coinPoi.open interaction — POI coins (round signs) clicked
    // in 3D. Payload carries the linked POI's metadata so the info card can
    // render fee / accessibility / cleaning / seats without an extra Kit
    // round-trip. See `.cursor/rules/topics/poi-coins.mdc`.
    useEffect(() => {
        interactionActions.register('coinPoi.open', (_interactableId: string, payload: any) => {
            if (!payload) return;
            ctrl.setCoinPoiPayload({
                poiType: String(payload.poiType || ''),
                xformId: String(payload.xformId || ''),
                coinType: String(payload.coinType || ''),
                primPath: payload.primPath ? String(payload.primPath) : undefined,
                displayName: payload.displayName ? String(payload.displayName) : undefined,
                labelIcon: payload.labelIcon ? String(payload.labelIcon) : undefined,
                metadata: (payload.metadata && typeof payload.metadata === 'object')
                    ? payload.metadata as Record<string, unknown>
                    : {},
            });
            ctrl.setCoinPoiOpen(true);
        });
        return () => { interactionActions.unregister('coinPoi.open'); };
    }, [interactionActions, ctrl.setCoinPoiPayload, ctrl.setCoinPoiOpen]);

    // Register video360.open interaction (CMS video360 rows / session placement Xforms)
    useEffect(() => {
        interactionActions.register('video360.open', (_interactableId: string, payload: any) => {
            if (!payload || !payload.iconId) return;
            const primName = String(payload.iconName || payload.iconId || '');
            video360.open({
                id: String(payload.iconId),
                iconId: String(payload.iconId),
                title: resolveInteractionConfigString(payload.title, i18n.language, t),
                videoUrl: resolveCmsMediaUrl(payload.videoUrl),
                videoTitle: resolveInteractionConfigString(payload.videoTitle, i18n.language, t),
                captionsUrl: resolveMediaUrl(payload.captionsUrl, i18n.language) || undefined,
                primPath: payload.primPath || (primName ? `/World/${primName}` : undefined),
            });
        });
        return () => { interactionActions.unregister('video360.open'); };
    }, [interactionActions, video360.open, i18n.language, t]);

    useEffect(() => {
        interactionActions.register('video.open', (_interactableId: string, payload: any) => {
            ctrl.handlePlayVideo({
                id: String(payload.videoId || payload.id || ''),
                title: String(payload.title || t('streaming.defaultVideoTitle')),
                description: payload.description ? String(payload.description) : undefined,
                source: String(payload.source || ''),
                durationSeconds: payload.durationSeconds ? Number(payload.durationSeconds) : undefined,
                onCompleteAction: payload.onCompleteAction || undefined,
            });
        });
        return () => { interactionActions.unregister('video.open'); };
    }, [interactionActions, ctrl.handlePlayVideo, t]);

    // Declarative avatar-prim visibility (NPC path only).
    //
    // The avatar model must be hidden EXACTLY while its chat panel is open.
    // Earlier this was a fire-and-forget toggle (send `hide` on open, `show`
    // on close): a single `show` lost to a stream reconnect, a `!streamReady`
    // gate, or a busy/dropped data channel left the avatar permanently
    // invisible. Instead we send the *desired* state and re-send it whenever
    // the stream (re)connects — so any missed message self-heals on the next
    // `streamReady` transition. `hiddenNpcPrimRef` remembers what we hid so we
    // can always restore it even if the config primPath has since cleared.
    useEffect(() => {
        if (!stream.streamReady) return;
        const primPath = ctrl.avatarChatConfig?.primPath || null;
        const wantHidden = chatOpenSource === 'npc' && ctrl.avatarChatOpen && !!primPath;
        const prevHidden = hiddenNpcPrimRef.current;

        if (wantHidden) {
            if (prevHidden && prevHidden !== primPath) {
                sendMessage('avatarPrim.show', { primPath: prevHidden });
            }
            hiddenNpcPrimRef.current = primPath;
            sendMessage('avatarPrim.hide', { primPath });
        } else if (prevHidden) {
            sendMessage('avatarPrim.show', { primPath: prevHidden });
            hiddenNpcPrimRef.current = null;
        }
    }, [ctrl.avatarChatOpen, chatOpenSource, ctrl.avatarChatConfig?.primPath, stream.streamReady]);

    useEffect(() => {
        if (!stream.streamReady || !ctrl.avatarChatOpen) return;
        const primPath = ctrl.avatarChatConfig?.primPath;
        if (!primPath) return;
        sendMessage('npcMarkers.hide', { primPath });
        return () => { sendMessage('npcMarkers.show', { primPath }); };
    }, [ctrl.avatarChatOpen, ctrl.avatarChatConfig?.primPath, stream.streamReady]);

    // Hide peer CMS icons and CMS NPC meshes (Kit → NpcImmersiveVisibility), plus markers.
    // CMS headphones for the active spot are hidden via CmsIconVisibility (not avatarPrim).
    useEffect(() => {
        if (!stream.streamReady || !spatialSound.isOpen) return;
        const primPath = spatialSound.entry?.primPath;
        if (!primPath) return;
        sendMessage('cmsIcons.hideOthers', {});
        sendMessage('npcMarkers.hide', {});
        return () => {
            sendMessage('cmsIcons.restore', {});
            sendMessage('npcMarkers.show', {});
        };
    }, [spatialSound.isOpen, spatialSound.entry?.primPath, stream.streamReady]);

    // Same peer-icon suppression for 360° video overlay
    useEffect(() => {
        if (!stream.streamReady || !video360.isOpen) return;
        const primPath = video360.entry?.primPath;
        if (!primPath) return;
        sendMessage('cmsIcons.hideOthers', {});
        sendMessage('npcMarkers.hide', {});
        return () => {
            sendMessage('cmsIcons.restore', {});
            sendMessage('npcMarkers.show', {});
        };
    }, [video360.isOpen, video360.entry?.primPath, stream.streamReady]);

    // AI response tracking for search view
    const welcomeMessages = conversation.getMessages(welcomeAvatarChatConfig.avatarId);
    const lastAIResponse = useMemo(() => {
        if (!sentFromSearchView) return undefined;
        for (let i = welcomeMessages.length - 1; i >= 0; i--) {
            if (welcomeMessages[i].role === 'assistant') return welcomeMessages[i];
        }
        return undefined;
    }, [welcomeMessages, sentFromSearchView]);

    // Chat handlers
    const handleChatClose = useCallback(() => {
        // Just flip the chat state — the declarative visibility effect above
        // observes this and restores the avatar prim (and re-restores on the
        // next reconnect if the message is dropped now). Avoids a second,
        // streamReady-gated `show` that could be skipped mid-reconnect.
        ctrl.setAvatarChatOpen(false);
        setChatOpenSource(null);
    }, [ctrl.setAvatarChatOpen]);

    const handleChatBack = useMemo(
        () => chatOpenSource === 'search' ? handleChatClose : undefined,
        [chatOpenSource, handleChatClose],
    );

    const handleChatSend = useCallback((text: string) => {
        sendMessage('ai.agent.request', {
            text,
            avatarId: ctrl.avatarChatConfig!.avatarId,
            language: aiLanguageFor(i18n.language),
        });
    }, [ctrl.avatarChatConfig, i18n.language]);

    const handleChatQuickAction = useCallback((actionId: string) => {
        const action = ctrl.avatarChatConfig!.quickActions?.find(a => a.id === actionId);
        const text = resolveInteractionConfigString(action?.label, i18n.language, t) || actionId;
        sendMessage('ai.agent.request', {
            text,
            avatarId: ctrl.avatarChatConfig!.avatarId,
            quickActionId: actionId,
            language: aiLanguageFor(i18n.language),
        });
    }, [ctrl.avatarChatConfig, i18n.language, t]);

    const handleChatUserMessage = useCallback((msg: AvatarChatMessage) => {
        conversation.addMessage(ctrl.avatarChatConfig!.avatarId, msg);
    }, [conversation, ctrl.avatarChatConfig]);

    const handleSearchSendToAI = useCallback((text: string) => {
        const avatarId = welcomeAvatarChatConfig.avatarId;
        conversation.addMessage(avatarId, { role: 'user', text });
        setSentFromSearchView(true);
        sendMessage('ai.agent.request', {
            text,
            avatarId,
            language: aiLanguageFor(i18n.language),
        });
    }, [conversation, welcomeAvatarChatConfig.avatarId, i18n.language]);

    const handleOpenAssistantChat = useCallback(() => {
        ctrl.setAvatarChatConfig(welcomeAvatarChatConfig);
        ctrl.setAvatarChatOpen(true);
        setChatOpenSource('search');
        setSentFromSearchView(false);
    }, [ctrl.setAvatarChatConfig, ctrl.setAvatarChatOpen, welcomeAvatarChatConfig]);

    const value = useMemo<ChatContextType>(() => ({
        conversation,
        interactionActions,
        chatOpenSource,
        setChatOpenSource,
        avatarAgentTyping,
        welcomeAvatarChatConfig,
        lastAIResponseText: lastAIResponse?.text,
        lastAIResponseIsError: lastAIResponse?.isError,
        handleChatClose,
        handleChatBack,
        handleChatSend,
        handleChatQuickAction,
        handleChatUserMessage,
        handleSearchSendToAI,
        handleOpenAssistantChat,
        setAvatarAgentTyping,
    }), [
        conversation, interactionActions, chatOpenSource, avatarAgentTyping,
        welcomeAvatarChatConfig, lastAIResponse,
        handleChatClose, handleChatBack, handleChatSend, handleChatQuickAction,
        handleChatUserMessage, handleSearchSendToAI, handleOpenAssistantChat,
    ]);

    return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

export function useChat(): ChatContextType {
    const ctx = useContext(ChatContext);
    if (!ctx) throw new Error('useChat must be used within ChatProvider');
    return ctx;
}

export { ChatContext };
