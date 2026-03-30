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

import React, { useState, useCallback, useEffect, useRef } from 'react';
import { useAppMode } from '../../context/AppModeContext';
import { sendMessage } from '../streaming/streamConstants';
import './UIControls.css';

const LENS_PRESETS = [
    { label: 'Wide', focalLength: 8 },
    { label: 'Normal', focalLength: 24 },
    { label: 'Zoom', focalLength: 50 },
    { label: 'Tele', focalLength: 100 },
] as const;

const ZOOM_STEP = 4;

export type CameraType = 'first_person' | 'bird_eye';
export type PhysicsState = 'disabled' | 'enabled';
export type ControlMode = 'pointClick' | 'wasd' | 'joystick';

/** A single behavior attached to an interaction point. */
export interface InteractionBehavior {
    type: string;
    sound?: string;
    message?: string;
    ui?: Record<string, any>;
    actions?: Record<string, any>;
}

/** An interaction point definition received from Kit via interactionPointsSync. */
export interface InteractionPointDef {
    id: string;
    label?: string;
    category?: string;
    scene?: string;
    position?: {
        type: string;
        primPath?: string;
        coordinates?: number[];
        latitude?: number;
        longitude?: number;
    };
    trigger?: {
        type: string;
        radius?: number;
        radiusMeters?: number;
        xzOnly?: boolean;
        oneShot?: boolean;
        activation?: string;
    };
    behaviors?: InteractionBehavior[];
}

/** A named navigation destination in the scene (derived from Kit data). */
export interface NavigationSpot {
    id: string;
    label: string;
    icon: string;
    primPath: string;
}

export interface UIControlsProps {
    isViewer?: boolean;
    currentCamera: CameraType;
    onCameraChange: (cameraType: CameraType) => void;
    currentPhysics: PhysicsState;
    onPhysicsChange: (physicsState: PhysicsState) => void;
    isVisible: boolean;
    showWeather: boolean;
    onWeatherToggle: () => void;
    fogIntensity: number;
    onFogIntensityChange: (intensity: number) => void;
    onSpeedChange?: (speed: number) => void;
    // Environmental Light Settings
    showEnvironmentalLight: boolean;
    onEnvironmentalLightToggle: () => void;
    // Marker Placement: when on, floating "Add marker" button appears (in StreamOnlyWindow)
    markerPlacementEnabled: boolean;
    onMarkerPlacementToggle: () => void;
    // Incident placement: when on, floating "Add incident" button appears (in StreamOnlyWindow)
    incidentPlacementEnabled?: boolean;
    onIncidentPlacementToggle?: () => void;
    // POI Markers
    poiMarkersVisible: boolean;
    onPoiMarkersToggle: () => void;
    // NavMesh Navigation
    navmeshActive: boolean;
    onNavmeshToggle: () => void;
    // Whether point-and-click navigation is affected by crowd/sound area costs
    pointClickCostsActive?: boolean;
    onPointClickCostsToggle?: () => void;
    // Route measure toggle (show/calculate measure for "move to x" only; shown top-left)
    routeMeasureEnabled?: boolean;
    onRouteMeasureToggle?: () => void;
    // Calculate routes from player to exits (opens widget)
    onCalculateRoutesToExits?: () => void;
    // Open restroom finder widget
    onOpenRestroomWidget?: () => void;
    // Open quiet zone finder widget
    onOpenQuietZoneWidget?: () => void;
    // Refresh current route measure (recalculate for active spot)
    onRefreshRouteMeasure?: () => void;
    // Route measure data — used by floating widgets only (not shown in menu)
    routeMeasureByRouteId?: Record<string, {
        success: boolean;
        error?: string;
        distanceMetersBase: number;
        estimatedTimeSecondsBase: number;
        distanceMetersActual?: number;
        estimatedTimeSecondsActual?: number;
    }>;
    // Scene switching — list for dropdown (id = scene file or id, label = display name)
    availableScenes?: { id: string; label: string }[];
    onSceneSwitch?: (sceneId: string) => void;
    // Camera Data Visualization (independent heatmap + sphere tracker toggles)
    cameraDataHeatmapActive: boolean;
    onCameraDataHeatmapToggle: () => void;
    cameraDataTrackerActive: boolean;
    onCameraDataTrackerToggle: () => void;
    cameraDataStats?: {current: number, unique_last_1m: number, avg_concurrent_1m: number, traffic_level?: string} | null;
    // Unified control mode (pointClick | wasd | joystick)
    controlMode: ControlMode;
    onControlModeChange: (mode: ControlMode) => void;
    // Spot navigation (floating FAB + status; no premade spot buttons in menu)
    navigationSpots: NavigationSpot[];
    activeSpotRouteId: string | null;
    onSpotNavigate?: (spot: NavigationSpot) => void;
    movingToSpotId?: string | null;
    onSpotMoveStart?: (spot: NavigationSpot) => void;
    onSpotMoveStop?: () => void;
    // Opens draggable "Navigate to seat" widget
    onOpenSeatWidget?: () => void;
    // Opens city-scale OSM navigation widget
    onOpenOsmNavigateWidget?: () => void;
    // Opens draggable "Camera pathfinding costs" widget (when Camera Data → Pathfinding is active)
    onOpenCameraPathfindingWidget?: () => void;
    // NavMesh mode (wheelchair / walking)
    navmeshMode?: 'wheelchair' | 'walking';
    navmeshBaking?: boolean;
    onNavmeshModeChange?: (mode: 'wheelchair' | 'walking') => void;
    // Animated People
    peopleVisible: boolean;
    onPeopleToggle: () => void;
    // Light Culling
    lightCullingEnabled: boolean;
    onLightCullingToggle: () => void;
    // Tile Culling
    tileCullingEnabled: boolean;
    onTileCullingToggle: () => void;
    // Stadium LOD
    stadiumLodLight: boolean;
    onStadiumLodToggle: () => void;
    // Fixed (scene) camera view — watch-only, no movement. null = off.
    activeFixedCamera: string | null;
    onFixedCameraChange: (cameraId: string | null) => void;
    // Ordered list for Prev/Next when a scene camera is active
    fixedCameras?: { id: string; label: string }[];
    // Camera area debug cubes
    cameraAreaCubesVisible?: boolean;
    onCameraAreaCubesToggle?: () => void;
    // NPC Test Walk
    npcTestActive: boolean;
    onNpcTestToggle: () => void;
    // Camera data affects navmesh calculations
    cameraDataCalcActive?: boolean;
    cameraDataCalcBaking?: boolean;
    onCameraDataCalcToggle?: () => void;
    cameraCosts?: Record<string, number>;
    onCameraCostChange?: (areaName: string, cost: number) => void;
    // Seat navigation
    onSeatNavigate?: (query: { section: string; row: string; seat: string }) => void;
    activeSeatRouteId?: string | null;
    // Seat auto-move
    movingToSeatId?: string | null;
    onSeatMoveStart?: () => void;
    onSeatMoveStop?: () => void;
    // Seating layout variants
    seatingLayout?: string | null;
    availableSeatingLayouts?: string[];
    onSeatingLayoutChange?: (variant: string) => void;
    // Maintenance Bots
    maintenanceBotsActive?: boolean;
    onMaintenanceBotsToggle?: () => void;
    // Sound areas
    soundAreasVisible?: boolean;
    onSoundAreasToggle?: () => void;
    soundDataCalcActive?: boolean;
    soundDataCalcBaking?: boolean;
    onSoundDataCalcToggle?: () => void;
    soundCosts?: Record<string, number>;
    onSoundCostChange?: (areaName: string, cost: number) => void;
    onOpenSoundCostWidget?: () => void;
    // Video playback
    onPlayVideo?: () => void;
    // Camera Depth Capture
    cameraDepthStatus?: 'idle' | 'capturing' | 'done' | 'detecting' | 'obstacles_done' | 'error';
    cameraDepthPointCount?: number;
    cameraDepthObstacleCount?: number;
    cameraDepthPointsVisible?: boolean;
    cameraDepthAreasVisible?: boolean;
    onCameraDepthCapture?: () => void;
    onCameraDepthDetectObstacles?: () => void;
    onCameraDepthClear?: () => void;
    onCameraDepthTogglePoints?: (visible: boolean) => void;
    onCameraDepthToggleAreas?: (visible: boolean) => void;
    // Camera placement
    placedCameras?: { id: string; label: string }[];
    cameraPlacementEnabled?: boolean;
    onCameraPlacementToggle?: () => void;
    onAddCameraClick?: () => void;
    nextClickPlacesCamera?: boolean;
    onRemovePlacedCamera?: (cameraId: string) => void;
    // Viewport capture
    viewportCaptureStatus?: 'idle' | 'capturing';
    // Invert touch/drag look direction (mobile-natural: swipe right → look left)
    invertTouchLook?: boolean;
    onInvertTouchLookToggle?: () => void;
    // USD editing (vertex + transform)
    usdEditMode?: boolean;
    onUsdEditToggle?: () => void;
}

const DEFAULT_SCENES: { id: string; label: string }[] = [
    { id: 'main_scene.usda', label: 'Main Scene' },
    { id: 'test_scene.usda', label: 'Test Scene' },
    { id: 'test_scene_nav_mesh.usda', label: 'Test Scene Nav Mesh' },
    { id: 'test_scene_camera_data.usda', label: 'Test Scene Camera Data' },
    { id: 'test_scene_interactions.usda', label: 'Test Scene Interactions' },
];

const UIControls: React.FC<UIControlsProps> = ({ 
    isViewer = false,
    currentCamera, 
    onCameraChange,
    currentPhysics,
    isVisible,
    showWeather,
    onWeatherToggle,
    fogIntensity,
    onFogIntensityChange,
    onSpeedChange,
    showEnvironmentalLight,
    onEnvironmentalLightToggle,
    markerPlacementEnabled,
    onMarkerPlacementToggle,
    incidentPlacementEnabled = false,
    onIncidentPlacementToggle,
    poiMarkersVisible,
    onPoiMarkersToggle,
    navmeshActive,
    pointClickCostsActive = false,
    onPointClickCostsToggle,
    routeMeasureEnabled = true,
    onRouteMeasureToggle,
    onCalculateRoutesToExits,
    onOpenRestroomWidget,
    onOpenQuietZoneWidget,
    onRefreshRouteMeasure,
    routeMeasureByRouteId = {},
    availableScenes,
    onSceneSwitch,
    cameraDataHeatmapActive,
    onCameraDataHeatmapToggle,
    cameraDataTrackerActive,
    onCameraDataTrackerToggle,
    cameraDataStats,
    controlMode,
    onControlModeChange,
    navigationSpots,
    activeSpotRouteId,
    movingToSpotId,
    onSpotMoveStart,
    onSpotMoveStop,
    onOpenSeatWidget,
    onOpenOsmNavigateWidget,
    onOpenCameraPathfindingWidget,
    navmeshMode,
    navmeshBaking,
    onNavmeshModeChange,
    peopleVisible,
    onPeopleToggle,
    lightCullingEnabled,
    onLightCullingToggle,
    tileCullingEnabled,
    onTileCullingToggle,
    stadiumLodLight,
    onStadiumLodToggle,
    activeFixedCamera,
    onFixedCameraChange,
    fixedCameras = [],
    cameraAreaCubesVisible = false,
    onCameraAreaCubesToggle,
    npcTestActive,
    onNpcTestToggle,
    cameraDataCalcActive = false,
    cameraDataCalcBaking = false,
    onCameraDataCalcToggle,
    activeSeatRouteId = null,
    movingToSeatId = null,
    onSeatMoveStart,
    onSeatMoveStop,
    seatingLayout = null,
    availableSeatingLayouts = [],
    onSeatingLayoutChange,
    maintenanceBotsActive = false,
    onMaintenanceBotsToggle,
    soundAreasVisible = false,
    onSoundAreasToggle,
    soundDataCalcActive = false,
    soundDataCalcBaking = false,
    onSoundDataCalcToggle,
    onOpenSoundCostWidget,
    cameraDepthStatus = 'idle',
    cameraDepthPointCount = 0,
    cameraDepthObstacleCount = 0,
    cameraDepthPointsVisible = true,
    cameraDepthAreasVisible = true,
    onCameraDepthCapture,
    onCameraDepthDetectObstacles,
    onCameraDepthClear,
    onCameraDepthTogglePoints,
    onCameraDepthToggleAreas,
    onPlayVideo,
    placedCameras = [],
    cameraPlacementEnabled = false,
    onCameraPlacementToggle,
    onRemovePlacedCamera,
    viewportCaptureStatus = 'idle',
    invertTouchLook = false,
    onInvertTouchLookToggle,
    usdEditMode = false,
    onUsdEditToggle,
}) => {
    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const [activeSubmenu, setActiveSubmenu] = useState<string | null>(null);
    const [movementSpeed, setMovementSpeed] = useState(1.0);
    const [isChatOpen, setIsChatOpen] = useState(false);
    const [capturePopupOpen, setCapturePopupOpen] = useState(false);
    const [currentFocalLength, setCurrentFocalLength] = useState(12);
    const { setMode } = useAppMode();
    const scenes = availableScenes?.length ? availableScenes : DEFAULT_SCENES;

    const isPlacedCamera = !!(activeFixedCamera && activeFixedCamera.startsWith('placed_cam_'));
    const prevCameraRef = useRef(activeFixedCamera);
    useEffect(() => {
        if (activeFixedCamera !== prevCameraRef.current) {
            prevCameraRef.current = activeFixedCamera;
            if (activeFixedCamera && activeFixedCamera.startsWith('placed_cam_')) {
                setCurrentFocalLength(12);
            }
        }
    }, [activeFixedCamera]);

    const handleLensChange = useCallback((focalLength: number) => {
        const clamped = Math.max(4, Math.min(200, focalLength));
        setCurrentFocalLength(clamped);
        if (activeFixedCamera) {
            sendMessage('placedCameraLens', { cameraId: activeFixedCamera, focalLength: clamped });
        }
    }, [activeFixedCamera]);

    const doSnapshotCapture = useCallback((filePrefix = 'snapshot') => {
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video || video.readyState < 2) return;
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        ctx.drawImage(video, 0, 0);
        const link = document.createElement('a');
        link.download = `${filePrefix}_${new Date().toISOString().replace(/[:.]/g, '-')}.png`;
        link.href = canvas.toDataURL('image/png');
        link.click();
    }, []);

    const doRenderedCapture = useCallback(() => {
        sendMessage('viewportCaptureRequest', { format: 'jpeg' });
    }, []);

    useEffect(() => {
        if (!capturePopupOpen) return;
        const close = () => setCapturePopupOpen(false);
        const timer = setTimeout(() => document.addEventListener('pointerdown', close, { once: true }), 0);
        return () => { clearTimeout(timer); document.removeEventListener('pointerdown', close); };
    }, [capturePopupOpen]);

    const toggleMenu = () => {
        const next = !isMenuOpen;
        setIsMenuOpen(next);
        if (!next) setActiveSubmenu(null);
    };

    const handleCameraChange = (cameraType: CameraType) => {
        onCameraChange(cameraType);
        setIsMenuOpen(false);
    };

    const handleSpeedChange = (newSpeed: number) => {
        setMovementSpeed(newSpeed);
        if (onSpeedChange) {
            onSpeedChange(newSpeed);
        }
    };

    if (!isVisible || isViewer) {
        return null;
    }

    return (
        <div className="ui-controls">
            {/* Hamburger Menu Button */}
            <button 
                className={`hamburger-menu ${isMenuOpen ? 'open' : ''} ${navmeshActive || cameraDataHeatmapActive || cameraDataTrackerActive || (activeFixedCamera != null && activeFixedCamera !== '') ? 'active' : ''}`}
                onClick={toggleMenu}
                title="Open Controls"
            >
                <span></span>
                <span></span>
                <span></span>
            </button>

            {/* Controls Menu Overlay */}
            {isMenuOpen && (
                <div className="controls-menu-overlay" onClick={() => { setIsMenuOpen(false); setActiveSubmenu(null); }}>
                    <div className="controls-menu" onClick={(e) => e.stopPropagation()}>

                        {/* ── TOP-LEVEL CATEGORY LIST ── */}
                        {!activeSubmenu && (
                            <div className="controls-menu-categories">
                                {[
                                    { id: 'cameras', label: 'Cameras', icon: '📷' },
                                    { id: 'sound', label: 'Sound', icon: '🔊' },
                                    { id: 'navigation', label: 'Navigation', icon: '🗺️' },
                                    { id: 'scene', label: 'Scene', icon: '🏙️' },
                                    { id: 'media', label: 'Media', icon: '🎬' },
                                    { id: 'simulation', label: 'Simulation', icon: '👥' },
                                    { id: 'tools', label: 'Tools', icon: '🛠️' },
                                ].map((cat) => (
                                    <button
                                        key={cat.id}
                                        className="controls-menu-category-btn"
                                        onClick={() => setActiveSubmenu(cat.id)}
                                    >
                                        <span className="controls-category-icon">{cat.icon}</span>
                                        <span className="controls-category-label">{cat.label}</span>
                                        <span className="controls-category-arrow">›</span>
                                    </button>
                                ))}

                                <div className="controls-menu-divider" />
                                <button
                                    className="controls-menu-category-btn controls-mode-switch"
                                    onClick={() => { setIsMenuOpen(false); setActiveSubmenu(null); setMode('cu'); }}
                                >
                                    <span className="controls-category-icon">🎨</span>
                                    <span className="controls-category-label">CU Mode</span>
                                </button>
                            </div>
                        )}

                        {/* ── SUBMENU: CAMERAS ── */}
                        {activeSubmenu === 'cameras' && (
                        <div className="controls-submenu">
                            <button className="controls-submenu-back" onClick={() => setActiveSubmenu(null)}>
                                ‹ Back
                            </button>
                            <h3 className="controls-menu-title">Cameras</h3>

                            <h4 className="controls-subtitle">Camera View</h4>
                            <div className="controls-menu-buttons">
                                <button className={`controls-menu-button ${currentCamera === 'first_person' ? 'active' : ''}`} onClick={() => handleCameraChange('first_person')}>
                                    <div className="controls-button-icon">👤</div><span>First Person</span>
                                </button>
                                <button className={`controls-menu-button ${currentCamera === 'bird_eye' ? 'active' : ''}`} onClick={() => handleCameraChange('bird_eye')}>
                                    <div className="controls-button-icon">🦅</div><span>Bird's Eye</span>
                                </button>
                            </div>

                            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Scene Cameras</h4>
                            <div className="control-mode-toggle">
                                <button className={`control-mode-btn ${!activeFixedCamera || activeFixedCamera === '' ? 'active' : ''}`} onClick={() => { onFixedCameraChange(null); setIsMenuOpen(false); setActiveSubmenu(null); }}>Off</button>
                                <button className={`control-mode-btn ${activeFixedCamera === 'camera_vip_entrance' ? 'active' : ''}`} onClick={() => { onFixedCameraChange('camera_vip_entrance'); setIsMenuOpen(false); setActiveSubmenu(null); }}>VIP Entrance</button>
                                <button className={`control-mode-btn ${activeFixedCamera === 'camera_main_entrance_exit' ? 'active' : ''}`} onClick={() => { onFixedCameraChange('camera_main_entrance_exit'); setIsMenuOpen(false); setActiveSubmenu(null); }}>Main Exit</button>
                                <button className={`control-mode-btn ${activeFixedCamera === 'camera_main_entrance_entry' ? 'active' : ''}`} onClick={() => { onFixedCameraChange('camera_main_entrance_entry'); setIsMenuOpen(false); setActiveSubmenu(null); }}>Main Entry</button>
                            </div>
                            <p className="controls-menu-hint">Watch from a fixed camera. Use Prev / Next bar to cycle.</p>

                            {/* Placed cameras */}
                            {placedCameras.length > 0 && (<>
                                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Placed Cameras</h4>
                                <div className="control-mode-toggle" style={{ flexDirection: 'column', gap: 4 }}>
                                    {placedCameras.map((cam) => (
                                        <div key={cam.id} style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                                            <button
                                                className={`control-mode-btn ${activeFixedCamera === cam.id ? 'active' : ''}`}
                                                style={{ flex: 1 }}
                                                onClick={() => { onFixedCameraChange(activeFixedCamera === cam.id ? null : cam.id); setIsMenuOpen(false); setActiveSubmenu(null); }}
                                            >
                                                {cam.label}
                                            </button>
                                            {onRemovePlacedCamera && (
                                                <button
                                                    className="control-mode-btn"
                                                    style={{ flex: 'none', padding: '4px 8px', fontSize: 12, color: '#ff5555' }}
                                                    onClick={() => { onRemovePlacedCamera(cam.id); }}
                                                    title="Remove camera"
                                                >
                                                    X
                                                </button>
                                            )}
                                        </div>
                                    ))}
                                </div>
                                <p className="controls-menu-hint">Drag to rotate when viewing a placed camera.</p>
                            </>)}

                            {/* Camera placement toggle */}
                            {onCameraPlacementToggle && (
                                <div style={{ marginTop: 10 }}>
                                    <button
                                        className={`controls-menu-button ${cameraPlacementEnabled ? 'active' : ''}`}
                                        onClick={() => { onCameraPlacementToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}
                                    >
                                        <div className="controls-button-icon">{cameraPlacementEnabled ? '📹' : '📷'}</div>
                                        <span>{cameraPlacementEnabled ? 'Disable Camera Placement' : 'Enable Camera Placement'}</span>
                                    </button>
                                </div>
                            )}

                            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Camera Data Visualization</h4>
                            <div className="control-mode-toggle">
                                <button className={`control-mode-btn ${cameraDataHeatmapActive ? 'active' : ''}`} onClick={() => { onCameraDataHeatmapToggle(); }}>Heatmap</button>
                                <button className={`control-mode-btn ${cameraDataTrackerActive ? 'active' : ''}`} onClick={() => { onCameraDataTrackerToggle(); }}>Sphere Tracker</button>
                            </div>

                            {onCameraAreaCubesToggle && (<>
                                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Camera Coverage</h4>
                                <div className="control-mode-toggle">
                                    <button className={`control-mode-btn ${!cameraAreaCubesVisible ? 'active' : ''}`} onClick={() => { if (cameraAreaCubesVisible) onCameraAreaCubesToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>Off</button>
                                    <button className={`control-mode-btn ${cameraAreaCubesVisible ? 'active' : ''}`} onClick={() => { if (!cameraAreaCubesVisible) onCameraAreaCubesToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>Show Areas</button>
                                </div>
                            </>)}

                            {onCameraDataCalcToggle && (<>
                                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Camera Data → Pathfinding</h4>
                                <div className="control-mode-toggle">
                                    <button className={`control-mode-btn ${!cameraDataCalcActive ? 'active' : ''}`} disabled={cameraDataCalcBaking} onClick={() => { if (cameraDataCalcActive) onCameraDataCalcToggle(); }}>Off</button>
                                    <button className={`control-mode-btn ${cameraDataCalcActive ? 'active' : ''}`} disabled={cameraDataCalcBaking} onClick={() => { if (!cameraDataCalcActive) onCameraDataCalcToggle(); }}>Active</button>
                                </div>
                                {cameraDataCalcBaking && <div className="navmesh-baking-indicator">Rebaking NavMesh with camera areas...</div>}
                                {cameraDataCalcActive && onOpenCameraPathfindingWidget != null && (
                                    <button className="controls-menu-button" onClick={() => { onOpenCameraPathfindingWidget(); setIsMenuOpen(false); setActiveSubmenu(null); }} style={{ marginTop: 8 }}>
                                        <div className="controls-button-icon">📊</div><span>Pathfinding costs…</span>
                                    </button>
                                )}
                            </>)}

                        </div>
                        )}

                        {/* ── SUBMENU: SOUND ── */}
                        {activeSubmenu === 'sound' && (
                        <div className="controls-submenu">
                            <button className="controls-submenu-back" onClick={() => setActiveSubmenu(null)}>
                                ‹ Back
                            </button>
                            <h3 className="controls-menu-title">Sound</h3>

                            {onSoundAreasToggle && (<>
                                <h4 className="controls-subtitle">Sound Coverage</h4>
                                <div className="control-mode-toggle">
                                    <button className={`control-mode-btn ${!soundAreasVisible ? 'active' : ''}`} onClick={() => { if (soundAreasVisible) onSoundAreasToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>Off</button>
                                    <button className={`control-mode-btn ${soundAreasVisible ? 'active' : ''}`} onClick={() => { if (!soundAreasVisible) onSoundAreasToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>Show Areas</button>
                                </div>
                            </>)}

                            {onSoundDataCalcToggle && (<>
                                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Sound → Pathfinding</h4>
                                <div className="control-mode-toggle">
                                    <button className={`control-mode-btn ${!soundDataCalcActive ? 'active' : ''}`} disabled={soundDataCalcBaking} onClick={() => { if (soundDataCalcActive) onSoundDataCalcToggle(); }}>Off</button>
                                    <button className={`control-mode-btn ${soundDataCalcActive ? 'active' : ''}`} disabled={soundDataCalcBaking} onClick={() => { if (!soundDataCalcActive) onSoundDataCalcToggle(); }}>Active</button>
                                </div>
                                {soundDataCalcBaking && <div className="navmesh-baking-indicator">Rebaking NavMesh with sound areas...</div>}
                                {(soundDataCalcActive || soundAreasVisible) && onOpenSoundCostWidget != null && (
                                    <button className="controls-menu-button" onClick={() => { onOpenSoundCostWidget(); setIsMenuOpen(false); setActiveSubmenu(null); }} style={{ marginTop: 8 }}>
                                        <div className="controls-button-icon">📊</div><span>Pathfinding costs…</span>
                                    </button>
                                )}
                            </>)}
                        </div>
                        )}

                        {/* ── SUBMENU: NAVIGATION ── */}
                        {activeSubmenu === 'navigation' && (
                        <div className="controls-submenu">
                            <button className="controls-submenu-back" onClick={() => setActiveSubmenu(null)}>‹ Back</button>
                            <h3 className="controls-menu-title">Navigation</h3>

                            <h4 className="controls-subtitle">Accessibility Mode</h4>
                            <div className="navmesh-mode-toggle">
                                <button className={`navmesh-mode-btn ${navmeshMode === 'wheelchair' ? 'active' : ''}`} disabled={navmeshBaking} onClick={() => onNavmeshModeChange?.('wheelchair')}>♿ Wheelchair</button>
                                <button className={`navmesh-mode-btn ${navmeshMode === 'walking' ? 'active' : ''}`} disabled={navmeshBaking} onClick={() => onNavmeshModeChange?.('walking')}>🚶 Walking</button>
                            </div>
                            {navmeshBaking && <div className="navmesh-baking-indicator">Rebaking NavMesh...</div>}

                            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Routes</h4>
                            <div className="controls-menu-buttons">
                                {onRouteMeasureToggle != null && (
                                    <button className={`controls-menu-button ${routeMeasureEnabled ? 'active' : ''}`} onClick={() => { onRouteMeasureToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">{routeMeasureEnabled ? '📏' : '📐'}</div><span>{routeMeasureEnabled ? 'Route measure ON' : 'Route measure OFF'}</span>
                                    </button>
                                )}
                                {onPointClickCostsToggle != null && (
                                    <button className={`controls-menu-button ${pointClickCostsActive ? 'active' : ''}`} onClick={() => { onPointClickCostsToggle(); }}>
                                        <div className="controls-button-icon">{pointClickCostsActive ? '🔀' : '➡️'}</div><span>{pointClickCostsActive ? 'Areas affect player movement ON' : 'Areas affect player movement OFF'}</span>
                                    </button>
                                )}
                                {onCalculateRoutesToExits != null && (
                                    <button className="controls-menu-button" onClick={() => { onCalculateRoutesToExits(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">🚪</div><span>Calculate routes to exits</span>
                                    </button>
                                )}
                                {onOpenRestroomWidget != null && (
                                    <button className="controls-menu-button" onClick={() => { onOpenRestroomWidget(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">🚻</div><span>Find restrooms</span>
                                    </button>
                                )}
                                {onOpenQuietZoneWidget != null && (
                                    <button className="controls-menu-button" onClick={() => { onOpenQuietZoneWidget(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">🧘</div><span>Find quiet zones</span>
                                    </button>
                                )}
                                {onOpenSeatWidget != null && (
                                    <button className="controls-menu-button" onClick={() => { onOpenSeatWidget(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">💺</div><span>Navigate to seat</span>
                                    </button>
                                )}
                                {onOpenOsmNavigateWidget != null && (
                                    <button className="controls-menu-button" onClick={() => { onOpenOsmNavigateWidget(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">🗺️</div><span>City navigate</span>
                                    </button>
                                )}
                            </div>

                            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Control Mode</h4>
                            <div className="control-mode-toggle">
                                <button className={`control-mode-btn ${controlMode === 'pointClick' ? 'active' : ''}`} onClick={() => { onControlModeChange('pointClick'); setIsMenuOpen(false); setActiveSubmenu(null); }}>🖱️ Point & Click</button>
                                <button className={`control-mode-btn ${controlMode === 'wasd' ? 'active' : ''}`} onClick={() => { onControlModeChange('wasd'); setIsMenuOpen(false); setActiveSubmenu(null); }}>⌨️ WASD</button>
                                <button className={`control-mode-btn ${controlMode === 'joystick' ? 'active' : ''}`} onClick={() => { onControlModeChange('joystick'); setIsMenuOpen(false); setActiveSubmenu(null); }}>🕹️ Joystick</button>
                            </div>

                            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Movement Speed</h4>
                            <div className="speed-control">
                                <div className="speed-slider-container">
                                    <input type="range" min="0.1" max="10.0" step="0.1" value={movementSpeed} onChange={(e) => handleSpeedChange(parseFloat(e.target.value))} className="speed-slider" />
                                    <div className="speed-display">
                                        <span className="speed-value">{movementSpeed.toFixed(1)}x</span>
                                        <span className="speed-label">
                                            {movementSpeed < 0.5 ? 'Very Slow' : movementSpeed < 1.0 ? 'Slow' : movementSpeed < 2.0 ? 'Normal' : movementSpeed < 3.0 ? 'Fast' : movementSpeed < 5.0 ? 'Very Fast' : movementSpeed < 7.0 ? 'Extreme' : 'Ludicrous'}
                                        </span>
                                    </div>
                                </div>
                            </div>

                            {onInvertTouchLookToggle && (<>
                                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Touch Look Direction</h4>
                                <div className="control-mode-toggle">
                                    <button className={`control-mode-btn ${!invertTouchLook ? 'active' : ''}`} onClick={() => { if (invertTouchLook) onInvertTouchLookToggle(); }}>Direct</button>
                                    <button className={`control-mode-btn ${invertTouchLook ? 'active' : ''}`} onClick={() => { if (!invertTouchLook) onInvertTouchLookToggle(); }}>Inverted (mobile)</button>
                                </div>
                                <p className="controls-menu-hint">Inverted: swipe right to look left (natural mobile scrolling).</p>
                            </>)}
                        </div>
                        )}

                        {/* ── SUBMENU: SCENE ── */}
                        {activeSubmenu === 'scene' && (
                        <div className="controls-submenu">
                            <button className="controls-submenu-back" onClick={() => setActiveSubmenu(null)}>‹ Back</button>
                            <h3 className="controls-menu-title">Scene</h3>

                            {onSceneSwitch && (
                            <>
                                <h4 className="controls-subtitle">Switch Scene</h4>
                                <select
                                    className="controls-menu-select"
                                    value=""
                                    onChange={(e) => { const id = e.target.value; if (id) { try { onSceneSwitch(id); } catch {} setIsMenuOpen(false); setActiveSubmenu(null); } }}
                                    aria-label="Select scene"
                                >
                                    <option value="">Select scene…</option>
                                    {scenes.map((s) => (<option key={s.id} value={s.id}>{s.label}</option>))}
                                </select>
                            </>
                            )}

                            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Environment</h4>
                            <div className="controls-menu-buttons">
                                <button className={`controls-menu-button weather-button ${showWeather ? 'active' : ''}`} onClick={() => onWeatherToggle()}>
                                    <div className="controls-button-icon">{showWeather ? '🌤️' : '☀️'}</div><span>Weather UI</span>
                                </button>
                                <button className={`controls-menu-button environmental-light-button ${showEnvironmentalLight ? 'active' : ''}`} onClick={() => onEnvironmentalLightToggle()}>
                                    <div className="controls-button-icon">{showEnvironmentalLight ? '🌥️' : '☀️'}</div><span>Dynamic Sky UI</span>
                                </button>
                            </div>
                            <div className="controls-menu-subsection" style={{ marginTop: 6 }}>
                                <h4 className="controls-subtitle fog-title">Fog</h4>
                                <div className="fog-control">
                                    <div className="fog-slider-container">
                                        <input type="range" min="0" max="1" step="0.1" value={fogIntensity} onChange={(e) => onFogIntensityChange(parseFloat(e.target.value))} className="fog-slider" />
                                        <div className="fog-display">
                                            <span className="fog-value">{fogIntensity.toFixed(1)}</span>
                                            <span className="fog-label">{fogIntensity === 0 ? 'Disabled' : fogIntensity < 0.3 ? 'Light' : fogIntensity < 0.6 ? 'Medium' : fogIntensity < 0.8 ? 'Heavy' : 'Dense'}</span>
                                        </div>
                                    </div>
                                </div>
                            </div>

                            {onSeatingLayoutChange && availableSeatingLayouts.length > 1 && (<>
                                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Seating Layout</h4>
                                <div className="navmesh-mode-toggle">
                                    {availableSeatingLayouts.map((variant) => (
                                        <button key={variant} className={`navmesh-mode-btn ${seatingLayout === variant ? 'active' : ''}`} onClick={() => onSeatingLayoutChange(variant)}>{variant.replace(/_/g, ' ')}</button>
                                    ))}
                                </div>
                            </>)}
                        </div>
                        )}

                        {/* ── SUBMENU: MEDIA ── */}
                        {activeSubmenu === 'media' && (
                        <div className="controls-submenu">
                            <button className="controls-submenu-back" onClick={() => setActiveSubmenu(null)}>‹ Back</button>
                            <h3 className="controls-menu-title">Media</h3>

                            <h4 className="controls-subtitle">Video</h4>
                            <div className="controls-menu-buttons">
                                {onPlayVideo && (
                                    <button className="controls-menu-button" onClick={() => { onPlayVideo(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">▶️</div><span>Play Video</span>
                                    </button>
                                )}
                            </div>
                            <p className="controls-menu-hint">Play pre-rendered video content on top of the scene.</p>
                        </div>
                        )}

                        {/* ── SUBMENU: SIMULATION ── */}
                        {activeSubmenu === 'simulation' && (
                        <div className="controls-submenu">
                            <button className="controls-submenu-back" onClick={() => setActiveSubmenu(null)}>‹ Back</button>
                            <h3 className="controls-menu-title">Simulation</h3>

                            <div className="controls-menu-buttons">
                                <button className={`controls-menu-button ${peopleVisible ? 'active' : ''}`} onClick={() => { onPeopleToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">{peopleVisible ? '🚶' : '👥'}</div><span>{peopleVisible ? 'Hide People' : 'Show People'}</span>
                                </button>
                                <button className={`controls-menu-button ${lightCullingEnabled ? 'active' : ''}`} onClick={() => { onLightCullingToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">{lightCullingEnabled ? '💡' : '🔦'}</div><span>{lightCullingEnabled ? 'Disable Light Culling' : 'Enable Light Culling'}</span>
                                </button>
                                <button className={`controls-menu-button ${tileCullingEnabled ? 'active' : ''}`} onClick={() => { onTileCullingToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">{tileCullingEnabled ? '🏙️' : '🏗️'}</div><span>{tileCullingEnabled ? 'Disable Tile Culling' : 'Enable Tile Culling'}</span>
                                </button>
                                <button className={`controls-menu-button ${stadiumLodLight ? 'active' : ''}`} onClick={() => { onStadiumLodToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">{stadiumLodLight ? '🏟️' : '🏠'}</div><span>{stadiumLodLight ? 'Stadium: Full Detail' : 'Stadium: Light LOD'}</span>
                                </button>
                                <button className={`controls-menu-button ${npcTestActive ? 'active' : ''}`} onClick={() => { onNpcTestToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">{npcTestActive ? '⏹️' : '🚶'}</div><span>{npcTestActive ? 'Stop NPC' : 'Start NPC Walk'}</span>
                                </button>
                                {onMaintenanceBotsToggle && (
                                    <button className={`controls-menu-button ${maintenanceBotsActive ? 'active' : ''}`} onClick={() => { onMaintenanceBotsToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">{maintenanceBotsActive ? '⏹️' : '🤖'}</div><span>{maintenanceBotsActive ? 'Remove Bots' : 'Spawn Maintenance Bots'}</span>
                                    </button>
                                )}
                            </div>
                        </div>
                        )}

                        {/* ── SUBMENU: TOOLS ── */}
                        {activeSubmenu === 'tools' && (
                        <div className="controls-submenu">
                            <button className="controls-submenu-back" onClick={() => setActiveSubmenu(null)}>‹ Back</button>
                            <h3 className="controls-menu-title">Tools</h3>

                            <div className="controls-menu-buttons">
                                <button className={`controls-menu-button ${markerPlacementEnabled ? 'active' : ''}`} onClick={() => { onMarkerPlacementToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">{markerPlacementEnabled ? '📍' : '🚫'}</div><span>{markerPlacementEnabled ? 'Disable Markers' : 'Enable Markers'}</span>
                                </button>
                                {onIncidentPlacementToggle && (
                                    <button className={`controls-menu-button ${incidentPlacementEnabled ? 'active' : ''}`} onClick={() => { onIncidentPlacementToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">{incidentPlacementEnabled ? '⚠️' : '🚧'}</div><span>{incidentPlacementEnabled ? 'Disable incidents' : 'Create incident'}</span>
                                    </button>
                                )}
                                <button className={`controls-menu-button ${poiMarkersVisible ? 'active' : ''}`} onClick={() => { onPoiMarkersToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">{poiMarkersVisible ? '🗺️' : '🚫'}</div><span>{poiMarkersVisible ? 'Hide POI Markers' : 'Show POI Markers'}</span>
                                </button>
                                <button className={`controls-menu-button ${isChatOpen ? 'active' : ''}`} onClick={() => { try { window.dispatchEvent(new CustomEvent('toggleChat')); } catch {} setIsChatOpen(prev => !prev); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">💬</div><span>{isChatOpen ? 'Close AI Chat' : 'Open AI Chat'}</span>
                                </button>
                                {onUsdEditToggle && (
                                    <button className={`controls-menu-button ${usdEditMode ? 'active' : ''}`} onClick={() => { onUsdEditToggle(); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                        <div className="controls-button-icon">{usdEditMode ? '🔴' : '🔵'}</div><span>{usdEditMode ? 'Exit USD Edit' : 'USD Editing'}</span>
                                    </button>
                                )}
                            </div>
                            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Viewport Capture</h4>
                            <div className="controls-menu-buttons">
                                <button className="controls-menu-button" onClick={() => { doSnapshotCapture('snapshot'); setIsMenuOpen(false); setActiveSubmenu(null); }}>
                                    <div className="controls-button-icon">📷</div><span>Snapshot</span>
                                </button>
                                <button
                                    className={`controls-menu-button ${viewportCaptureStatus === 'capturing' ? 'active' : ''}`}
                                    disabled={viewportCaptureStatus === 'capturing'}
                                    onClick={() => { doRenderedCapture(); setIsMenuOpen(false); setActiveSubmenu(null); }}
                                >
                                    <div className="controls-button-icon">{viewportCaptureStatus === 'capturing' ? '⏳' : '🎨'}</div>
                                    <span>{viewportCaptureStatus === 'capturing' ? 'Rendering...' : 'Rendered'}</span>
                                </button>
                            </div>
                            <p className="controls-menu-hint">Snapshot: instant stream frame. Rendered: full GPU quality from Kit.</p>

                            {onCameraDepthCapture && (<>
                                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Camera Depth Capture</h4>
                                <div className="controls-menu-buttons">
                                    <button
                                        className={`controls-menu-button ${(cameraDepthStatus === 'done' || cameraDepthStatus === 'obstacles_done') ? 'active' : ''}`}
                                        disabled={cameraDepthStatus === 'capturing' || cameraDepthStatus === 'detecting'}
                                        onClick={() => { onCameraDepthCapture(); }}
                                    >
                                        <div className="controls-button-icon">{cameraDepthStatus === 'capturing' ? '⏳' : '📡'}</div>
                                        <span>{cameraDepthStatus === 'capturing' ? 'Capturing...' : 'Capture Depth'}</span>
                                    </button>
                                    {(cameraDepthStatus === 'done' || cameraDepthStatus === 'detecting' || cameraDepthStatus === 'obstacles_done') && onCameraDepthDetectObstacles && (
                                        <button
                                            className={`controls-menu-button ${cameraDepthStatus === 'obstacles_done' ? 'active' : ''}`}
                                            disabled={cameraDepthStatus === 'detecting'}
                                            onClick={() => { onCameraDepthDetectObstacles(); }}
                                        >
                                            <div className="controls-button-icon">{cameraDepthStatus === 'detecting' ? '⏳' : '🚧'}</div>
                                            <span>{cameraDepthStatus === 'detecting' ? 'Detecting...' : 'Detect Obstacles'}</span>
                                        </button>
                                    )}
                                    {(cameraDepthStatus === 'done' || cameraDepthStatus === 'obstacles_done') && onCameraDepthClear && (
                                        <button className="controls-menu-button" onClick={() => { onCameraDepthClear(); }}>
                                            <div className="controls-button-icon">🗑️</div><span>Clear All</span>
                                        </button>
                                    )}
                                </div>
                                {(cameraDepthStatus === 'done' || cameraDepthStatus === 'obstacles_done') && cameraDepthPointCount > 0 && onCameraDepthTogglePoints && (<>
                                    <h4 className="controls-subtitle" style={{ marginTop: 8 }}>Point Cloud ({cameraDepthPointCount.toLocaleString()} pts)</h4>
                                    <div className="control-mode-toggle">
                                        <button className={`control-mode-btn ${!cameraDepthPointsVisible ? 'active' : ''}`} onClick={() => { if (cameraDepthPointsVisible) onCameraDepthTogglePoints(false); }}>Off</button>
                                        <button className={`control-mode-btn ${cameraDepthPointsVisible ? 'active' : ''}`} onClick={() => { if (!cameraDepthPointsVisible) onCameraDepthTogglePoints(true); }}>Show Points</button>
                                    </div>
                                </>)}
                                {cameraDepthStatus === 'obstacles_done' && cameraDepthObstacleCount > 0 && onCameraDepthToggleAreas && (<>
                                    <h4 className="controls-subtitle" style={{ marginTop: 8 }}>Obstacle Areas ({cameraDepthObstacleCount})</h4>
                                    <div className="control-mode-toggle">
                                        <button className={`control-mode-btn ${!cameraDepthAreasVisible ? 'active' : ''}`} onClick={() => { if (cameraDepthAreasVisible) onCameraDepthToggleAreas(false); }}>Off</button>
                                        <button className={`control-mode-btn ${cameraDepthAreasVisible ? 'active' : ''}`} onClick={() => { if (!cameraDepthAreasVisible) onCameraDepthToggleAreas(true); }}>Show Areas</button>
                                    </div>
                                </>)}
                                {cameraDepthStatus === 'obstacles_done' && cameraDepthObstacleCount === 0 && (
                                    <p className="controls-menu-hint">No obstacles detected</p>
                                )}
                                {cameraDepthStatus === 'error' && (
                                    <p className="controls-menu-hint" style={{ color: '#ff6b6b' }}>Capture failed. Check Kit logs.</p>
                                )}
                            </>)}
                        </div>
                        )}


                    </div>
                </div>
            )}

            {/* Fixed camera bar — when viewing a scene camera: Prev / Next / Back to first person */}
            {activeFixedCamera && activeFixedCamera !== '' && fixedCameras.length > 0 && (
                <div className="fixed-camera-bar">
                    <button
                        type="button"
                        className="fixed-camera-bar-btn"
                        onClick={() => {
                            const idx = fixedCameras.findIndex((c) => c.id === activeFixedCamera);
                            const prevIdx = idx <= 0 ? fixedCameras.length - 1 : idx - 1;
                            onFixedCameraChange(fixedCameras[prevIdx].id);
                        }}
                        title="Previous camera"
                    >
                        ‹ Prev
                    </button>
                    <span className="fixed-camera-bar-label">
                        {fixedCameras.find((c) => c.id === activeFixedCamera)?.label ?? activeFixedCamera}
                    </span>
                    <button
                        type="button"
                        className="fixed-camera-bar-btn"
                        onClick={() => {
                            const idx = fixedCameras.findIndex((c) => c.id === activeFixedCamera);
                            const nextIdx = idx < 0 || idx >= fixedCameras.length - 1 ? 0 : idx + 1;
                            onFixedCameraChange(fixedCameras[nextIdx].id);
                        }}
                        title="Next camera"
                    >
                        Next ›
                    </button>
                    {onCameraAreaCubesToggle && (
                        <button
                            type="button"
                            className={`fixed-camera-bar-btn ${cameraAreaCubesVisible ? 'active' : ''}`}
                            onClick={onCameraAreaCubesToggle}
                            title={cameraAreaCubesVisible ? 'Hide camera coverage areas' : 'Show camera coverage areas'}
                        >
                            {cameraAreaCubesVisible ? 'Hide areas' : 'Show areas'}
                        </button>
                    )}
                    <button
                        type="button"
                        className="fixed-camera-bar-btn fixed-camera-bar-back"
                        onClick={() => onFixedCameraChange(null)}
                        title="Back to first person"
                    >
                        Back to first person
                    </button>
                </div>
            )}

            {/* Lens controls — shown below the camera bar when viewing a placed camera */}
            {isPlacedCamera && (
                <div className="fixed-camera-bar" style={{ top: 'auto', bottom: 60, gap: 6 }}>
                    <button
                        type="button"
                        className="fixed-camera-bar-btn"
                        onClick={() => handleLensChange(currentFocalLength - ZOOM_STEP)}
                        title="Zoom out (wider)"
                        style={{ fontWeight: 700, fontSize: 16, padding: '4px 12px' }}
                    >
                        &minus;
                    </button>
                    {LENS_PRESETS.map((p) => (
                        <button
                            key={p.label}
                            type="button"
                            className={`fixed-camera-bar-btn ${currentFocalLength === p.focalLength ? 'active' : ''}`}
                            onClick={() => handleLensChange(p.focalLength)}
                            title={`${p.focalLength}mm`}
                        >
                            {p.label}
                        </button>
                    ))}
                    <button
                        type="button"
                        className="fixed-camera-bar-btn"
                        onClick={() => handleLensChange(currentFocalLength + ZOOM_STEP)}
                        title="Zoom in (tighter)"
                        style={{ fontWeight: 700, fontSize: 16, padding: '4px 12px' }}
                    >
                        +
                    </button>
                    <span style={{ fontSize: 12, color: 'rgba(255,255,255,0.7)', minWidth: 44, textAlign: 'center' }}>
                        {currentFocalLength}mm
                    </span>
                    <div style={{ width: 1, height: 20, background: 'rgba(255,255,255,0.2)', margin: '0 2px' }} />
                    <div style={{ position: 'relative' }}>
                        <button
                            type="button"
                            className={`fixed-camera-bar-btn ${capturePopupOpen ? 'active' : ''}`}
                            onClick={() => setCapturePopupOpen(prev => !prev)}
                            title="Capture viewport"
                            style={{ padding: '4px 12px' }}
                        >
                            {viewportCaptureStatus === 'capturing' ? '⏳' : '📸'} Capture
                        </button>
                        {capturePopupOpen && (
                            <div
                                onPointerDown={(e) => e.stopPropagation()}
                                style={{
                                    position: 'absolute', bottom: '100%', left: '50%', transform: 'translateX(-50%)',
                                    marginBottom: 8, display: 'flex', gap: 4, padding: 6,
                                    background: 'rgba(0,0,0,0.9)', borderRadius: 10, border: '1px solid rgba(255,255,255,0.2)',
                                    backdropFilter: 'blur(12px)', boxShadow: '0 8px 24px rgba(0,0,0,0.6)', whiteSpace: 'nowrap',
                                }}
                            >
                                <button
                                    type="button"
                                    className="fixed-camera-bar-btn"
                                    style={{ padding: '6px 14px', fontSize: 13 }}
                                    onClick={() => {
                                        const camLabel = placedCameras.find(c => c.id === activeFixedCamera)?.label ?? 'camera';
                                        doSnapshotCapture(`${camLabel}_${currentFocalLength}mm`);
                                        setCapturePopupOpen(false);
                                    }}
                                    title="Instant capture from stream"
                                >
                                    📷 Snapshot
                                </button>
                                <button
                                    type="button"
                                    className="fixed-camera-bar-btn"
                                    style={{ padding: '6px 14px', fontSize: 13 }}
                                    disabled={viewportCaptureStatus === 'capturing'}
                                    onClick={() => { doRenderedCapture(); setCapturePopupOpen(false); }}
                                    title="Full GPU quality from Kit"
                                >
                                    {viewportCaptureStatus === 'capturing' ? '⏳ Rendering...' : '🎨 Rendered'}
                                </button>
                            </div>
                        )}
                    </div>
                    {onRemovePlacedCamera && activeFixedCamera && (
                        <button
                            type="button"
                            className="fixed-camera-bar-btn"
                            onClick={() => { onRemovePlacedCamera(activeFixedCamera); onFixedCameraChange(null); }}
                            title="Remove this camera"
                            style={{ color: '#ff5555', fontWeight: 600, padding: '4px 12px' }}
                        >
                            Remove
                        </button>
                    )}
                </div>
            )}

            {/* Quick Status Indicator */}
            <div className="quick-status">
                <div className="status-item">
                    <span className="status-icon">👤</span>
                    <span className="status-text">{currentCamera === 'first_person' ? '1st Person' : 'Bird Eye'}</span>
                </div>
                <div className="status-item">
                    <span className="status-icon">{currentPhysics === 'enabled' ? '🛑' : '▶️'}</span>
                    <span className="status-text">{currentPhysics === 'enabled' ? 'Physics On' : 'Physics Off'}</span>
                </div>
                {showWeather && (
                    <div className="status-item">
                        <span className="status-icon">🌤️</span>
                        <span className="status-text">Weather On</span>
                    </div>
                )}
                {showWeather && fogIntensity > 0 && (
                    <div className="status-item">
                        <span className="status-icon">🌫️</span>
                        <span className="status-text">Fog {fogIntensity.toFixed(1)}</span>
                    </div>
                )}
                {showEnvironmentalLight && (
                    <div className="status-item">
                        <span className="status-icon">🌤️</span>
                        <span className="status-text">Light Settings On</span>
                    </div>
                )}
                {peopleVisible && (
                    <div className="status-item">
                        <span className="status-icon">🚶</span>
                        <span className="status-text">People ON</span>
                    </div>
                )}
                {activeFixedCamera && activeFixedCamera !== '' && (
                    <div className="status-item">
                        <span className="status-icon">📷</span>
                        <span className="status-text">
                            {activeFixedCamera === 'camera_vip_entrance' ? 'Fixed: VIP Entrance' :
                             activeFixedCamera === 'camera_main_entrance_exit' ? 'Fixed: Main Exit' :
                             activeFixedCamera === 'camera_main_entrance_entry' ? 'Fixed: Main Entry' : `Fixed: ${activeFixedCamera}`}
                        </span>
                    </div>
                )}
                {navmeshActive && (
                    <div className="status-item">
                        <span className="status-icon">🗺️</span>
                        <span className="status-text">NavMesh Navigation ON</span>
                    </div>
                )}
                {navmeshBaking && (
                    <div className="status-item baking">
                        <span className="status-icon">⏳</span>
                        <span className="status-text">Rebaking NavMesh...</span>
                    </div>
                )}
                {activeSpotRouteId && (
                    <div className="status-item">
                        <span className="status-icon">{movingToSpotId ? '🚶' : '📍'}</span>
                        <span className="status-text">
                            {movingToSpotId
                                ? `Moving to ${navigationSpots.find(s => s.id === activeSpotRouteId)?.label ?? activeSpotRouteId}`
                                : `Route: ${navigationSpots.find(s => s.id === activeSpotRouteId)?.label ?? activeSpotRouteId}`}
                        </span>
                    </div>
                )}
                <div className="status-item">
                    <span className="status-icon">
                        {controlMode === 'pointClick' ? '🖱️' : controlMode === 'wasd' ? '⌨️' : '🕹️'}
                    </span>
                    <span className="status-text">
                        {controlMode === 'pointClick' ? 'Point & Click' : controlMode === 'wasd' ? 'WASD' : 'Joystick'}
                    </span>
                </div>
                {cameraDataHeatmapActive && (
                    <div className="status-item">
                        <span className="status-icon">🗺️</span>
                        <span className="status-text">Heatmap ON</span>
                    </div>
                )}
                {cameraDataTrackerActive && (
                    <>
                        <div className="status-item">
                            <span className="status-icon">📹</span>
                            <span className="status-text">Tracker ON</span>
                        </div>
                        {cameraDataStats && (
                            <>
                                <div className="status-item">
                                    <span className="status-icon">👥</span>
                                    <span className="status-text">Current: {cameraDataStats.current}</span>
                                </div>
                                <div className="status-item">
                                    <span className="status-icon">🔄</span>
                                    <span className="status-text">Last 1m: {cameraDataStats.unique_last_1m} unique</span>
                                </div>
                                <div className="status-item">
                                    <span className="status-icon">📊</span>
                                    <span className="status-text">Avg: {cameraDataStats.avg_concurrent_1m}</span>
                                </div>
                                <div className={`status-item traffic-level traffic-level-${(cameraDataStats.traffic_level || 'low').toLowerCase()}`}>
                                    <span className="status-icon">🚦</span>
                                    <span className="status-text">Traffic: {(cameraDataStats.traffic_level || 'low').toUpperCase()}</span>
                                </div>
                            </>
                        )}
                    </>
                )}
            </div>

            {/* Floating "Move there" / "Stop moving" button — always visible when a spot route is active */}
            {activeSpotRouteId && (() => {
                const activeSpot = navigationSpots.find(s => s.id === activeSpotRouteId);
                if (!activeSpot) return null;
                const isMoving = movingToSpotId === activeSpotRouteId;
                return (
                    <button
                        className={`spot-move-fab ${isMoving ? 'moving' : ''}`}
                        onClick={() => {
                            if (isMoving) {
                                onSpotMoveStop?.();
                            } else {
                                onSpotMoveStart?.(activeSpot);
                            }
                        }}
                    >
                        <span className="spot-move-fab-icon">
                            {isMoving ? '⏹' : '🚶'}
                        </span>
                        <span className="spot-move-fab-label">
                            {isMoving
                                ? 'Stop moving'
                                : `Move to ${activeSpot.label}`}
                        </span>
                    </button>
                );
            })()}

            {/* Floating "Move to seat" / "Stop moving" button — visible when a seat route is active */}
            {activeSeatRouteId && !activeSeatRouteId.includes(':') && onSeatMoveStart && (() => {
                const isMoving = movingToSeatId === activeSeatRouteId;
                return (
                    <button
                        className={`spot-move-fab ${isMoving ? 'moving' : ''}`}
                        onClick={() => {
                            if (isMoving) {
                                onSeatMoveStop?.();
                            } else {
                                onSeatMoveStart();
                            }
                        }}
                    >
                        <span className="spot-move-fab-icon">
                            {isMoving ? '⏹' : '🚶'}
                        </span>
                        <span className="spot-move-fab-label">
                            {isMoving
                                ? 'Stop moving'
                                : `Move to seat ${activeSeatRouteId}`}
                        </span>
                    </button>
                );
            })()}

            {/* Distance measurement — below Move button when seat route has measure data */}
            {activeSeatRouteId && !activeSeatRouteId.includes(':') && routeMeasureEnabled && (() => {
                const m = routeMeasureByRouteId['seat_nav'];
                if (!m?.success) return null;
                const hasDistance = (m.distanceMetersBase > 0) || ((m.distanceMetersActual ?? 0) > 0);
                if (!hasDistance) return null;
                const fmt = (n: number) => (n < 10 ? n.toFixed(1) : Math.round(n).toString());
                return (
                    <div className="distance-measurement-list-item">
                        <div className="distance-measurement-header">
                            <span className="distance-measurement-title">Distance to seat {activeSeatRouteId}:</span>
                        </div>
                        <div className="distance-measurement-value">
                            {fmt(m.distanceMetersBase)} m · ~{fmt(m.estimatedTimeSecondsBase)} s
                            {m.distanceMetersActual != null && Math.abs((m.distanceMetersActual ?? 0) - m.distanceMetersBase) > 0.05 && (
                                <span className="distance-measurement-crowd"> (crowd: ~{fmt(m.estimatedTimeSecondsActual ?? 0)} s)</span>
                            )}
                        </div>
                    </div>
                );
            })()}

            {/* Distance measurement — below Move button when spot route has measure data */}
            {activeSpotRouteId && routeMeasureEnabled && (() => {
                const m = routeMeasureByRouteId[activeSpotRouteId];
                if (!m?.success) return null;
                const hasDistance = (m.distanceMetersBase > 0) || ((m.distanceMetersActual ?? 0) > 0);
                if (!hasDistance) return null;
                const fmt = (n: number) => (n < 10 ? n.toFixed(1) : Math.round(n).toString());
                return (
                    <div className="distance-measurement-list-item">
                        <div className="distance-measurement-header">
                            <span className="distance-measurement-title">Distance measurement:</span>
                            {onRefreshRouteMeasure != null && (
                                <button
                                    type="button"
                                    onClick={onRefreshRouteMeasure}
                                    title="Recalculate distance"
                                    className="distance-measurement-refresh"
                                >
                                    ↻
                                </button>
                            )}
                        </div>
                        <div className="distance-measurement-value">
                            {fmt(m.distanceMetersBase)} m · ~{fmt(m.estimatedTimeSecondsBase)} s
                            {m.distanceMetersActual != null && Math.abs((m.distanceMetersActual ?? 0) - m.distanceMetersBase) > 0.05 && (
                                <span className="distance-measurement-crowd"> (crowd: ~{fmt(m.estimatedTimeSecondsActual ?? 0)} s)</span>
                            )}
                        </div>
                    </div>
                );
            })()}
        </div>
    );
};

export default UIControls;


