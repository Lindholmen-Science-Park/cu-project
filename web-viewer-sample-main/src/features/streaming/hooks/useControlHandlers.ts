import { useState, useCallback, useRef } from 'react';
import { sendMessage } from '../streamConstants';
import { ControlMode } from '../../ui/UIControls';
import { UiInteractionBoxesUpdate } from '../../ui/interactionBoxes/InteractionBoxesOverlay';
import { AvatarChatConfig } from '../../ui/avatarChat/AvatarChatOverlay';
import { VideoConfig } from '../../ui/videoPlayer/VideoPlayerOverlay';

export function useControlHandlers() {
    const [controlMode, setControlMode] = useState<ControlMode>('pointClick');
    const [markerPlacementEnabled, setMarkerPlacementEnabled] = useState(false);
    const [nextClickPlacesMarker, setNextClickPlacesMarker] = useState(false);
    const [incidentPlacementEnabled, setIncidentPlacementEnabled] = useState(false);
    const [nextClickPlacesIncident, setNextClickPlacesIncident] = useState(false);
    const [incidentSizePreset, setIncidentSizePreset] = useState<'1x1' | '2x2' | '2x1'>('1x1');
    const [incidentShape, setIncidentShape] = useState<'cube' | 'cone' | 'torus'>('cube');
    const [poiMarkersVisible, setPoiMarkersVisible] = useState(false);
    const [peopleVisible, setPeopleVisible] = useState(false);
    const [npcTestActive, setNpcTestActive] = useState(false);
    const [maintenanceBotsActive, setMaintenanceBotsActive] = useState(false);
    const [lightCullingEnabled, setLightCullingEnabled] = useState(false);
    const [tileCullingEnabled, setTileCullingEnabled] = useState(false);
    const [stadiumLodLight, setStadiumLodLight] = useState(false);
    const [uiInteractionBoxes, setUiInteractionBoxes] = useState<UiInteractionBoxesUpdate | null>(null);
    const [triggerZoneNotification, setTriggerZoneNotification] = useState<{ message: string; zoneType: string } | null>(null);
    const triggerZoneTimerRef = useRef<number | null>(null);
    const [avatarChatOpen, setAvatarChatOpen] = useState(false);
    const [avatarChatConfig, setAvatarChatConfig] = useState<AvatarChatConfig | null>(null);
    const [videoPlayerOpen, setVideoPlayerOpen] = useState(false);
    const [videoPlayerConfig, setVideoPlayerConfig] = useState<VideoConfig | null>(null);
    const [videoList, setVideoList] = useState<VideoConfig[]>([]);
    const [cameraPlacementEnabled, setCameraPlacementEnabled] = useState(false);
    const [nextClickPlacesCamera, setNextClickPlacesCamera] = useState(false);

    const handleControlModeChange = useCallback((mode: ControlMode) => {
        if (mode === controlMode) return;
        const prevMode = controlMode;
        setControlMode(mode);

        if (prevMode === 'joystick') {
            try { sendMessage('joystickInput', { forward: 0, right: 0 }); } catch {}
            try { sendMessage('lookInput', { yaw: 0, pitch: 0 }); } catch {}
        }
        if (prevMode === 'pointClick' && mode !== 'pointClick') {
            try { sendMessage('navmeshRouteStop', { routeId: 'player' }); } catch {}
        }

        if (mode === 'pointClick') {
            try { sendMessage('navigationStateSet', { movementMode: 'pointClick', navigationEnabled: true, drawPath: false, autoMove: true, routeId: 'player' }); } catch {}
        } else if (mode === 'wasd') {
            try { sendMessage('navigationStateSet', { movementMode: 'wasd', navigationEnabled: true, drawPath: false, autoMove: false, routeId: 'player' }); } catch {}
        } else if (mode === 'joystick') {
            try { sendMessage('navigationStateSet', { movementMode: 'mobileJoystick', navigationEnabled: true, drawPath: false, autoMove: false, routeId: 'player' }); } catch {}
        }
        console.log(`Control mode: ${prevMode} -> ${mode}`);
    }, [controlMode]);

    const handleMarkerPlacementToggle = useCallback(() => {
        const newState = !markerPlacementEnabled;
        setMarkerPlacementEnabled(newState);
        if (!newState) setNextClickPlacesMarker(false);
        sendMessage('markerPlacementToggle', { enabled: newState });
    }, [markerPlacementEnabled]);

    const handleIncidentPlacementToggle = useCallback(() => {
        const newState = !incidentPlacementEnabled;
        setIncidentPlacementEnabled(newState);
        if (!newState) setNextClickPlacesIncident(false);
        sendMessage('incidentPlacementToggle', { enabled: newState });
    }, [incidentPlacementEnabled]);

    const handleAddMarkerClick = useCallback(() => { setNextClickPlacesMarker(true); }, []);
    const handleMarkerClickConsumed = useCallback(() => { setNextClickPlacesMarker(false); }, []);
    const handleAddIncidentClick = useCallback(() => { setNextClickPlacesIncident(true); }, []);
    const handleIncidentClickConsumed = useCallback(() => { setNextClickPlacesIncident(false); }, []);

    const handlePoiMarkersToggle = useCallback(() => {
        const newState = !poiMarkersVisible;
        setPoiMarkersVisible(newState);
        console.log(`POI markers ${newState ? 'visible' : 'hidden'}`);
        sendMessage('poiMarkersToggle', { enabled: newState });
    }, [poiMarkersVisible]);

    const handlePeopleToggle = useCallback(() => {
        const newState = !peopleVisible;
        setPeopleVisible(newState);
        console.log(`Animated people ${newState ? 'visible' : 'hidden'}`);
        sendMessage('peopleToggle', { enabled: newState });
    }, [peopleVisible]);

    const handleNpcTestToggle = useCallback(() => {
        if (npcTestActive) {
            setNpcTestActive(false);
            sendMessage('npcStopAll', {});
        } else {
            setNpcTestActive(true);
            sendMessage('npcStartAll', {});
        }
    }, [npcTestActive]);

    const handleLightCullingToggle = useCallback(() => {
        const newState = !lightCullingEnabled;
        setLightCullingEnabled(newState);
        sendMessage('lightCullingToggle', { enabled: newState });
    }, [lightCullingEnabled]);

    const handleTileCullingToggle = useCallback(() => {
        const newState = !tileCullingEnabled;
        setTileCullingEnabled(newState);
        sendMessage('tileCullingToggle', { enabled: newState });
    }, [tileCullingEnabled]);

    const handleStadiumLodToggle = useCallback(() => {
        const newLod = stadiumLodLight ? 'full' : 'light';
        setStadiumLodLight(!stadiumLodLight);
        sendMessage('stadiumLodToggle', { lod: newLod });
    }, [stadiumLodLight]);

    const handleMaintenanceBotsToggle = useCallback(() => {
        if (maintenanceBotsActive) {
            setMaintenanceBotsActive(false);
            sendMessage('maintenanceBotDespawn', {});
        } else {
            setMaintenanceBotsActive(true);
            sendMessage('maintenanceBotSpawn', {});
        }
    }, [maintenanceBotsActive]);

    const handleCameraPlacementToggle = useCallback(() => {
        const newState = !cameraPlacementEnabled;
        setCameraPlacementEnabled(newState);
        if (!newState) setNextClickPlacesCamera(false);
        sendMessage('cameraPlacementToggle', { enabled: newState });
    }, [cameraPlacementEnabled]);

    const handleAddCameraClick = useCallback(() => { setNextClickPlacesCamera(true); }, []);
    const handleCameraClickConsumed = useCallback(() => { setNextClickPlacesCamera(false); }, []);

    const handlePlayVideo = useCallback((video?: VideoConfig) => {
        const target = video || videoList[0];
        if (!target) {
            sendMessage('videoListRequest', {});
            return;
        }
        setVideoPlayerConfig(target);
        setVideoPlayerOpen(true);
    }, [videoList]);

    const handleVideoClose = useCallback(() => {
        setVideoPlayerOpen(false);
        setVideoPlayerConfig(null);
    }, []);

    const handleVideoComplete = useCallback((_config: VideoConfig) => {
        setVideoPlayerOpen(false);
        setVideoPlayerConfig(null);
    }, []);

    const cleanupTimers = useCallback(() => {
        if (triggerZoneTimerRef.current) {
            window.clearTimeout(triggerZoneTimerRef.current);
            triggerZoneTimerRef.current = null;
        }
    }, []);

    return {
        // State
        controlMode,
        markerPlacementEnabled, nextClickPlacesMarker,
        incidentPlacementEnabled, nextClickPlacesIncident,
        incidentSizePreset, setIncidentSizePreset,
        incidentShape, setIncidentShape,
        poiMarkersVisible, peopleVisible, setPeopleVisible,
        npcTestActive, setNpcTestActive,
        lightCullingEnabled, setLightCullingEnabled,
        tileCullingEnabled, setTileCullingEnabled,
        stadiumLodLight, setStadiumLodLight,
        maintenanceBotsActive, setMaintenanceBotsActive,
        uiInteractionBoxes, setUiInteractionBoxes,
        triggerZoneNotification, setTriggerZoneNotification,
        triggerZoneTimerRef,
        avatarChatOpen, setAvatarChatOpen,
        avatarChatConfig, setAvatarChatConfig,
        videoPlayerOpen, setVideoPlayerOpen,
        videoPlayerConfig, setVideoPlayerConfig,
        videoList, setVideoList,
        cameraPlacementEnabled, nextClickPlacesCamera,
        // Handlers
        handleControlModeChange,
        handleMarkerPlacementToggle, handleIncidentPlacementToggle,
        handleCameraPlacementToggle,
        handleAddMarkerClick, handleMarkerClickConsumed,
        handleAddIncidentClick, handleIncidentClickConsumed,
        handleAddCameraClick, handleCameraClickConsumed,
        handlePoiMarkersToggle, handlePeopleToggle,
        handleLightCullingToggle,
        handleTileCullingToggle,
        handleStadiumLodToggle,
        handleNpcTestToggle, handleMaintenanceBotsToggle,
        handlePlayVideo, handleVideoClose, handleVideoComplete,
        cleanupTimers,
    };
}
