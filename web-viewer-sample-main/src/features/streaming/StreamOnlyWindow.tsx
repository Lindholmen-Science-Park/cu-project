/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 *
 * NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
 * property and proprietary rights in and to this material, related
 * documentation and any modifications thereto. Any use, reproduction,
 * disclosure or distribution of this material and related documentation
 * without an express license agreement from NVIDIA CORPORATION or
 * its affiliates is strictly prohibited.
 */
import React, { useState, useEffect, useLayoutEffect, useCallback, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { createPortal } from 'react-dom';

import AppStream from './AppStream';
import './DarkMode.css';
import { AppProps } from './Window';
import StreamConfig from '../../config/stream.config.json';
import UIControls, { CameraType } from '../ui/UIControls';
import JoystickWidget from '../ui/JoystickWidget';
import WeatherWidget from '../environment/WeatherWidget';
import EnvironmentalLightWidget from '../environment/EnvironmentalLightWidget';
import { InteractionBoxesOverlay } from '../ui/interactionBoxes/InteractionBoxesOverlay';

import { FIXED_CAMERAS, sendMessage } from './streamConstants';
import { registerViewTransitionBegin, useViewTransitionController, beginViewTransition } from './viewTransition';
import ExitsWidget from './widgets/ExitsWidget';
import RestroomWidget from './widgets/RestroomWidget';
import QuietZoneWidget from './widgets/QuietZoneWidget';
import SeatNavigateWidget from './widgets/SeatNavigateWidget';
import CameraPathfindingWidget from './widgets/CameraPathfindingWidget';
import SoundCostWidget from './widgets/SoundCostWidget';
import OsmNavigateWidget from './widgets/OsmNavigateWidget';
import LoadingOverlay from './components/LoadingOverlay';
import SceneLoadingOverlay from './components/SceneLoadingOverlay';
import PlacementButtons from './components/PlacementButtons';
import TriggerZoneToast from './components/TriggerZoneToast';

import { useStreamConnection } from './hooks/useStreamConnection';
import { useCustomEventHandler } from './hooks/useCustomEventHandler';
import { useNavigationHandlers } from './hooks/navigationHandlers';
import { useEnvironmentHandlers } from './hooks/useEnvironmentHandlers';
import { useControlHandlers } from './hooks/useControlHandlers';
import { useJoystickHandlers } from './hooks/useJoystickHandlers';
import { useInteractionActions } from './hooks/useInteractionActions';
import { useConversationStore } from './hooks/useConversationStore';
import AvatarChatOverlay from '../ui/avatarChat/AvatarChatOverlay';
import type { AvatarChatConfig } from '../ui/avatarChat/AvatarChatOverlay';
import VideoPlayerOverlay from '../ui/videoPlayer/VideoPlayerOverlay';
import NpcBubbleOverlay from '../ui/npcBubble/NpcBubbleOverlay';
import CUControls from '../cu/CUControls';
import UsdEditPanel from '../ui/UsdEditPanel';
import { useAppMode } from '../../context/AppModeContext';
import OnboardingOverlay from '../onboarding/OnboardingOverlay';

declare global {
    interface Window {
        AppStreamer?: any;
    }
}

const WELCOME_AVATAR_CHAT_BASE = {
    avatarId: 'red' as const,
    avatarName: 'Red',
    avatarImage: 'red_image.png',
    primPath: '/World/Red',
    chatBackgroundImage: 'red.svg',
};

// Persist seat panel sticky-open across StreamOnlyWindow remounts (e.g. view transitions).
let lastSeatPanelStickyOpen = false;
let lastSeatPanelDraft: { section: string; row: string; seat: string } = { section: '', row: '', seat: '' };

const StreamOnlyWindow: React.FC<AppProps> = (props) => {
    const isViewer = props.isViewer ?? false;
    const [viewerJoined, setViewerJoined] = useState(false);
    const { mode: appMode } = useAppMode();
    const { t } = useTranslation();

    const WELCOME_AVATAR_CHAT_CONFIG = useMemo<AvatarChatConfig>(() => ({
        ...WELCOME_AVATAR_CHAT_BASE,
        greeting: t('streaming.welcomeGreeting'),
        quickActions: [
            { id: 'navigate_help', label: t('streaming.quickActionNavigate') },
            { id: 'horseshow_info', label: t('streaming.quickActionHorseshow') },
        ],
    }), [t]);

    // ── Stream connection lifecycle ──
    const stream = useStreamConnection(props.userId, props.onStreamFailed, isViewer);

    // ── Navigation state & handlers ──
    const nav = useNavigationHandlers(stream.streamReady);

    // ── Environment, camera, sound state & handlers ──
    const env = useEnvironmentHandlers(stream.streamReady);

    // ── Control mode, markers, incidents, people, NPCs ──
    const ctrl = useControlHandlers();

    // ── Onboarding intro ──
    const [onboardingVisible, setOnboardingVisible] = useState(true);
    const handleOnboardingDone = useCallback(() => setOnboardingVisible(false), []);

    // ── Invert touch look (mobile-natural scrolling) ──
    const [invertTouchLook, setInvertTouchLook] = useState(true);
    const handleInvertTouchLookToggle = useCallback(() => setInvertTouchLook(prev => !prev), []);

    // ── Joystick input ──
    const joystick = useJoystickHandlers(stream.streamReady, ctrl.controlMode);

    // ── Video focus for native carb.input keyboard forwarding ──
    // The WebRTC SDK forwards keyboard events only when the <video> has focus.
    // In WASD mode we keep focus on the video so key events reach Kit via carb.input.
    useEffect(() => {
        if (!stream.streamReady || ctrl.controlMode !== 'wasd') return;

        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;

        video.tabIndex = 0;
        video.focus();

        const refocus = (e: FocusEvent) => {
            const target = e.relatedTarget as HTMLElement | null;
            if (target?.tagName === 'TEXTAREA') return;
            if (target?.tagName === 'INPUT') {
                const inputType = (target as HTMLInputElement).type?.toLowerCase();
                if (inputType === 'text' || inputType === 'search' || inputType === 'email' || inputType === 'password') return;
            }
            requestAnimationFrame(() => video.focus());
        };

        video.addEventListener('blur', refocus);
        return () => video.removeEventListener('blur', refocus);
    }, [stream.streamReady, ctrl.controlMode]);

    // ── Interaction action registry ──
    const interactionActions = useInteractionActions();

    useEffect(() => {
        interactionActions.register('avatarChat.open', (_interactableId: string, payload: any) => {
            const avatarId = String(payload.avatarId || '');

            // For the welcome avatar, use frontend-translated config so the
            // greeting and quick-action labels respect the active language.
            if (avatarId === WELCOME_AVATAR_CHAT_BASE.avatarId) {
                ctrl.setAvatarChatConfig(WELCOME_AVATAR_CHAT_CONFIG);
                ctrl.setAvatarChatOpen(true);
                setChatOpenSource('npc');
                return;
            }

            const name = String(payload.avatarName || t('streaming.defaultAvatarName'));
            const config: AvatarChatConfig = {
                avatarId,
                avatarName: name,
                avatarImage: payload.avatarImage,
                greeting: String(payload.greeting || t('streaming.defaultGreeting')),
                quickActions: Array.isArray(payload.quickActions) ? payload.quickActions : [],
                primPath: payload.primPath || `/World/${name}`,
                chatBackgroundImage: payload.chatBackgroundImage,
            };
            ctrl.setAvatarChatConfig(config);
            ctrl.setAvatarChatOpen(true);
            setChatOpenSource('npc');
        });
        return () => { interactionActions.unregister('avatarChat.open'); };
    }, [interactionActions, ctrl.setAvatarChatConfig, ctrl.setAvatarChatOpen, WELCOME_AVATAR_CHAT_CONFIG]);

    // ── Avatar agent chat — per-avatar conversation store ──
    const conversation = useConversationStore();
    const [avatarAgentTyping, setAvatarAgentTyping] = useState(false);
    const avatarAgentHandlerRegistered = useRef(false);
    const [chatOpenSource, setChatOpenSource] = useState<'npc' | 'search' | null>(null);

    // Hide/show the NPC avatar prim only when the chat was opened by
    // clicking the avatar or its speech bubble (not from the search view).
    useEffect(() => {
        if (!stream.streamReady || chatOpenSource !== 'npc') return;
        const primPath = ctrl.avatarChatConfig?.primPath;
        if (!primPath || !ctrl.avatarChatOpen) return;
        sendMessage('avatarPrim.hide', { primPath });
        return () => {
            sendMessage('avatarPrim.show', { primPath });
        };
    }, [ctrl.avatarChatOpen, chatOpenSource, ctrl.avatarChatConfig?.primPath, stream.streamReady]);

    useEffect(() => {
        if (!stream.streamReady || !ctrl.avatarChatOpen) return;
        sendMessage('npcMarkers.hide', {});
        return () => { sendMessage('npcMarkers.show', {}); };
    }, [ctrl.avatarChatOpen, stream.streamReady]);

    // Tracks whether we sent from search in the current search-open session
    const [sentFromSearchView, setSentFromSearchView] = useState(false);

    // Send a message to the AI from the search view input
    const handleSearchSendToAI = useCallback((text: string) => {
        const avatarId = WELCOME_AVATAR_CHAT_CONFIG.avatarId;
        conversation.addMessage(avatarId, { role: 'user', text });
        setSentFromSearchView(true);
        if ((window as any).sendCustomMessage) {
            (window as any).sendCustomMessage('ai.agent.request', { text, avatarId });
        }
    }, [conversation]);

    // Latest AI response for the welcome avatar (shown truncated in search bubble)
    const welcomeMessages = conversation.getMessages(WELCOME_AVATAR_CHAT_CONFIG.avatarId);
    const lastAIResponse = useMemo(() => {
        if (!sentFromSearchView) return undefined;
        for (let i = welcomeMessages.length - 1; i >= 0; i--) {
            if (welcomeMessages[i].role === 'assistant') {
                return welcomeMessages[i];
            }
        }
        return undefined;
    }, [welcomeMessages, sentFromSearchView]);

    // Request video catalog from Kit once the scene is loaded
    useEffect(() => {
        if (stream.streamReady && !stream.sceneLoading) {
            sendMessage('videoListRequest', {});
        }
    }, [stream.streamReady, stream.sceneLoading]);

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
    }, [interactionActions, ctrl.handlePlayVideo]);

    // ── Available scenes (populated from Kit via sceneListSync) ──
    const [availableScenes, setAvailableScenes] = useState<{ id: string; label: string }[]>([]);

    // ── Viewport capture (rendered) state ──
    const [viewportCaptureStatus, setViewportCaptureStatus] = useState<'idle' | 'capturing'>('idle');

    /** Figma 5691-2411 — seat + confetti; shown on seat arrival / teleport */
    const [seatArrivalCelebrationVisible, setSeatArrivalCelebrationVisible] = useState(false);
    const seatArrivalCelebrationTimerRef = useRef<number | null>(null);
    const [seatArrivalLabel, setSeatArrivalLabel] = useState<string | null>(null);
    /** CU: Find my seat -chipistä pakotettu panelin avaus (myös jos jo open/peek). */
    const [seatForceExpandSignal, setSeatForceExpandSignal] = useState(0);
    /** Keep seat panel open unless user explicitly closes it. */
    const [seatPanelStickyOpen, setSeatPanelStickyOpen] = useState(lastSeatPanelStickyOpen);
    const [seatPanelDraft, setSeatPanelDraft] = useState(lastSeatPanelDraft);

    const viewTransitionCtrl = useViewTransitionController();

    useEffect(() => {
        registerViewTransitionBegin(viewTransitionCtrl.begin);
        return () => registerViewTransitionBegin(null);
    }, [viewTransitionCtrl.begin]);

    const handleCameraChangeForUi = useCallback(
        (cameraType: CameraType) => {
            beginViewTransition({
                target: cameraType === 'first_person' ? 'firstPerson' : 'birdEye',
                message: cameraType === 'first_person' ? t('streaming.enteringFirstPerson') : t('streaming.switchingOverview'),
                onFadeOutComplete: () => env.handleCameraChange(cameraType),
            });
        },
        [env],
    );

    // const handleWelcomeAvatarPress = useCallback(() => {
    //     ctrl.setAvatarChatConfig(WELCOME_AVATAR_CHAT_CONFIG);
    //     ctrl.setAvatarChatOpen(true);
    //     setChatOpenSource('npc');
    // }, [ctrl.setAvatarChatConfig, ctrl.setAvatarChatOpen]);

    // ── Custom event handler (dispatches Kit events to all state setters) ──
    const events = useCustomEventHandler({
        setNavmeshActive: nav.setNavmeshActive,
        setActiveSpotRouteId: nav.setActiveSpotRouteId,
        setMovingToSpotId: nav.setMovingToSpotId,
        setRouteMeasureByRouteId: nav.setRouteMeasureByRouteId,
        setExitsResults: nav.setExitsResults,
        setActiveSeatRouteId: nav.setActiveSeatRouteId,
        setMovingToSeatId: nav.setMovingToSeatId,
        lastSeatPositionRef: nav.lastSeatPositionRef,
        setSeatingLayout: nav.setSeatingLayout,
        setAvailableSeatingLayouts: nav.setAvailableSeatingLayouts,
        setCameraDataHeatmapActive: env.setCameraDataHeatmapActive,
        setCameraDataTrackerActive: env.setCameraDataTrackerActive,
        setCameraDataStats: env.setCameraDataStats,
        setPeopleVisible: ctrl.setPeopleVisible,
        setLightCullingEnabled: ctrl.setLightCullingEnabled,
        setTileCullingEnabled: ctrl.setTileCullingEnabled,
        setActiveFixedCamera: env.setActiveFixedCamera,
        setPlacedCameras: env.setPlacedCameras,
        setUiInteractionBoxes: ctrl.setUiInteractionBoxes,
        setInteractionPointDefs: nav.setInteractionPointDefs,
        setNpcTestActive: ctrl.setNpcTestActive,
        setMaintenanceBotsActive: ctrl.setMaintenanceBotsActive,
        setCameraDepthStatus: env.setCameraDepthStatus,
        setCameraDepthPointCount: env.setCameraDepthPointCount,
        setCameraDepthObstacleCount: env.setCameraDepthObstacleCount,
        setCameraDepthPointsVisible: env.setCameraDepthPointsVisible,
        setCameraDepthAreasVisible: env.setCameraDepthAreasVisible,
        setNavmeshBaking: nav.setNavmeshBaking,
        setNavmeshMode: nav.setNavmeshMode,
        setCameraDataCalcActive: env.setCameraDataCalcActive,
        setCameraDataCalcBaking: env.setCameraDataCalcBaking,
        setSoundDataCalcActive: env.setSoundDataCalcActive,
        setSoundDataCalcBaking: env.setSoundDataCalcBaking,
        setActiveExitRouteId: nav.setActiveExitRouteId,
        setMovingToExitId: nav.setMovingToExitId,
        lastExitPrimPathRef: nav.lastExitPrimPathRef,
        setRestroomResults: nav.setRestroomResults,
        setActiveRestroomRouteId: nav.setActiveRestroomRouteId,
        setMovingToRestroomId: nav.setMovingToRestroomId,
        lastRestroomPrimPathRef: nav.lastRestroomPrimPathRef,
        setQuietZoneResults: nav.setQuietZoneResults,
        setActiveQuietZoneRouteId: nav.setActiveQuietZoneRouteId,
        setMovingToQuietZoneId: nav.setMovingToQuietZoneId,
        lastQuietZonePrimPathRef: nav.lastQuietZonePrimPathRef,
        setTriggerZoneNotification: ctrl.setTriggerZoneNotification,
        triggerZoneTimerRef: ctrl.triggerZoneTimerRef,
        sceneLoadingRef: stream.sceneLoadingRef,
        navigationSpotsRef: nav.navigationSpotsRef,
        setOsmRouteInfo: nav.setOsmRouteInfo,
        setVideoList: ctrl.setVideoList,
        setVideoPlayerOpen: ctrl.setVideoPlayerOpen,
        setVideoPlayerConfig: ctrl.setVideoPlayerConfig,
        dispatchInteractionAction: interactionActions.dispatch,
        setViewportCaptureStatus,
        setStadiumLodLight: ctrl.setStadiumLodLight,
        setCurrentCamera: env.setCurrentCamera,
        setSeatArrivalCelebrationVisible,
        seatArrivalCelebrationTimerRef,
        setSeatArrivalLabel,
        setUsdEditPhase: ctrl.setUsdEditPhase,
        setNextClickSelectsVertex: ctrl.setNextClickSelectsVertex,
        setNextClickSelectsPrim: ctrl.setNextClickSelectsPrim,
        setSelectedVertexInfo: ctrl.setSelectedVertexInfo,
        setEditingMeshPath: ctrl.setEditingMeshPath,
        setEditingVertexCount: ctrl.setEditingVertexCount,
        setTransformInfo: ctrl.setTransformInfo,
        setUsdEditSaveStatus: ctrl.setUsdEditSaveStatus,
        setSublayerList: ctrl.setSublayerList,
        setMarkerPlacementArmed: ctrl.setMarkerPlacementArmed,
        setSelectedMarkerInfo: ctrl.setSelectedMarkerInfo,
        setAvailableScenes,
        setNearestNpc: ctrl.setNearestNpc,
    });

    // Combined event handler (own + scene + child-registered handlers)
    const combinedHandleCustomEvent = useMemo(
        () => events.createCombinedHandler(stream.processSceneEvent),
        [events, stream.processSceneEvent],
    );

    // Register a child event handler for ai.agent.* events
    useEffect(() => {
        if (avatarAgentHandlerRegistered.current) return;
        avatarAgentHandlerRegistered.current = true;

        const handler = (evt: any) => {
            if (!evt?.event_type) return;
            const p = evt.payload || evt;
            const avatarId = p.avatarId ?? p.avatar_id ?? 'default';

            if (evt.event_type === 'ai.agent.typing') {
                setAvatarAgentTyping(true);
            } else if (evt.event_type === 'ai.agent.done') {
                setAvatarAgentTyping(false);
            } else if (evt.event_type === 'ai.agent.response') {
                setAvatarAgentTyping(false);
                const text = p.text ?? '';
                if (text) {
                    conversation.addMessage(avatarId, { role: 'assistant', text });
                }
            } else if (evt.event_type === 'ai.agent.error') {
                setAvatarAgentTyping(false);
                const text = p.text ?? t('streaming.genericError');
                conversation.addMessage(avatarId, { role: 'assistant', text, isError: true });
            }
        };
        combinedHandleCustomEvent(handler);
    }, [combinedHandleCustomEvent, conversation]);

    // Clear child event handlers on retry (remount)
    const retryConnection = useCallback(() => {
        events.clearHandlers();
        stream.retryConnection();
    }, [events, stream]);

    // Clear interaction boxes on scene switch
    const handleSceneSwitch = useCallback((sceneId: string) => {
        ctrl.setUiInteractionBoxes(null);
        stream.handleSceneSwitch(sceneId);
    }, [ctrl, stream]);

    // Merge static + placed cameras into a single list
    const allFixedCameras = useMemo(
        () => [...FIXED_CAMERAS, ...env.placedCameras],
        [env.placedCameras],
    );

    // Fixed camera needs controlMode
    const handleFixedCameraChange = useCallback(
        (cameraId: string | null) => env.handleFixedCameraChange(cameraId, ctrl.controlMode),
        [env, ctrl.controlMode],
    );

    // Navmesh toggle needs current cost values
    const handleNavmeshToggle = useCallback(
        () => nav.handleNavmeshToggle(env.cctv1TrafficValue, env.cameraCosts, env.soundCosts),
        [nav, env.cctv1TrafficValue, env.cameraCosts, env.soundCosts],
    );

    // Scene-loaded clears fixed camera
    useEffect(() => {
        if (stream.loadingPhase.phase === 'ready') {
            env.setActiveFixedCamera(null);
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [stream.loadingPhase.phase]);

    useEffect(() => {
        if (!nav.movingToSeatId) return;
        setSeatArrivalCelebrationVisible(false);
        if (seatArrivalCelebrationTimerRef.current) {
            window.clearTimeout(seatArrivalCelebrationTimerRef.current);
            seatArrivalCelebrationTimerRef.current = null;
        }
    }, [nav.movingToSeatId]);

    // Cleanup on unmount
    useEffect(() => {
        return () => {
            env.cleanupDebounces();
            ctrl.cleanupTimers();
            if (seatArrivalCelebrationTimerRef.current) window.clearTimeout(seatArrivalCelebrationTimerRef.current);
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const showRetry = stream.loadingText.includes('timeout') || stream.loadingText.includes('failed');

    if (isViewer && !viewerJoined) {
        return (
            <div style={{
                position: 'fixed', top: 0, left: 0, width: '100vw', height: '100vh',
                display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center',
                backgroundColor: '#1a1a1a', color: '#ffffff',
            }}>
                <div style={{ fontSize: '14px', color: '#76b900', fontWeight: '600', letterSpacing: '2px', textTransform: 'uppercase', marginBottom: '8px' }}>
                    {t('streaming.spectatorMode')}
                </div>
                <div style={{ fontSize: '24px', fontWeight: '500', marginBottom: '32px' }}>
                    {t('streaming.readyToJoin')}
                </div>
                <button
                    onClick={() => setViewerJoined(true)}
                    style={{
                        padding: '14px 40px', backgroundColor: '#76b900', color: 'white',
                        border: 'none', borderRadius: '4px', fontSize: '18px',
                        cursor: 'pointer', fontWeight: '600', transition: 'background-color 0.2s',
                    }}
                    onMouseEnter={(e) => (e.currentTarget.style.backgroundColor = '#8dd200')}
                    onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = '#76b900')}
                >
                    {t('streaming.joinSession')}
                </button>
                <div style={{ fontSize: '13px', color: '#888', marginTop: '16px' }}>
                    {t('streaming.viewOnlyDescription')}
                </div>
            </div>
        );
    }

    /** Streamin Play/Pause + yläbanneri näkyvät — piilota paneelin mittarivi ja CU People -nappi */
    const seatStreamOverlayActive =
        !isViewer &&
        stream.streamReady &&
        !!nav.activeSeatRouteId &&
        !nav.activeSeatRouteId.includes(':');

    const [seatRouteCuPortalEl, setSeatRouteCuPortalEl] = useState<HTMLElement | null>(null);
    useLayoutEffect(() => {
        if (!seatStreamOverlayActive) {
            setSeatRouteCuPortalEl(null);
            return;
        }
        const el = document.getElementById('stream-seat-nav-cu-controls-root');
        setSeatRouteCuPortalEl(el);
    }, [seatStreamOverlayActive, stream.streamReady]);

    const closeSeatPanel = useCallback(() => {
        setSeatPanelStickyOpen(false);
        nav.setSeatWidgetOpen(false);
        setSeatPanelDraft({ section: '', row: '', seat: '' });
    }, [nav.setSeatWidgetOpen]);

    const renderCuControls = (embeddedInSeatRoute: boolean) => (
        <CUControls
            embeddedInSeatRoute={embeddedInSeatRoute}
            isVisible={stream.streamReady}
            isViewer={isViewer}
            hideHamburgerButton={seatStreamOverlayActive}
            hidePeopleGroupsButton={seatStreamOverlayActive}
            onExploreClick={() => {
                // Explore view should hide Find my seat panel.
                closeSeatPanel();
                beginViewTransition({
                    target: 'firstPerson',
                    message: t('streaming.goingToEntrance'),
                    onFadeOutComplete: () => {
                        sendMessage('teleportToSpawnpoint', {
                            spawnpointName: 'PlayerSpawnPoint_01',
                            viewType: 'firstPerson',
                        });
                    },
                });
            }}
            onSearchChipNavigate={(intent) => {
                if (intent === 'seat') {
                    setSeatForceExpandSignal((s) => s + 1);
                    setSeatPanelStickyOpen(true);
                    nav.setSeatWidgetOpen(true);
                } else if (intent === 'restroom') {
                    nav.handleOpenRestroomWidget();
                } else if (intent === 'quiet') {
                    nav.handlePreferQuietAreas();
                }
            }}
            hasActiveConversation={conversation.hasConversation(WELCOME_AVATAR_CHAT_CONFIG.avatarId)}
            onOpenAssistantChat={() => {
                ctrl.setAvatarChatConfig(WELCOME_AVATAR_CHAT_CONFIG);
                ctrl.setAvatarChatOpen(true);
                setChatOpenSource('search');
                setSentFromSearchView(false);
            }}
            onSendToAI={handleSearchSendToAI}
            lastAIResponseText={lastAIResponse?.text}
            lastAIResponseIsError={lastAIResponse?.isError}
            aiTyping={avatarAgentTyping}
        />
    );

    useEffect(() => {
        lastSeatPanelStickyOpen = seatPanelStickyOpen;
    }, [seatPanelStickyOpen]);

    useEffect(() => {
        lastSeatPanelDraft = seatPanelDraft;
    }, [seatPanelDraft]);

    useEffect(() => {
        if (!seatPanelStickyOpen) return;
        if (nav.seatWidgetOpen) return;
        nav.setSeatWidgetOpen(true);
    }, [seatPanelStickyOpen, nav.seatWidgetOpen, nav.setSeatWidgetOpen]);

    // Auto-close Find my seat panel after route completion (arrival celebration shown).
    useEffect(() => {
        if (!seatArrivalCelebrationVisible) return;
        closeSeatPanel();
    }, [seatArrivalCelebrationVisible, closeSeatPanel]);

    // Clear arrival label once celebration ends.
    useEffect(() => {
        if (!seatArrivalCelebrationVisible) setSeatArrivalLabel(null);
    }, [seatArrivalCelebrationVisible]);

    const dismissArrivalCelebration = useCallback(() => {
        setSeatArrivalCelebrationVisible(false);
        setSeatArrivalLabel(null);
        if (seatArrivalCelebrationTimerRef.current) {
            window.clearTimeout(seatArrivalCelebrationTimerRef.current);
            seatArrivalCelebrationTimerRef.current = null;
        }
    }, []);

    return (
        <div style={{ position: 'fixed', top: 0, left: 0, width: '100vw', height: '100vh', padding: 0, margin: 0, overflow: 'hidden' }}>
            {/* Pre-stream loading */}
            {!stream.streamReady && (
                <LoadingOverlay loadingText={stream.loadingText} showRetry={showRetry} onRetry={retryConnection} />
            )}

            {/* Floating placement buttons — hidden for viewers */}
            {!isViewer && !seatArrivalCelebrationVisible && (
                <PlacementButtons
                    markerPlacementEnabled={ctrl.markerPlacementEnabled}
                    nextClickPlacesMarker={ctrl.nextClickPlacesMarker}
                    onAddMarkerClick={ctrl.handleAddMarkerClick}
                    incidentPlacementEnabled={ctrl.incidentPlacementEnabled}
                    nextClickPlacesIncident={ctrl.nextClickPlacesIncident}
                    onAddIncidentClick={ctrl.handleAddIncidentClick}
                    incidentSizePreset={ctrl.incidentSizePreset}
                    onIncidentSizePresetChange={ctrl.setIncidentSizePreset}
                    incidentShape={ctrl.incidentShape}
                    onIncidentShapeChange={ctrl.setIncidentShape}
                    cameraPlacementEnabled={ctrl.cameraPlacementEnabled}
                    nextClickPlacesCamera={ctrl.nextClickPlacesCamera}
                    onAddCameraClick={ctrl.handleAddCameraClick}
                />
            )}

            <div id="streamonly-wrapper" style={{ width: '100vw', height: '100vh', visibility: stream.streamReady ? 'visible' : 'hidden', position: 'absolute', top: 0, left: 0 }}>
                {/* Exits widget */}
                {!seatArrivalCelebrationVisible && nav.exitsWidgetOpen && (
                    <ExitsWidget
                        results={nav.exitsResults}
                        activeExitRouteId={nav.activeExitRouteId}
                        movingToExitId={nav.movingToExitId}
                        onClose={nav.handleExitsWidgetClose}
                        onRefresh={nav.handleExitsWidgetRefresh}
                        onExitClick={nav.handleExitClick}
                        onExitMoveStart={nav.handleExitMoveStart}
                        onExitMoveStop={nav.handleExitMoveStop}
                        onTeleport={nav.handlePoiTeleport}
                    />
                )}

                {/* Restroom widget */}
                {!seatArrivalCelebrationVisible && nav.restroomWidgetOpen && (
                    <RestroomWidget
                        results={nav.restroomResults}
                        activeRouteId={nav.activeRestroomRouteId}
                        movingToId={nav.movingToRestroomId}
                        onClose={nav.handleRestroomWidgetClose}
                        onRefresh={nav.handleRestroomWidgetRefresh}
                        onItemClick={nav.handleRestroomClick}
                        onMoveStart={nav.handleRestroomMoveStart}
                        onMoveStop={nav.handleRestroomMoveStop}
                        onTeleport={nav.handlePoiTeleport}
                        onFilterChange={nav.handleRestroomFilterChange}
                        avoidCrowds={nav.avoidCrowds}
                        avoidNoise={nav.avoidNoise}
                        onAvoidCrowdsToggle={nav.handleAvoidCrowdsToggle}
                        onAvoidNoiseToggle={nav.handleAvoidNoiseToggle}
                    />
                )}

                {/* Quiet zone widget */}
                {!seatArrivalCelebrationVisible && nav.quietZoneWidgetOpen && (
                    <QuietZoneWidget
                        results={nav.quietZoneResults}
                        activeRouteId={nav.activeQuietZoneRouteId}
                        movingToId={nav.movingToQuietZoneId}
                        onClose={nav.handleQuietZoneWidgetClose}
                        onRefresh={nav.handleQuietZoneWidgetRefresh}
                        onItemClick={nav.handleQuietZoneClick}
                        onMoveStart={nav.handleQuietZoneMoveStart}
                        onMoveStop={nav.handleQuietZoneMoveStop}
                        onTeleport={nav.handlePoiTeleport}
                        accessibilityMode={nav.navmeshMode}
                    />
                )}

                {/* Seat navigate widget */}
                {!seatArrivalCelebrationVisible && (nav.seatWidgetOpen || seatPanelStickyOpen) && (
                    <SeatNavigateWidget
                        variant={appMode === 'cu' ? 'cu' : 'default'}
                        onClose={closeSeatPanel}
                        onSeatNavigate={nav.handleSeatNavigate}
                        onSeatRouteDismiss={nav.handleSeatRouteDismiss}
                        hideRouteMeasureInPanel={seatStreamOverlayActive}
                        activeSeatRouteId={nav.activeSeatRouteId}
                        movingToSeatId={nav.movingToSeatId}
                        onSeatMoveStart={nav.handleSeatMoveStart}
                        onSeatMoveStop={nav.handleSeatMoveStop}
                        onSeatTeleport={nav.handleSeatTeleport}
                        accessibilityMode={nav.navmeshMode}
                        routeMeasure={nav.routeMeasureByRouteId['seat_nav']}
                        routeMeasureEnabled={nav.routeMeasureEnabled}
                        onRefreshRouteMeasure={nav.handleRefreshSeatRouteMeasure}
                        avoidCrowds={nav.avoidCrowds}
                        avoidNoise={nav.avoidNoise}
                        onAvoidCrowdsToggle={nav.handleAvoidCrowdsToggle}
                        onAvoidNoiseToggle={nav.handleAvoidNoiseToggle}
                        onNavmeshModeChange={appMode === 'cu' ? nav.handleNavmeshModeChange : undefined}
                        navmeshBaking={nav.navmeshBaking}
                        forceExpandSignal={appMode === 'cu' ? seatForceExpandSignal : 0}
                        initialDraft={seatPanelDraft}
                        onDraftChange={setSeatPanelDraft}
                    />
                )}

                {/* Camera pathfinding costs widget */}
                {!seatArrivalCelebrationVisible && env.cameraPathfindingWidgetOpen && (
                    <CameraPathfindingWidget
                        onClose={() => env.setCameraPathfindingWidgetOpen(false)}
                        cctv1TrafficValue={env.cctv1TrafficValue}
                        onCctv1TrafficChange={env.handleCctv1TrafficChange}
                        cameraCosts={env.cameraCosts}
                        onCameraCostChange={env.handleCameraCostChange}
                        cameraDataCalcActive={env.cameraDataCalcActive}
                        cameraDataCalcBaking={env.cameraDataCalcBaking}
                        onCameraDataCalcToggle={env.handleCameraDataCalcToggle}
                    />
                )}

                {/* Sound cost widget */}
                {!seatArrivalCelebrationVisible && env.soundCostWidgetOpen && (env.soundAreasVisible || env.soundDataCalcActive) && (
                    <SoundCostWidget
                        onClose={() => env.setSoundCostWidgetOpen(false)}
                        soundCosts={env.soundCosts}
                        onSoundCostChange={env.handleSoundCostChange}
                        soundDataCalcActive={env.soundDataCalcActive}
                        soundDataCalcBaking={env.soundDataCalcBaking}
                        onSoundDataCalcToggle={env.handleSoundDataCalcToggle}
                    />
                )}

                {/* OSM city navigation widget */}
                {!seatArrivalCelebrationVisible && nav.osmNavigateOpen && (
                    <OsmNavigateWidget
                        selectedPoiId={nav.osmSelectedPoiId}
                        routeInfo={nav.osmRouteInfo}
                        mapVisible={nav.osmMapVisible}
                        onPoiSelect={nav.handleOsmPoiSelect}
                        onClear={nav.handleOsmClear}
                        onClose={nav.handleOsmNavigateClose}
                        onToggleMap={nav.handleOsmToggleMap}
                    />
                )}

                {/* Interaction boxes overlay — hide mapMarker style when not in bird's eye view */}
                {!seatArrivalCelebrationVisible && <InteractionBoxesOverlay
                    update={stream.sceneLoading ? null : ctrl.uiInteractionBoxes}
                    videoElementId="remote-video"
                    hiddenStyles={[
                        ...(env.currentCamera !== 'bird_eye' ? ['mapMarker'] : []),
                        ...(ctrl.avatarChatOpen ? ['interactivePointer'] : []),
                    ]}
                    autoMoveActive={seatStreamOverlayActive}
                    onMapMarkerTeleport={() => env.setCurrentCamera('first_person')}
                    onAction={(action, payload) => interactionActions.dispatch('overlay', action, payload)}
                />}

                {/* NPC proximity bubble — shows for nearest avatar when in range */}
                {!seatArrivalCelebrationVisible && !ctrl.avatarChatOpen && !stream.sceneLoading && ctrl.nearestNpc && (
                    <NpcBubbleOverlay
                        npc={ctrl.nearestNpc}
                        autoMoveActive={seatStreamOverlayActive}
                        onAction={(action, payload) => interactionActions.dispatch('overlay', action, payload)}
                    />
                )}

                {/* Avatar chat overlay */}
                {!seatArrivalCelebrationVisible && ctrl.avatarChatOpen && ctrl.avatarChatConfig && (
                    <AvatarChatOverlay
                        config={ctrl.avatarChatConfig}
                        onClose={() => {
                            ctrl.setAvatarChatOpen(false);
                            setChatOpenSource(null);
                        }}
                        onBack={chatOpenSource === 'search' ? () => {
                            ctrl.setAvatarChatOpen(false);
                            setChatOpenSource(null);
                        } : undefined}
                        onSend={(text) => {
                            if ((window as any).sendCustomMessage) {
                                (window as any).sendCustomMessage('ai.agent.request', {
                                    text,
                                    avatarId: ctrl.avatarChatConfig!.avatarId,
                                });
                            }
                        }}
                        onQuickAction={(actionId) => {
                            const action = ctrl.avatarChatConfig!.quickActions?.find(a => a.id === actionId);
                            if ((window as any).sendCustomMessage) {
                                (window as any).sendCustomMessage('ai.agent.request', {
                                    text: action?.label ?? actionId,
                                    avatarId: ctrl.avatarChatConfig!.avatarId,
                                    quickActionId: actionId,
                                });
                            }
                        }}
                        messages={conversation.getMessages(ctrl.avatarChatConfig.avatarId)}
                        onUserMessage={(msg) => conversation.addMessage(ctrl.avatarChatConfig!.avatarId, msg)}
                        typing={avatarAgentTyping}
                        hideBackdrop={chatOpenSource === 'search'}
                        showCharacterBackground={chatOpenSource === 'npc'}
                    />
                )}

                {/* Video player overlay */}
                {!seatArrivalCelebrationVisible && ctrl.videoPlayerOpen && ctrl.videoPlayerConfig && (
                    <VideoPlayerOverlay
                        config={ctrl.videoPlayerConfig}
                        onClose={ctrl.handleVideoClose}
                        onComplete={ctrl.handleVideoComplete}
                    />
                )}

                {/* Trigger zone notification toast */}
                {!seatArrivalCelebrationVisible && ctrl.triggerZoneNotification && (
                    <TriggerZoneToast
                        message={ctrl.triggerZoneNotification.message}
                        zoneType={ctrl.triggerZoneNotification.zoneType}
                        onDismiss={() => ctrl.setTriggerZoneNotification(null)}
                    />
                )}

                {/* Scene loading overlay */}
                {!seatArrivalCelebrationVisible && stream.sceneLoading && (
                    <SceneLoadingOverlay
                        message={stream.loadingPhase.message}
                        phase={stream.loadingPhase.phase}
                        onRerequestStatus={stream.handleRerequestSceneStatus}
                    />
                )}

                {/* Dev-mode: full controls hamburger (top-left) + dev widgets */}
                {!seatArrivalCelebrationVisible && !onboardingVisible && appMode === 'dev' && !ctrl.avatarChatOpen && (
                    <>
                        <UIControls
                            isViewer={isViewer}
                            currentCamera={env.currentCamera}
                            onCameraChange={handleCameraChangeForUi}
                            currentPhysics={env.currentPhysics}
                            onPhysicsChange={env.handlePhysicsChange}
                            isVisible={stream.streamReady}
                            showWeather={env.showWeather}
                            onWeatherToggle={env.handleWeatherToggle}
                            fogIntensity={env.fogIntensity}
                            onFogIntensityChange={env.handleFogIntensityChange}
                            onSpeedChange={env.handleSpeedChange}
                            showEnvironmentalLight={env.showEnvironmentalLight}
                            onEnvironmentalLightToggle={env.handleEnvironmentalLightToggle}
                            markerPlacementEnabled={ctrl.markerPlacementEnabled}
                            onMarkerPlacementToggle={ctrl.handleMarkerPlacementToggle}
                            incidentPlacementEnabled={ctrl.incidentPlacementEnabled}
                            onIncidentPlacementToggle={ctrl.handleIncidentPlacementToggle}
                            poiMarkersVisible={ctrl.poiMarkersVisible}
                            onPoiMarkersToggle={ctrl.handlePoiMarkersToggle}
                            navmeshActive={nav.navmeshActive}
                            onNavmeshToggle={handleNavmeshToggle}
                            pointClickCostsActive={nav.pointClickCostsActive}
                            onPointClickCostsToggle={nav.handlePointClickCostsToggle}
                            routeMeasureEnabled={nav.routeMeasureEnabled}
                            onRouteMeasureToggle={nav.handleRouteMeasureToggle}
                            onCalculateRoutesToExits={nav.handleCalculateRoutesToExits}
                            onOpenRestroomWidget={nav.handleOpenRestroomWidget}
                            onOpenQuietZoneWidget={nav.handleOpenQuietZoneWidget}
                            routeMeasureByRouteId={nav.routeMeasureByRouteId}
                            onRefreshRouteMeasure={nav.handleRefreshRouteMeasure}
                            availableScenes={availableScenes}
                            onSceneSwitch={handleSceneSwitch}
                            fixedCameras={allFixedCameras}
                            placedCameras={env.placedCameras}
                            cameraPlacementEnabled={ctrl.cameraPlacementEnabled}
                            onCameraPlacementToggle={ctrl.handleCameraPlacementToggle}
                            onAddCameraClick={ctrl.handleAddCameraClick}
                            nextClickPlacesCamera={ctrl.nextClickPlacesCamera}
                            onRemovePlacedCamera={env.handleRemovePlacedCamera}
                            onOpenSeatWidget={() => {
                                setSeatPanelStickyOpen(true);
                                nav.setSeatWidgetOpen(true);
                            }}
                            onOpenOsmNavigateWidget={() => nav.setOsmNavigateOpen(true)}
                            onOpenCameraPathfindingWidget={() => env.setCameraPathfindingWidgetOpen(true)}
                            cameraDataHeatmapActive={env.cameraDataHeatmapActive}
                            onCameraDataHeatmapToggle={env.handleCameraDataHeatmapToggle}
                            cameraDataTrackerActive={env.cameraDataTrackerActive}
                            onCameraDataTrackerToggle={env.handleCameraDataTrackerToggle}
                            cameraDataStats={env.cameraDataStats}
                            controlMode={ctrl.controlMode}
                            onControlModeChange={ctrl.handleControlModeChange}
                            navigationSpots={nav.navigationSpots}
                            activeSpotRouteId={nav.activeSpotRouteId}
                            onSpotNavigate={nav.handleSpotNavigate}
                            movingToSpotId={nav.movingToSpotId}
                            onSpotMoveStart={nav.handleSpotMoveStart}
                            onSpotMoveStop={nav.handleSpotMoveStop}
                            navmeshMode={nav.navmeshMode}
                            navmeshBaking={nav.navmeshBaking}
                            onNavmeshModeChange={nav.handleNavmeshModeChange}
                            peopleVisible={ctrl.peopleVisible}
                            onPeopleToggle={ctrl.handlePeopleToggle}
                            lightCullingEnabled={ctrl.lightCullingEnabled}
                            onLightCullingToggle={ctrl.handleLightCullingToggle}
                            tileCullingEnabled={ctrl.tileCullingEnabled}
                            onTileCullingToggle={ctrl.handleTileCullingToggle}
                            stadiumLodLight={ctrl.stadiumLodLight}
                            onStadiumLodToggle={ctrl.handleStadiumLodToggle}
                            activeFixedCamera={env.activeFixedCamera}
                            onFixedCameraChange={handleFixedCameraChange}
                            cameraAreaCubesVisible={env.cameraAreaCubesVisible}
                            onCameraAreaCubesToggle={env.handleCameraAreaCubesToggle}
                            npcTestActive={ctrl.npcTestActive}
                            onNpcTestToggle={ctrl.handleNpcTestToggle}
                            maintenanceBotsActive={ctrl.maintenanceBotsActive}
                            onMaintenanceBotsToggle={ctrl.handleMaintenanceBotsToggle}
                            cameraDepthStatus={env.cameraDepthStatus}
                            cameraDepthPointCount={env.cameraDepthPointCount}
                            cameraDepthObstacleCount={env.cameraDepthObstacleCount}
                            cameraDepthPointsVisible={env.cameraDepthPointsVisible}
                            cameraDepthAreasVisible={env.cameraDepthAreasVisible}
                            onCameraDepthCapture={env.handleCameraDepthCapture}
                            onCameraDepthDetectObstacles={env.handleCameraDepthDetectObstacles}
                            onCameraDepthClear={env.handleCameraDepthClear}
                            onCameraDepthTogglePoints={env.handleCameraDepthTogglePoints}
                            onCameraDepthToggleAreas={env.handleCameraDepthToggleAreas}
                            cameraDataCalcActive={env.cameraDataCalcActive}
                            cameraDataCalcBaking={env.cameraDataCalcBaking}
                            onCameraDataCalcToggle={env.handleCameraDataCalcToggle}
                            cameraCosts={env.cameraCosts}
                            onCameraCostChange={env.handleCameraCostChange}
                            onSeatNavigate={nav.handleSeatNavigate}
                            activeSeatRouteId={nav.activeSeatRouteId}
                            movingToSeatId={nav.movingToSeatId}
                            onSeatMoveStart={nav.handleSeatMoveStart}
                            onSeatMoveStop={nav.handleSeatMoveStop}
                            seatingLayout={nav.seatingLayout}
                            availableSeatingLayouts={nav.availableSeatingLayouts}
                            onSeatingLayoutChange={nav.handleSeatingLayoutChange}
                            soundAreasVisible={env.soundAreasVisible}
                            onSoundAreasToggle={env.handleSoundAreasToggle}
                            soundDataCalcActive={env.soundDataCalcActive}
                            soundDataCalcBaking={env.soundDataCalcBaking}
                            onSoundDataCalcToggle={env.handleSoundDataCalcToggle}
                            soundCosts={env.soundCosts}
                            onSoundCostChange={env.handleSoundCostChange}
                            onOpenSoundCostWidget={() => env.setSoundCostWidgetOpen(true)}
                            onPlayVideo={ctrl.handlePlayVideo}
                            viewportCaptureStatus={viewportCaptureStatus}
                            invertTouchLook={invertTouchLook}
                            onInvertTouchLookToggle={handleInvertTouchLookToggle}
                            usdEditMode={ctrl.usdEditMode}
                            onUsdEditToggle={ctrl.handleUsdEditToggle}
                        />

                        <JoystickWidget isVisible={stream.streamReady && ctrl.controlMode === 'joystick'} position="left" onJoystickChange={joystick.handleJoystickChange} />
                        <JoystickWidget isVisible={stream.streamReady && ctrl.controlMode === 'joystick'} position="right" onJoystickChange={joystick.handleLookJoystickChange} />

                        <WeatherWidget isVisible={stream.streamReady && env.showWeather} onWeatherChange={env.handleWeatherChange} />

                        <EnvironmentalLightWidget
                            isVisible={stream.streamReady && env.showEnvironmentalLight}
                            timeOfDay={env.timeOfDay}
                            onTimeOfDayChange={env.handleTimeOfDayChange}
                            dayOfYear={env.dayOfYear}
                            onDayOfYearChange={env.handleDayOfYearChange}
                            cloudCoverage={env.cloudCoverage}
                            onCloudCoverageChange={env.handleCloudCoverageChange}
                            cumulusEnabled={env.cumulusEnabled}
                            onCumulusToggle={env.handleCumulusToggle}
                            weatherPreset={env.weatherPreset}
                            onWeatherPresetChange={env.handleWeatherPresetChange}
                            onClose={() => env.handleEnvironmentalLightToggle()}
                        />

                        {ctrl.usdEditMode && (
                            <UsdEditPanel
                                subMode={ctrl.usdEditSubMode}
                                phase={ctrl.usdEditPhase}
                                onSubModeChange={ctrl.handleUsdEditSubModeChange}
                                meshPath={ctrl.editingMeshPath}
                                vertexCount={ctrl.editingVertexCount}
                                selectedVertex={ctrl.selectedVertexInfo}
                                transformInfo={ctrl.transformInfo}
                                saveStatus={ctrl.usdEditSaveStatus}
                                onVertexNudge={ctrl.handleVertexEditNudge}
                                onTranslateNudge={ctrl.handleTransformNudgeTranslate}
                                onRotateNudge={ctrl.handleTransformNudgeRotate}
                                onSelectVertexClick={ctrl.handleSelectVertexClick}
                                nextClickSelectsVertex={ctrl.nextClickSelectsVertex}
                                vertexDragEnabled={ctrl.vertexDragEnabled}
                                onVertexDragToggle={() => ctrl.setVertexDragEnabled(v => !v)}
                                onSelectPrimClick={ctrl.handleSelectPrimClick}
                                nextClickSelectsPrim={ctrl.nextClickSelectsPrim}
                                onSave={ctrl.handleUsdEditSave}
                                onResetSession={ctrl.handleUsdEditResetSession}
                                onHardReset={ctrl.handleUsdEditHardReset}
                                onExit={ctrl.handleUsdEditToggle}
                                sublayerList={ctrl.sublayerList}
                                selectedSublayer={ctrl.selectedSublayer}
                                onSelectedSublayerChange={ctrl.setSelectedSublayer}
                                markerName={ctrl.markerName}
                                onMarkerNameChange={ctrl.setMarkerName}
                                showMarkers={ctrl.showMarkers}
                                onShowMarkersToggle={ctrl.handleShowMarkersToggle}
                                markerPlacementArmed={ctrl.markerPlacementArmed}
                                onArmMarkerPlacement={ctrl.handleArmMarkerPlacement}
                                selectedMarkerInfo={ctrl.selectedMarkerInfo}
                                onMarkerNudgeTranslate={ctrl.handleMarkerNudgeTranslate}
                                editOriginalLayer={ctrl.editOriginalLayer}
                                onEditOriginalLayerChange={ctrl.setEditOriginalLayer}
                                onRemoveMarker={ctrl.handleRemoveMarker}
                            />
                        )}
                    </>
                )}

                {/* Avatar chat open: replace menu controls with single close button (hidden when opened from search — back arrow handles that) */}
                {!seatArrivalCelebrationVisible && ctrl.avatarChatOpen && stream.streamReady && chatOpenSource !== 'search' && (
                    <button
                        type="button"
                        className="cu-controls-menu-x"
                        onClick={() => {
                            ctrl.setAvatarChatOpen(false);
                            setChatOpenSource(null);
                        }}
                        aria-label={t('streaming.closeChat')}
                        title={t('streaming.closeChat')}
                        style={{
                            position: 'fixed',
                            top: 40,
                            right: 28,
                            zIndex: 2010,
                        }}
                    >
                        <span className="cu-controls-menu-x-char" aria-hidden="true">×</span>
                    </button>
                )}

                {/* Stream renderer */}
                <AppStream
                    key={stream.appStreamKey}
                    isViewer={isViewer}
                    sessionId={StreamConfig.source === 'local' ? '' : props.sessionId}
                    backendUrl={StreamConfig.source === 'local' ? '' : props.backendUrl}
                    signalingserver={StreamConfig.source === 'local' ? StreamConfig.local.server : props.signalingserver}
                    signalingport={StreamConfig.source === 'local' ? StreamConfig.local.signalingPort : props.signalingport}
                    mediaserver={StreamConfig.source === 'local' ? StreamConfig.local.server : props.mediaserver}
                    mediaport={StreamConfig.source === 'local' ? (StreamConfig.local.mediaPort || 0) : props.mediaport}
                    accessToken={props.accessToken}
                    onStarted={stream.handleStreamStarted}
                    style={{ width: '100%', height: '100%', padding: 0, margin: 0 }}
                    onLoggedIn={(userId) => console.log(`User logged in: ${userId}`)}
                    handleCustomEvent={combinedHandleCustomEvent}
                    onStreamFailed={stream.handleStreamFailed}
                    nextClickPlacesMarker={ctrl.nextClickPlacesMarker}
                    nextClickPlacesIncident={ctrl.nextClickPlacesIncident}
                    nextClickPlacesCamera={ctrl.nextClickPlacesCamera}
                    osmNavigateActive={nav.osmNavigateOpen && !!nav.osmSelectedPoiId}
                    isBirdEye={env.currentCamera === 'bird_eye'}
                    incidentSizePreset={ctrl.incidentSizePreset}
                    incidentShape={ctrl.incidentShape}
                    onMarkerClickConsumed={ctrl.handleMarkerClickConsumed}
                    onIncidentClickConsumed={ctrl.handleIncidentClickConsumed}
                    onCameraClickConsumed={ctrl.handleCameraClickConsumed}
                    pointClickEnabled={ctrl.controlMode === 'pointClick'}
                    activeFixedCamera={env.activeFixedCamera}
                    onLoadingStatus={stream.setLoadingText}
                    seatNavigationOverlay={
                        seatStreamOverlayActive
                            ? {
                                  isMoving: !!nav.movingToSeatId,
                                  seatLabel: nav.activeSeatRouteId!,
                                  onPlay: nav.handleSeatMoveStart,
                                  onStop: nav.handleSeatMoveStop,
                                  onDismiss: nav.handleSeatRouteDismiss,
                                  routeMeasure: nav.routeMeasureByRouteId['seat_nav'],
                                  routeMeasureEnabled: nav.routeMeasureEnabled,
                              }
                            : null
                    }
                    seatArrivalCelebrationVisible={seatArrivalCelebrationVisible}
                    seatArrivalLabel={seatArrivalLabel}
                    onArrivalDismiss={dismissArrivalCelebration}
                    invertTouchLook={invertTouchLook}
                    usdEditIntent={
                        ctrl.usdEditMode
                            ? ctrl.usdEditSubMode === 'vertices'
                                ? (ctrl.usdEditPhase === 'selectMesh' || ctrl.nextClickSelectsVertex) ? 'vertexEdit' : null
                                : ctrl.usdEditSubMode === 'markers'
                                    ? 'usdEditMarker'
                                    : (ctrl.usdEditPhase === 'selectPrim' || ctrl.nextClickSelectsPrim) ? 'usdEditTransform' : null
                            : null
                    }
                    vertexDragActive={ctrl.vertexDragEnabled && ctrl.selectedVertexInfo !== null}
                />

                {/* CU-mode: top-right — tai istuinreitin kortissa (portal #stream-seat-nav-cu-controls-root) */}
                {!seatArrivalCelebrationVisible && !onboardingVisible && appMode === 'cu' && (!ctrl.avatarChatOpen || chatOpenSource === 'search') && (
                    seatStreamOverlayActive && seatRouteCuPortalEl
                        ? createPortal(renderCuControls(true), seatRouteCuPortalEl)
                        : !seatStreamOverlayActive
                          ? renderCuControls(false)
                          : null
                )}

                {!seatArrivalCelebrationVisible && stream.streamReady ? viewTransitionCtrl.overlay : null}

                {onboardingVisible && stream.streamReady && !stream.sceneLoading && (
                    <OnboardingOverlay onDone={handleOnboardingDone} />
                )}
            </div>

            {isViewer && stream.streamReady && (
                <div className="viewer-badge">{t('streaming.viewOnly')}</div>
            )}
        </div>
    );
};

export default StreamOnlyWindow;
