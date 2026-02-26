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

import React, { useState } from 'react';
import './UIControls.css';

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
    // Route measure toggle (show/calculate measure for "move to x" only; shown top-left)
    routeMeasureEnabled?: boolean;
    onRouteMeasureToggle?: () => void;
    // Calculate routes from player to exits (opens widget)
    onCalculateRoutesToExits?: () => void;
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
    // Camera Data Visualization
    cameraDataVisualizationActive: boolean;
    onCameraDataVisualizationToggle: () => void;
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
    // Opens draggable "Camera pathfinding costs" widget (when Camera Data → Pathfinding is active)
    onOpenCameraPathfindingWidget?: () => void;
    // NavMesh mode (wheelchair / walking)
    navmeshMode?: 'wheelchair' | 'walking';
    navmeshBaking?: boolean;
    onNavmeshModeChange?: (mode: 'wheelchair' | 'walking') => void;
    // Animated People
    peopleVisible: boolean;
    onPeopleToggle: () => void;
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
    onSeatNavigate?: (seatNumber: string) => void;
    activeSeatRouteId?: string | null;
    // Seat auto-move
    movingToSeatId?: string | null;
    onSeatMoveStart?: () => void;
    onSeatMoveStop?: () => void;
    // Seating layout variants
    seatingLayout?: string | null;
    availableSeatingLayouts?: string[];
    onSeatingLayoutChange?: (variant: string) => void;
}

const DEFAULT_SCENES: { id: string; label: string }[] = [
    { id: 'main_scene.usda', label: 'Main Scene' },
    { id: 'test_scene.usda', label: 'Test Scene' },
    { id: 'test_scene_nav_mesh.usda', label: 'Test Scene Nav Mesh' },
    { id: 'test_scene_camera_data.usda', label: 'Test Scene Camera Data' },
    { id: 'test_scene_interactions.usda', label: 'Test Scene Interactions' },
];

const UIControls: React.FC<UIControlsProps> = ({ 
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
    onNavmeshToggle,
    routeMeasureEnabled = true,
    onRouteMeasureToggle,
    onCalculateRoutesToExits,
    onRefreshRouteMeasure,
    routeMeasureByRouteId = {},
    availableScenes,
    onSceneSwitch,
    cameraDataVisualizationActive,
    onCameraDataVisualizationToggle,
    cameraDataStats,
    controlMode,
    onControlModeChange,
    navigationSpots,
    activeSpotRouteId,
    movingToSpotId,
    onSpotMoveStart,
    onSpotMoveStop,
    onOpenSeatWidget,
    onOpenCameraPathfindingWidget,
    navmeshMode,
    navmeshBaking,
    onNavmeshModeChange,
    peopleVisible,
    onPeopleToggle,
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
}) => {
    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const [movementSpeed, setMovementSpeed] = useState(1.0);
    const [isEnvironmentOpen, setIsEnvironmentOpen] = useState(false);
    const [isChatOpen, setIsChatOpen] = useState(false);

    const scenes = availableScenes?.length ? availableScenes : DEFAULT_SCENES;

    

    const toggleMenu = () => {
        setIsMenuOpen(!isMenuOpen);
    };

    const handleCameraChange = (cameraType: CameraType) => {
        onCameraChange(cameraType);
        setIsMenuOpen(false); // Close menu after selection
    };

    

    const handleSpeedChange = (newSpeed: number) => {
        setMovementSpeed(newSpeed);
        if (onSpeedChange) {
            onSpeedChange(newSpeed);
        }
    };

    if (!isVisible) {
        return null;
    }

    return (
        <div className="ui-controls">
            {/* Hamburger Menu Button */}
            <button 
                className={`hamburger-menu ${isMenuOpen ? 'open' : ''} ${navmeshActive || cameraDataVisualizationActive || (activeFixedCamera != null && activeFixedCamera !== '') ? 'active' : ''}`}
                onClick={toggleMenu}
                title="Open Controls"
            >
                <span></span>
                <span></span>
                <span></span>
            </button>

            {/* Controls Menu Overlay */}
            {isMenuOpen && (
                <div className="controls-menu-overlay" onClick={() => setIsMenuOpen(false)}>
                    <div className="controls-menu" onClick={(e) => e.stopPropagation()}>
                        {/* Camera Controls */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Camera View</h3>
                            <div className="controls-menu-buttons">
                                <button
                                    className={`controls-menu-button ${currentCamera === 'first_person' ? 'active' : ''}`}
                                    onClick={() => handleCameraChange('first_person')}
                                >
                                    <div className="controls-button-icon">👤</div>
                                    <span>First Person</span>
                                </button>
                                
                                <button
                                    className={`controls-menu-button ${currentCamera === 'bird_eye' ? 'active' : ''}`}
                                    onClick={() => handleCameraChange('bird_eye')}
                                >
                                    <div className="controls-button-icon">🦅</div>
                                    <span>Bird's Eye</span>
                                </button>
                            </div>
                        </div>

                        {/* Physics Controls removed: physics auto-starts with timeline */}

                        {/* Scene Switching — dropdown */}
                        {onSceneSwitch && (
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Scene</h3>
                            <select
                                className="controls-menu-select"
                                value=""
                                onChange={(e) => {
                                    const id = e.target.value;
                                    if (id) {
                                        try { onSceneSwitch(id); } catch {}
                                        setIsMenuOpen(false);
                                    }
                                }}
                                aria-label="Select scene"
                            >
                                <option value="">Select scene…</option>
                                {scenes.map((s) => (
                                    <option key={s.id} value={s.id}>{s.label}</option>
                                ))}
                            </select>
                        </div>
                        )}

                        {/* NavMesh Route Calculation */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Navigation</h3>
                            <div className="controls-menu-buttons">
                                <button
                                    className={`controls-menu-button ${navmeshActive ? 'active' : ''}`}
                                    onClick={() => {
                                        onNavmeshToggle();
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    <div className="controls-button-icon">
                                        {navmeshActive ? '⏹️' : '🗺️'}
                                    </div>
                                    <span>
                                        {navmeshActive ? 'Stop NavMesh Navigation' : 'Start NavMesh Navigation'}
                                    </span>
                                </button>
                            </div>
                            {/* NavMesh mode toggle (wheelchair / walking) */}
                            <h4 className="controls-subtitle" style={{ marginTop: 8 }}>Accessibility Mode</h4>
                            <div className="navmesh-mode-toggle">
                                <button
                                    className={`navmesh-mode-btn ${navmeshMode === 'wheelchair' ? 'active' : ''}`}
                                    disabled={navmeshBaking}
                                    onClick={() => onNavmeshModeChange?.('wheelchair')}
                                >
                                    ♿ Wheelchair
                                </button>
                                <button
                                    className={`navmesh-mode-btn ${navmeshMode === 'walking' ? 'active' : ''}`}
                                    disabled={navmeshBaking}
                                    onClick={() => onNavmeshModeChange?.('walking')}
                                >
                                    🚶 Walking
                                </button>
                            </div>
                            {navmeshBaking && (
                                <div className="navmesh-baking-indicator">Rebaking NavMesh...</div>
                            )}

                            {/* Seating layout variant selector */}
                            {onSeatingLayoutChange && availableSeatingLayouts.length > 1 && (
                            <>
                                <h4 className="controls-subtitle" style={{ marginTop: 8 }}>Seating Layout</h4>
                                <div className="navmesh-mode-toggle">
                                    {availableSeatingLayouts.map((variant) => (
                                        <button
                                            key={variant}
                                            className={`navmesh-mode-btn ${seatingLayout === variant ? 'active' : ''}`}
                                            onClick={() => onSeatingLayoutChange(variant)}
                                        >
                                            {variant.replace(/_/g, ' ')}
                                        </button>
                                    ))}
                                </div>
                            </>
                            )}

                            {/* Route measure toggle — measure shown top-left for "move to x" only */}
                            {onRouteMeasureToggle != null && (
                                <button
                                    className={`controls-menu-button ${routeMeasureEnabled ? 'active' : ''}`}
                                    onClick={() => { onRouteMeasureToggle(); setIsMenuOpen(false); }}
                                    style={{ marginTop: 8 }}
                                >
                                    <div className="controls-button-icon">{routeMeasureEnabled ? '📏' : '📐'}</div>
                                    <span>{routeMeasureEnabled ? 'Route measure ON' : 'Route measure OFF'}</span>
                                </button>
                            )}

                            {/* Calculate routes to exits — opens draggable widget */}
                            {onCalculateRoutesToExits != null && (
                                <button
                                    className="controls-menu-button"
                                    onClick={() => { onCalculateRoutesToExits(); setIsMenuOpen(false); }}
                                    style={{ marginTop: 6 }}
                                >
                                    <div className="controls-button-icon">🚪</div>
                                    <span>Calculate routes to exits</span>
                                </button>
                            )}

                            {/* Navigate to seat — opens draggable seat widget */}
                            {onOpenSeatWidget != null && (
                                <button
                                    className="controls-menu-button"
                                    onClick={() => { onOpenSeatWidget(); setIsMenuOpen(false); }}
                                    style={{ marginTop: 6 }}
                                >
                                    <div className="controls-button-icon">💺</div>
                                    <span>Navigate to seat</span>
                                </button>
                            )}
                        </div>

                        {/* Camera Data Visualization */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Camera Data</h3>
                            <div className="controls-menu-buttons">
                                <button
                                    className={`controls-menu-button ${cameraDataVisualizationActive ? 'active' : ''}`}
                                    onClick={() => {
                                        onCameraDataVisualizationToggle();
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    <div className="controls-button-icon">
                                        {cameraDataVisualizationActive ? '📹' : '📷'}
                                    </div>
                                    <span>
                                        {cameraDataVisualizationActive ? 'Stop Camera Visualization' : 'Start Camera Visualization'}
                                    </span>
                                </button>
                            </div>
                        </div>

                        {/* Animated People Toggle */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Animated People</h3>
                            <div className="controls-menu-buttons">
                                <button
                                    className={`controls-menu-button ${peopleVisible ? 'active' : ''}`}
                                    onClick={() => {
                                        onPeopleToggle();
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    <div className="controls-button-icon">
                                        {peopleVisible ? '🚶' : '👥'}
                                    </div>
                                    <span>
                                        {peopleVisible ? 'Hide People' : 'Show People'}
                                    </span>
                                </button>
                            </div>
                        </div>


                        {/* NPC Test Walk */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">NPC Test Walk</h3>
                            <div className="controls-menu-buttons">
                                <button
                                    className={`controls-menu-button ${npcTestActive ? 'active' : ''}`}
                                    onClick={() => {
                                        onNpcTestToggle();
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    <div className="controls-button-icon">
                                        {npcTestActive ? 'Stop' : 'Walk'}
                                    </div>
                                    <span>{npcTestActive ? 'Stop NPC' : 'Start NPC'}</span>
                                </button>
                            </div>
                        </div>

                        {/* Environment Controls (collapsible) */}
                        <div className="controls-menu-section">
                            <button
                                className="controls-accordion-header"
                                onClick={() => setIsEnvironmentOpen(!isEnvironmentOpen)}
                                aria-expanded={isEnvironmentOpen}
                                aria-controls="environment-controls"
                            >
                                <span className="controls-accordion-title">Environment Controls</span>
                                <span className={`chevron ${isEnvironmentOpen ? 'open' : ''}`}>▾</span>
                            </button>

                            {isEnvironmentOpen && (
                                <div id="environment-controls" className="controls-accordion-body">
                                    <button
                                        className={`controls-menu-button weather-button ${showWeather ? 'active' : ''}`}
                                        onClick={() => {
                                            onWeatherToggle();
                                        }}
                                    >
                                        <div className="controls-button-icon">
                                            {showWeather ? '🌤️' : '☀️'}
                                        </div>
                                        <span>Weather UI</span>
                                    </button>

                                    <button
                                        className={`controls-menu-button environmental-light-button ${showEnvironmentalLight ? 'active' : ''}`}
                                        onClick={() => {
                                            onEnvironmentalLightToggle();
                                        }}
                                    >
                                        <div className="controls-button-icon">
                                            {showEnvironmentalLight ? '🌥️' : '☀️'}
                                        </div>
                                        <span>Dynamic Sky UI</span>
                                    </button>

                                    <div className="controls-menu-subsection">
                                        <h4 className="controls-subtitle fog-title">Fog</h4>
                                        <div className="fog-control">
                                            <div className="fog-slider-container">
                                                <input
                                                    type="range"
                                                    min="0"
                                                    max="1"
                                                    step="0.1"
                                                    value={fogIntensity}
                                                    onChange={(e) => onFogIntensityChange(parseFloat(e.target.value))}
                                                    className="fog-slider"
                                                />
                                                <div className="fog-display">
                                                    <span className="fog-value">{fogIntensity.toFixed(1)}</span>
                                                    <span className="fog-label">
                                                        {fogIntensity === 0 ? 'Disabled' :
                                                         fogIntensity < 0.3 ? 'Light' :
                                                         fogIntensity < 0.6 ? 'Medium' :
                                                         fogIntensity < 0.8 ? 'Heavy' : 'Dense'}
                                                    </span>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            )}
                        </div>

						{/* Marker Placement: toggle mode; "Add marker" is shown as floating button when on */}
						<div className="controls-menu-section">
							<h3 className="controls-menu-title">Marker Placement</h3>
							<div className="controls-menu-buttons">
								<button
									className={`controls-menu-button ${markerPlacementEnabled ? 'active' : ''}`}
									onClick={() => {
										onMarkerPlacementToggle();
										setIsMenuOpen(false);
									}}
								>
									<div className="controls-button-icon">
										{markerPlacementEnabled ? '📍' : '🚫'}
									</div>
									<span>
										{markerPlacementEnabled ? 'Disable Markers' : 'Enable Markers'}
									</span>
								</button>
							</div>
						</div>

						{/* Incident: toggle mode; "Add incident" is shown as floating button when on */}
						{onIncidentPlacementToggle && (
							<div className="controls-menu-section">
								<h3 className="controls-menu-title">Incidents</h3>
								<div className="controls-menu-buttons">
									<button
										className={`controls-menu-button ${incidentPlacementEnabled ? 'active' : ''}`}
										onClick={() => {
											onIncidentPlacementToggle();
											setIsMenuOpen(false);
										}}
									>
										<div className="controls-button-icon">{incidentPlacementEnabled ? '⚠️' : '🚧'}</div>
										<span>{incidentPlacementEnabled ? 'Disable incidents' : 'Create incident'}</span>
									</button>
								</div>
							</div>
						)}

						{/* POI Markers Toggle */}
						<div className="controls-menu-section">
							<h3 className="controls-menu-title">POI Markers</h3>
							<div className="controls-menu-buttons">
								<button
									className={`controls-menu-button ${poiMarkersVisible ? 'active' : ''}`}
									onClick={() => {
										onPoiMarkersToggle();
										setIsMenuOpen(false);
									}}
								>
									<div className="controls-button-icon">
										{poiMarkersVisible ? '🗺️' : '🚫'}
									</div>
									<span>
										{poiMarkersVisible ? 'Hide POI Markers' : 'Show POI Markers'}
									</span>
								</button>
							</div>
						</div>

						{/* AI Tour Guide */}
						<div className="controls-menu-section">
							<h3 className="controls-menu-title">AI Tour Guide</h3>
							<div className="controls-menu-buttons">
								<button
									className={`controls-menu-button ${isChatOpen ? 'active' : ''}`}
									onClick={() => {
                                        try { window.dispatchEvent(new CustomEvent('toggleChat')); } catch {}
                                        setIsChatOpen(prev => !prev);
                                        setIsMenuOpen(false);
                                    }}
								>
									<div className="controls-button-icon">💬</div>
									<span>{isChatOpen ? 'Close AI Chat' : 'Open AI Chat'}</span>
								</button>
							</div>
						</div>

                        {/* Control Mode */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Control Mode</h3>
                            <div className="control-mode-toggle">
                                <button
                                    className={`control-mode-btn ${controlMode === 'pointClick' ? 'active' : ''}`}
                                    onClick={() => {
                                        onControlModeChange('pointClick');
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    🖱️ Point & Click
                                </button>
                                <button
                                    className={`control-mode-btn ${controlMode === 'wasd' ? 'active' : ''}`}
                                    onClick={() => {
                                        onControlModeChange('wasd');
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    ⌨️ WASD
                                </button>
                                <button
                                    className={`control-mode-btn ${controlMode === 'joystick' ? 'active' : ''}`}
                                    onClick={() => {
                                        onControlModeChange('joystick');
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    🕹️ Joystick
                                </button>
                            </div>
                            <p className="controls-menu-hint">
                                Point & Click is the default. WASD activates physics movement. Joystick: mobile/touch.
                            </p>
                        </div>

                        {/* Fixed camera view (watch-only, no movement) */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Camera view (scene)</h3>
                            <div className="control-mode-toggle">
                                <button
                                    className={`control-mode-btn ${!activeFixedCamera || activeFixedCamera === '' ? 'active' : ''}`}
                                    onClick={() => {
                                        onFixedCameraChange(null);
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    Off
                                </button>
                                <button
                                    className={`control-mode-btn ${activeFixedCamera === 'camera_vip_entrance' ? 'active' : ''}`}
                                    onClick={() => {
                                        onFixedCameraChange('camera_vip_entrance');
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    VIP Entrance
                                </button>
                                <button
                                    className={`control-mode-btn ${activeFixedCamera === 'camera_main_entrance_exit' ? 'active' : ''}`}
                                    onClick={() => {
                                        onFixedCameraChange('camera_main_entrance_exit');
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    Main Exit
                                </button>
                                <button
                                    className={`control-mode-btn ${activeFixedCamera === 'camera_main_entrance_entry' ? 'active' : ''}`}
                                    onClick={() => {
                                        onFixedCameraChange('camera_main_entrance_entry');
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    Main Entry
                                </button>
                            </div>
                            <p className="controls-menu-hint">
                                Watch from a fixed camera. Movement disabled until you switch back to Off.
                            </p>
                        </div>

                        {/* Camera Coverage Areas Toggle */}
                        {onCameraAreaCubesToggle && (
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Camera Coverage</h3>
                            <div className="control-mode-toggle">
                                <button
                                    className={`control-mode-btn ${!cameraAreaCubesVisible ? 'active' : ''}`}
                                    onClick={() => {
                                        if (cameraAreaCubesVisible) onCameraAreaCubesToggle();
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    Off
                                </button>
                                <button
                                    className={`control-mode-btn ${cameraAreaCubesVisible ? 'active' : ''}`}
                                    onClick={() => {
                                        if (!cameraAreaCubesVisible) onCameraAreaCubesToggle();
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    Show Areas
                                </button>
                            </div>
                            <p className="controls-menu-hint">
                                Show coloured coverage areas for each fixed camera.
                            </p>
                        </div>
                        )}

                        {/* Camera Data Affects Calculations */}
                        {onCameraDataCalcToggle && (
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Camera Data → Pathfinding</h3>
                            <div className="control-mode-toggle">
                                <button
                                    className={`control-mode-btn ${!cameraDataCalcActive ? 'active' : ''}`}
                                    disabled={cameraDataCalcBaking}
                                    onClick={() => {
                                        if (cameraDataCalcActive) onCameraDataCalcToggle();
                                    }}
                                >
                                    Off
                                </button>
                                <button
                                    className={`control-mode-btn ${cameraDataCalcActive ? 'active' : ''}`}
                                    disabled={cameraDataCalcBaking}
                                    onClick={() => {
                                        if (!cameraDataCalcActive) onCameraDataCalcToggle();
                                    }}
                                >
                                    Active
                                </button>
                            </div>
                            {cameraDataCalcBaking && (
                                <div className="navmesh-baking-indicator">Rebaking NavMesh with camera areas...</div>
                            )}
                            <p className="controls-menu-hint">
                                Camera coverage areas affect shortest-path calculation. Requires rebake.
                            </p>
                            {cameraDataCalcActive && onOpenCameraPathfindingWidget != null && (
                                <button
                                    className="controls-menu-button"
                                    onClick={() => { onOpenCameraPathfindingWidget(); setIsMenuOpen(false); }}
                                    style={{ marginTop: 8 }}
                                >
                                    <div className="controls-button-icon">📊</div>
                                    <span>Pathfinding costs…</span>
                                </button>
                            )}
                        </div>
                        )}

                        {/* Movement Speed Controls */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title speed-title">Movement Speed</h3>
                            <div className="controls-menu-buttons">
                                <div className="speed-control">
                                    <div className="speed-slider-container">
                                        <input
                                            type="range"
                                            min="0.1"
                                            max="10.0"
                                            step="0.1"
                                            value={movementSpeed}
                                            onChange={(e) => handleSpeedChange(parseFloat(e.target.value))}
                                            className="speed-slider"
                                        />
                                        <div className="speed-display">
                                            <span className="speed-value">{movementSpeed.toFixed(1)}x</span>
                                            <span className="speed-label">
                                                {movementSpeed < 0.5 ? 'Very Slow' :
                                                 movementSpeed < 1.0 ? 'Slow' :
                                                 movementSpeed < 2.0 ? 'Normal' :
                                                 movementSpeed < 3.0 ? 'Fast' :
                                                 movementSpeed < 5.0 ? 'Very Fast' :
                                                 movementSpeed < 7.0 ? 'Extreme' : 'Ludicrous'}
                                            </span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>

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
                {cameraDataVisualizationActive && (
                    <>
                        <div className="status-item">
                            <span className="status-icon">📹</span>
                            <span className="status-text">CCTV ON</span>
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


