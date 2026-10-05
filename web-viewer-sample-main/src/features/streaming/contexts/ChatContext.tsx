import React, { createContext, useContext, useState, useCallback, useMemo, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { sendMessage } from '../messaging';
import { aiLanguageFor } from '../../../services/aiLanguage';
import { buildAiChatAppContext } from '../../../services/aiChatAppContext';
import { readUserPrefs } from '../../../services/userPrefs/userPrefsStorage';
import { parseVoiceProfile, FEMALE_VOICE_PROFILE } from '../../../services/speechSynthesis';
import { useConversationStore } from '../hooks/useConversationStore';
import { useInteractionActions } from '../hooks/useInteractionActions';
import type { AvatarChatConfig, AvatarChatMessage, QuickAction } from '../overlays/avatarChat/AvatarChatOverlay';
import { useControl } from './ControlContext';
import { useEnvironment } from './EnvironmentContext';
import { useNavigation } from './NavigationContext';
import { useStream } from './StreamContext';
import { useSpatialSound } from './SpatialSoundContext';
import { useVideo360 } from './Video360Context';
import { resolveInteractionConfigString } from '../utils/cmsLocalizedString';
import { tryConsumeNavTourSagaClick } from '../../cu/overlays/onboarding/navTour/navTourInteractionBridge';
import {
    openCoinPoiFromIconConfig,
    openSpatialSoundFromIconConfig,
    openVideo360FromIconConfig,
    openVideobookFromIconConfig,
    pickNearestIconConfig,
} from '../utils/openCmsRichMedia';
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

function sameChatAvatar(a: string, b: string): boolean {
    const norm = (id: string) => id.trim().toLowerCase().replace(/^avatar_/, '');
    return norm(a) === norm(b);
}

function pointsIncludePrim(points: InteractionPointDef[], primPath: string): boolean {
    const want = primPath.trim().replace(/\/$/, '');
    if (!want) return false;
    return points.some((point) => {
        const npcPath = String(point.npcConfig?.primPath || '').trim().replace(/\/$/, '');
        const posPath = String(point.position?.primPath || '').trim().replace(/\/$/, '');
        return npcPath === want || posPath === want;
    });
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
    /** Latest Saga reply that was sent from search. Absent once Open Chat clears that flag. */
    lastSearchAssistantMessage?: AvatarChatMessage;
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
    const env = useEnvironment();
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

    // CMS greeting and suggested prompts live on the config captured when chat
    // opened. Language changes rebuild welcomeAvatarChatConfig; copy that onto
    // the open chat so those prompts update without closing it.
    useEffect(() => {
        if (!ctrl.avatarChatOpen) return;
        const current = ctrl.avatarChatConfig;
        if (!current) return;
        if (!sameChatAvatar(current.avatarId, welcomeAvatarChatConfig.avatarId)) return;
        const liveActions = welcomeAvatarChatConfig.quickActions ?? [];
        if (liveActions.length === 0 && !welcomeAvatarChatConfig.greeting) return;
        const nextGreeting = welcomeAvatarChatConfig.greeting || current.greeting;
        const nextActions = liveActions.length > 0 ? liveActions : current.quickActions;
        if (current.greeting === nextGreeting && current.quickActions === nextActions) return;
        ctrl.setAvatarChatConfig({
            ...current,
            greeting: nextGreeting,
            quickActions: nextActions,
        });
    }, [
        i18n.language,
        ctrl.avatarChatOpen,
        ctrl.avatarChatConfig,
        ctrl.setAvatarChatConfig,
        welcomeAvatarChatConfig,
    ]);

    /** Prim hidden for NPC chat — ref survives effect re-runs (e.g. onboarding dismiss). */
    const hiddenNpcPrimRef = useRef<string | null>(null);
    /** Last hidden prim we have seen in the live interaction points. */
    const hiddenPrimSeenRef = useRef<string | null>(null);
    const streamReadySeenRef = useRef(false);

    // Register avatarChat.open interaction
    useEffect(() => {
        interactionActions.register('avatarChat.open', (_interactableId: string, payload: any) => {
            if (payload?.chatEnabled === false) {
                return;
            }
            const avatarId = String(payload.avatarId || '');

            // Interact step ends here. Chat still opens — the tour does not
            // apply the CMS interaction range.
            tryConsumeNavTourSagaClick(avatarId);

            const name = String(payload.avatarName || t('streaming.defaultAvatarName'));
            ctrl.setAvatarChatConfig(chatConfigFromCmsNpc(payload, name));
            ctrl.setAvatarChatOpen(true);
            setChatOpenSource('npc');
        });
        return () => { interactionActions.unregister('avatarChat.open'); };
    }, [interactionActions, ctrl.setAvatarChatConfig, ctrl.setAvatarChatOpen, t]);

    // Pill and 3D icon both call open*FromIconConfig; Kit payloads merge with nearest iconConfig.
    const nearestIconRef = useRef(ctrl.nearestIcon);
    nearestIconRef.current = ctrl.nearestIcon;
    const videobookOpenCtrlRef = useRef({
        setVideobookShowEntrySplash: ctrl.setVideobookShowEntrySplash,
        setVideobookEntry: ctrl.setVideobookEntry,
        setVideobookOpen: ctrl.setVideobookOpen,
    });
    videobookOpenCtrlRef.current = {
        setVideobookShowEntrySplash: ctrl.setVideobookShowEntrySplash,
        setVideobookEntry: ctrl.setVideobookEntry,
        setVideobookOpen: ctrl.setVideobookOpen,
    };
    useEffect(() => {
        interactionActions.register('videobook.open', (_interactableId: string, payload: any) => {
            openVideobookFromIconConfig(
                videobookOpenCtrlRef.current,
                pickNearestIconConfig(payload, nearestIconRef.current),
                i18n.language,
                t,
            );
        });
        return () => { interactionActions.unregister('videobook.open'); };
    }, [interactionActions, i18n.language, t]);

    useEffect(() => {
        interactionActions.register('spatialSound.open', (_interactableId: string, payload: any) => {
            openSpatialSoundFromIconConfig(
                spatialSound.open,
                pickNearestIconConfig(payload, nearestIconRef.current),
                i18n.language,
                t,
            );
        });
        return () => { interactionActions.unregister('spatialSound.open'); };
    }, [interactionActions, spatialSound.open, i18n.language, t]);

    // Unused while coins have no pick collider (pill-only). Kept so a future
    // 3D click uses the same helper as the proximity pill.
    useEffect(() => {
        interactionActions.register('coinPoi.open', (_interactableId: string, payload: any) => {
            openCoinPoiFromIconConfig(
                { setCoinPoiPayload: ctrl.setCoinPoiPayload, setCoinPoiOpen: ctrl.setCoinPoiOpen },
                pickNearestIconConfig(payload, nearestIconRef.current),
                t,
            );
        });
        return () => { interactionActions.unregister('coinPoi.open'); };
    }, [interactionActions, ctrl.setCoinPoiPayload, ctrl.setCoinPoiOpen, t]);

    useEffect(() => {
        interactionActions.register('video360.open', (_interactableId: string, payload: any) => {
            openVideo360FromIconConfig(
                video360.open,
                pickNearestIconConfig(payload, nearestIconRef.current),
                i18n.language,
                t,
            );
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
        if (!stream.streamReady) {
            streamReadySeenRef.current = false;
            return;
        }
        const reconnected = !streamReadySeenRef.current;
        streamReadySeenRef.current = true;

        const primPath = ctrl.avatarChatConfig?.primPath || null;
        const inPoints = !!primPath && pointsIncludePrim(nav.interactionPointDefs, primPath);
        if (inPoints && primPath) {
            hiddenPrimSeenRef.current = primPath;
        }
        // Event change removed this NPC. Release the hide now so the next event
        // that spawns the same path is not left invisible.
        const npcLeft = !!primPath
            && hiddenPrimSeenRef.current === primPath
            && !inPoints;
        const wantHidden = chatOpenSource === 'npc' && ctrl.avatarChatOpen && !!primPath && !npcLeft;
        const prevHidden = hiddenNpcPrimRef.current;

        if (wantHidden && primPath) {
            if (prevHidden && prevHidden !== primPath) {
                sendMessage('avatarPrim.show', { primPath: prevHidden });
                sendMessage('npcMarkers.show', { primPath: prevHidden });
            }
            const alreadyHidden = prevHidden === primPath;
            hiddenNpcPrimRef.current = primPath;
            if (!alreadyHidden || reconnected) {
                sendMessage('avatarPrim.hide', { primPath });
                sendMessage('npcMarkers.hide', { primPath });
            }
        } else if (prevHidden) {
            sendMessage('avatarPrim.show', { primPath: prevHidden });
            sendMessage('npcMarkers.show', { primPath: prevHidden });
            hiddenNpcPrimRef.current = null;
            if (npcLeft) {
                hiddenPrimSeenRef.current = null;
            }
        }
    }, [
        ctrl.avatarChatOpen,
        chatOpenSource,
        ctrl.avatarChatConfig?.primPath,
        stream.streamReady,
        nav.interactionPointDefs,
    ]);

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

    const sendAgentRequest = useCallback((avatarId: string, fields: Record<string, unknown>) => {
        const prefs = readUserPrefs();
        sendMessage('ai.agent.request', {
            ...fields,
            avatarId,
            language: aiLanguageFor(i18n.language),
            appContext: buildAiChatAppContext({
                avatarId,
                envVolume: prefs.envVolume,
                textSizePct: prefs.textSizePct,
                cameraHeightM: env.cameraHeight,
                timeOfDayMinutes: env.timeOfDayMinutes,
                peopleVisible: ctrl.peopleVisible,
                cmsCatalogSynced: ctrl.cmsCatalogSynced,
                cmsEvents: ctrl.cmsEvents,
                selectedCmsEventId: ctrl.selectedCmsEventId,
            }),
        });
    }, [
        i18n.language,
        env.cameraHeight,
        env.timeOfDayMinutes,
        ctrl.peopleVisible,
        ctrl.cmsCatalogSynced,
        ctrl.cmsEvents,
        ctrl.selectedCmsEventId,
    ]);

    const handleChatSend = useCallback((text: string) => {
        sendAgentRequest(ctrl.avatarChatConfig!.avatarId, { text });
    }, [ctrl.avatarChatConfig, sendAgentRequest]);

    const handleChatQuickAction = useCallback((actionId: string) => {
        const action = ctrl.avatarChatConfig!.quickActions?.find(a => a.id === actionId);
        const text = resolveInteractionConfigString(action?.label, i18n.language, t) || actionId;
        sendAgentRequest(ctrl.avatarChatConfig!.avatarId, { text, quickActionId: actionId });
    }, [ctrl.avatarChatConfig, i18n.language, t, sendAgentRequest]);

    const handleChatUserMessage = useCallback((msg: AvatarChatMessage) => {
        conversation.addMessage(ctrl.avatarChatConfig!.avatarId, msg);
    }, [conversation, ctrl.avatarChatConfig]);

    const handleSearchSendToAI = useCallback((text: string) => {
        const avatarId = welcomeAvatarChatConfig.avatarId;
        conversation.addMessage(avatarId, { role: 'user', text });
        setSentFromSearchView(true);
        sendAgentRequest(avatarId, { text });
    }, [conversation, welcomeAvatarChatConfig.avatarId, sendAgentRequest]);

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
        lastSearchAssistantMessage: lastAIResponse,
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
