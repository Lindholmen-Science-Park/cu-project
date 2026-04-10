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

import AppStream from './AppStream';
import './DarkMode.css';
import { AppProps } from './connection/Window';
import StreamConfig from '../../config/stream.config.json';
import type { CameraType } from './types';
import type { WeatherOption, SeasonOption } from '../cu/types';
import { DEFAULT_TIME_OF_DAY_MINUTES } from '../cu/constants';

import { FIXED_CAMERAS, sendMessage } from './messaging';
import { registerViewTransitionBegin, useViewTransitionController, beginViewTransition } from './viewTransition';
import LoadingOverlay from './components/LoadingOverlay';
import PlacementButtons from './components/PlacementButtons';

import { useStreamConnection } from './hooks/useStreamConnection';
import { useCustomEventHandler } from './hooks/useCustomEventHandler';
import { useNavigationHandlers } from './hooks/navigationHandlers';
import { useEnvironmentHandlers } from './hooks/useEnvironmentHandlers';
import { useControlHandlers } from './hooks/useControlHandlers';
import { useJoystickHandlers } from './hooks/useJoystickHandlers';
import { useInteractionActions } from './hooks/useInteractionActions';
import { useConversationStore } from './hooks/useConversationStore';
import type { AvatarChatConfig } from './overlays/avatarChat/AvatarChatOverlay';
import type { AvatarChatMessage } from './overlays/avatarChat/AvatarChatOverlay';
import { useAppMode } from '../../context/AppModeContext';

import SharedWidgetLayer from './SharedWidgetLayer';
import SharedOverlayLayer from './SharedOverlayLayer';
import DevViewLayer from './DevViewLayer';
import CuViewLayer from './CuViewLayer';

const WELCOME_AVATAR_CHAT_BASE = {
    avatarId: 'red' as const,
    avatarName: 'Red',
    avatarImage: 'red_image.png',
    primPath: '/World/Red',
    chatBackgroundImage: 'red.svg',
};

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

    useEffect(() => {
        interactionActions.register('videobook.open', (_interactableId: string, payload: any) => {
            const iconId = String(payload.iconId || '');
            if (!iconId) return;
            ctrl.setVideobookIconId(iconId);
            ctrl.setVideobookOpen(true);
        });
        return () => { interactionActions.unregister('videobook.open'); };
    }, [interactionActions, ctrl.setVideobookIconId, ctrl.setVideobookOpen]);

    // ── Avatar agent chat — per-avatar conversation store ──
    const conversation = useConversationStore();
    const [avatarAgentTyping, setAvatarAgentTyping] = useState(false);
    const avatarAgentHandlerRegistered = useRef(false);
    const [chatOpenSource, setChatOpenSource] = useState<'npc' | 'search' | null>(null);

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

    const [sentFromSearchView, setSentFromSearchView] = useState(false);

    const handleSearchSendToAI = useCallback((text: string) => {
        const avatarId = WELCOME_AVATAR_CHAT_CONFIG.avatarId;
        conversation.addMessage(avatarId, { role: 'user', text });
        setSentFromSearchView(true);
        sendMessage('ai.agent.request', { text, avatarId });
    }, [conversation]);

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

    const [seatArrivalCelebrationVisible, setSeatArrivalCelebrationVisible] = useState(false);
    const seatArrivalCelebrationTimerRef = useRef<number | null>(null);
    const [seatArrivalLabel, setSeatArrivalLabel] = useState<string | null>(null);
    const [seatForceExpandSignal, setSeatForceExpandSignal] = useState(0);
    const [seatPanelStickyOpen, setSeatPanelStickyOpen] = useState(false);
    const [seatPanelDraft, setSeatPanelDraft] = useState<{ section: string; row: string; seat: string }>({ section: '', row: '', seat: '' });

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
        [env, t],
    );

    // ── World-settings state (lifted here so the event handler can sync from Kit) ──
    const [weather, setWeather] = useState<WeatherOption>('sun');
    const [season, setSeason] = useState<SeasonOption>('summer');
    const [timeOfDayMinutes, setTimeOfDayMinutes] = useState(DEFAULT_TIME_OF_DAY_MINUTES);

    const WEATHER_PRESET: Record<WeatherOption, string> = { sun: 'partlyCloudy', rain: 'rainy', fog: 'foggy', snow: 'snowy' };
    const SEASON_DAY: Record<SeasonOption, number> = { summer: 172, spring: 80, autumn: 266, winter: 355 };

    const applyWeather = useCallback((w: WeatherOption) => {
        setWeather(w);
        sendMessage('skyControlRequest', { weatherPreset: WEATHER_PRESET[w] });
    }, []);

    const applySeason = useCallback((s: SeasonOption) => {
        setSeason(s);
        sendMessage('skyControlRequest', { dayOfYear: SEASON_DAY[s] });
    }, []);

    const applyTimeOfDay = useCallback((mins: number) => {
        setTimeOfDayMinutes(mins);
        sendMessage('skyControlRequest', { timeOfDay: mins / 60 });
    }, []);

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
        measureModeRef: ctrl.measureModeRef,
        measurePoint1Ref: ctrl.measurePoint1Ref,
        setMeasureMode: ctrl.setMeasureMode,
        setMeasurePoint1: ctrl.setMeasurePoint1,
        setMeasurePoint2: ctrl.setMeasurePoint2,
        setMeasureResult: ctrl.setMeasureResult,
        setAvailableScenes,
        setNearestNpc: ctrl.setNearestNpc,
        setNearestIcon: ctrl.setNearestIcon,
        // World state sync setters
        setWeather,
        setSeason,
        setTimeOfDayMinutes,
        setCameraHeight: env.setCameraHeight,
        setFogIntensity: env.setFogIntensity,
        setTimeOfDay: env.setTimeOfDay,
        setDayOfYear: env.setDayOfYear,
        setCloudCoverage: env.setCloudCoverage,
        setCumulusEnabled: env.setCumulusEnabled,
        setWeatherPreset: env.setWeatherPreset,
        setCurrentPhysics: env.setCurrentPhysics,
        setMovementSpeed: env.setMovementSpeed,
    });

    const combinedHandleCustomEvent = useMemo(
        () => events.createCombinedHandler(stream.processSceneEvent),
        [events, stream.processSceneEvent],
    );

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

    const retryConnection = useCallback(() => {
        events.clearHandlers();
        stream.retryConnection();
    }, [events, stream]);

    const handleSceneSwitch = useCallback((sceneId: string) => {
        ctrl.setUiInteractionBoxes(null);
        stream.handleSceneSwitch(sceneId);
    }, [ctrl, stream]);

    const allFixedCameras = useMemo(
        () => [...FIXED_CAMERAS, ...env.placedCameras],
        [env.placedCameras],
    );

    const handleFixedCameraChange = useCallback(
        (cameraId: string | null) => env.handleFixedCameraChange(cameraId, ctrl.controlMode),
        [env, ctrl.controlMode],
    );

    const handleNavmeshToggle = useCallback(
        () => nav.handleNavmeshToggle(env.cctv1TrafficValue, env.cameraCosts, env.soundCosts),
        [nav, env.cctv1TrafficValue, env.cameraCosts, env.soundCosts],
    );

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

    useEffect(() => {
        return () => {
            env.cleanupDebounces();
            ctrl.cleanupTimers();
            if (seatArrivalCelebrationTimerRef.current) window.clearTimeout(seatArrivalCelebrationTimerRef.current);
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const showRetry = stream.loadingText.includes('timeout') || stream.loadingText.includes('failed');

    // ── Viewer gate ──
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

    // ── Seat overlay / portal state ──
    const seatStreamOverlayActive =
        !isViewer &&
        stream.streamReady &&
        !!nav.activeSeatRouteId &&
        !nav.activeSeatRouteId.includes(':');

    /** Same video chrome as Find my seat: top card, CU slot, bottom play/pause — while a toilet route is active */
    const restroomStreamOverlayActive =
        !isViewer &&
        stream.streamReady &&
        nav.restroomWidgetOpen &&
        !!nav.activeRestroomRouteId;

    const streamNavOverlayActive = seatStreamOverlayActive || restroomStreamOverlayActive;

    const [seatRouteCuPortalEl, setSeatRouteCuPortalEl] = useState<HTMLElement | null>(null);
    useLayoutEffect(() => {
        if (!streamNavOverlayActive) {
            setSeatRouteCuPortalEl(null);
            return;
        }
        const el = document.getElementById('stream-seat-nav-cu-controls-root');
        setSeatRouteCuPortalEl(el);
    }, [streamNavOverlayActive, stream.streamReady]);

    const seatNavigationOverlayProps = useMemo(() => {
        if (seatStreamOverlayActive) {
            return {
                isMoving: !!nav.movingToSeatId,
                seatLabel: nav.activeSeatRouteId!,
                onPlay: nav.handleSeatMoveStart,
                onStop: nav.handleSeatMoveStop,
                onDismiss: nav.handleSeatRouteDismiss,
                routeMeasure: nav.routeMeasureByRouteId['seat_nav'],
                routeMeasureEnabled: nav.routeMeasureEnabled,
            };
        }
        if (restroomStreamOverlayActive) {
            let displayLabel = t('search.findToilet');
            const aid = nav.activeRestroomRouteId;
            if (aid) {
                for (let i = 0; i < nav.restroomResults.length; i++) {
                    const r = nav.restroomResults[i];
                    const primPath = typeof r.poiRef === 'string' ? r.poiRef : '';
                    const key = (r.poiId || primPath || `poi_${i}`) as string;
                    if (key === aid) {
                        displayLabel = t('search.toiletSection', { n: i + 1 });
                        break;
                    }
                }
            }
            return {
                isMoving: !!nav.movingToRestroomId,
                seatLabel: aid || 'restroom',
                displayLabel,
                onPlay: nav.handleRestroomMoveStart,
                onStop: nav.handleRestroomMoveStop,
                onDismiss: nav.handleRestroomWidgetClose,
                routeMeasure: nav.routeMeasureByRouteId['restroom_nav'],
                routeMeasureEnabled: nav.routeMeasureEnabled,
            };
        }
        return null;
    }, [
        seatStreamOverlayActive,
        restroomStreamOverlayActive,
        t,
        nav.movingToSeatId,
        nav.activeSeatRouteId,
        nav.handleSeatMoveStart,
        nav.handleSeatMoveStop,
        nav.handleSeatRouteDismiss,
        nav.routeMeasureByRouteId,
        nav.routeMeasureEnabled,
        nav.movingToRestroomId,
        nav.activeRestroomRouteId,
        nav.restroomResults,
        nav.handleRestroomMoveStart,
        nav.handleRestroomMoveStop,
        nav.handleRestroomWidgetClose,
    ]);

    const closeSeatPanel = useCallback(() => {
        setSeatPanelStickyOpen(false);
        nav.setSeatWidgetOpen(false);
        setSeatPanelDraft({ section: '', row: '', seat: '' });
    }, [nav.setSeatWidgetOpen]);

    useEffect(() => {
        if (!seatPanelStickyOpen) return;
        if (nav.seatWidgetOpen) return;
        nav.setSeatWidgetOpen(true);
    }, [seatPanelStickyOpen, nav.seatWidgetOpen, nav.setSeatWidgetOpen]);

    useEffect(() => {
        if (!seatArrivalCelebrationVisible) return;
        closeSeatPanel();
    }, [seatArrivalCelebrationVisible, closeSeatPanel]);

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

    // ── Chat overlay callbacks (used by SharedOverlayLayer) ──
    const handleChatClose = useCallback(() => {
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
        });
    }, [ctrl.avatarChatConfig]);

    const handleChatQuickAction = useCallback((actionId: string) => {
        const action = ctrl.avatarChatConfig!.quickActions?.find(a => a.id === actionId);
        sendMessage('ai.agent.request', {
            text: action?.label ?? actionId,
            avatarId: ctrl.avatarChatConfig!.avatarId,
            quickActionId: actionId,
        });
    }, [ctrl.avatarChatConfig]);

    const handleChatUserMessage = useCallback((msg: AvatarChatMessage) => {
        conversation.addMessage(ctrl.avatarChatConfig!.avatarId, msg);
    }, [conversation, ctrl.avatarChatConfig]);

    // ── CU search chip handler ──
    const handleSearchChipNavigate = useCallback((intent: 'seat' | 'restroom' | 'quiet') => {
        if (intent === 'seat') {
            setSeatForceExpandSignal((s) => s + 1);
            setSeatPanelStickyOpen(true);
            nav.setSeatWidgetOpen(true);
        } else if (intent === 'restroom') {
            nav.handleOpenRestroomWidget();
        } else if (intent === 'quiet') {
            nav.handlePreferQuietAreas();
        }
    }, [nav]);

    const handleOpenAssistantChat = useCallback(() => {
        ctrl.setAvatarChatConfig(WELCOME_AVATAR_CHAT_CONFIG);
        ctrl.setAvatarChatOpen(true);
        setChatOpenSource('search');
        setSentFromSearchView(false);
    }, [ctrl.setAvatarChatConfig, ctrl.setAvatarChatOpen, WELCOME_AVATAR_CHAT_CONFIG]);

    return (
        <div style={{ position: 'fixed', top: 0, left: 0, width: '100vw', height: '100vh', padding: 0, margin: 0, overflow: 'hidden' }}>
            {!stream.streamReady && (
                <LoadingOverlay loadingText={stream.loadingText} showRetry={showRetry} onRetry={retryConnection} />
            )}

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
                <SharedWidgetLayer
                    nav={nav}
                    env={env}
                    appMode={appMode}
                    seatArrivalCelebrationVisible={seatArrivalCelebrationVisible}
                    seatPanelStickyOpen={seatPanelStickyOpen}
                    closeSeatPanel={closeSeatPanel}
                    seatStreamOverlayActive={seatStreamOverlayActive}
                    restroomStreamOverlayActive={restroomStreamOverlayActive}
                    seatForceExpandSignal={seatForceExpandSignal}
                    seatPanelDraft={seatPanelDraft}
                    onSeatPanelDraftChange={setSeatPanelDraft}
                />

                <SharedOverlayLayer
                    ctrl={ctrl}
                    env={env}
                    stream={stream}
                    interactionActions={interactionActions}
                    conversation={conversation}
                    chatOpenSource={chatOpenSource}
                    onChatClose={handleChatClose}
                    onChatBack={handleChatBack}
                    onChatSend={handleChatSend}
                    onChatQuickAction={handleChatQuickAction}
                    onChatUserMessage={handleChatUserMessage}
                    avatarAgentTyping={avatarAgentTyping}
                    seatStreamOverlayActive={seatStreamOverlayActive || restroomStreamOverlayActive}
                    seatArrivalCelebrationVisible={seatArrivalCelebrationVisible}
                    viewTransitionOverlay={!seatArrivalCelebrationVisible && stream.streamReady ? viewTransitionCtrl.overlay : null}
                />

                {!seatArrivalCelebrationVisible && !onboardingVisible && appMode === 'dev' && !ctrl.avatarChatOpen && (
                    <DevViewLayer
                        isViewer={isViewer}
                        streamReady={stream.streamReady}
                        nav={nav}
                        env={env}
                        ctrl={ctrl}
                        joystick={joystick}
                        handleCameraChangeForUi={handleCameraChangeForUi}
                        handleNavmeshToggle={handleNavmeshToggle}
                        handleFixedCameraChange={handleFixedCameraChange}
                        handleSceneSwitch={handleSceneSwitch}
                        allFixedCameras={allFixedCameras}
                        availableScenes={availableScenes}
                        viewportCaptureStatus={viewportCaptureStatus}
                        invertTouchLook={invertTouchLook}
                        onInvertTouchLookToggle={handleInvertTouchLookToggle}
                        onOpenSeatWidget={() => {
                            setSeatPanelStickyOpen(true);
                            nav.setSeatWidgetOpen(true);
                        }}
                    />
                )}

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
                    seatNavigationOverlay={seatNavigationOverlayProps}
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

                {appMode === 'cu' && (
                    <CuViewLayer
                        isViewer={isViewer}
                        streamReady={stream.streamReady}
                        onboardingVisible={onboardingVisible}
                        onOnboardingDone={handleOnboardingDone}
                        seatArrivalCelebrationVisible={seatArrivalCelebrationVisible}
                        seatStreamOverlayActive={streamNavOverlayActive}
                        seatRouteCuPortalEl={seatRouteCuPortalEl}
                        chatOpenSource={chatOpenSource}
                        avatarAgentTyping={avatarAgentTyping}
                        ctrl={ctrl}
                        conversation={conversation}
                        welcomeAvatarChatConfig={WELCOME_AVATAR_CHAT_CONFIG}
                        onSearchChipNavigate={handleSearchChipNavigate}
                        onOpenAssistantChat={handleOpenAssistantChat}
                        onSendToAI={handleSearchSendToAI}
                        lastAIResponseText={lastAIResponse?.text}
                        lastAIResponseIsError={lastAIResponse?.isError}
                        sceneLoading={stream.sceneLoading}
                        nav={nav}
                        env={{
                            cameraHeight: env.cameraHeight,
                            handleCameraHeightChange: env.handleCameraHeightChange,
                        }}
                        weather={weather}
                        onWeatherChange={applyWeather}
                        season={season}
                        onSeasonChange={applySeason}
                        timeOfDayMinutes={timeOfDayMinutes}
                        onTimeOfDayChange={applyTimeOfDay}
                    />
                )}
            </div>

            {isViewer && stream.streamReady && (
                <div className="viewer-badge">{t('streaming.viewOnly')}</div>
            )}
        </div>
    );
};

export default StreamOnlyWindow;
