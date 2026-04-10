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

import React, { useState, useCallback } from 'react';
import { useAppMode } from '../../../context/AppModeContext';
import {
    CamerasSubmenu, SoundSubmenu, NavigationSubmenu, SceneSubmenu,
    MediaSubmenu, SimulationSubmenu, ToolsSubmenu,
    FixedCameraBar, QuickStatus, FloatingActions,
} from './submenus';
import type { UIControlsProps, CameraType } from './submenus';
import './UIControls.css';

export type { CameraType, PhysicsState, ControlMode, InteractionBehavior, InteractionPointDef, NavigationSpot, UIControlsProps } from './submenus';

const MENU_CATEGORIES = [
    { id: 'cameras', label: 'Cameras', icon: '📷' },
    { id: 'sound', label: 'Sound', icon: '🔊' },
    { id: 'navigation', label: 'Navigation', icon: '🗺️' },
    { id: 'scene', label: 'Scene', icon: '🏙️' },
    { id: 'media', label: 'Media', icon: '🎬' },
    { id: 'simulation', label: 'Simulation', icon: '👥' },
    { id: 'tools', label: 'Tools', icon: '🛠️' },
] as const;

const UIControls: React.FC<UIControlsProps> = (props) => {
    const {
        isViewer = false, isVisible,
        currentCamera, onCameraChange,
        navmeshActive, cameraDataHeatmapActive, cameraDataTrackerActive,
        activeFixedCamera,
    } = props;

    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const [activeSubmenu, setActiveSubmenu] = useState<string | null>(null);
    const { setMode } = useAppMode();

    const closeMenu = useCallback(() => {
        setIsMenuOpen(false);
        setActiveSubmenu(null);
    }, []);

    const handleCameraChange = useCallback((cameraType: CameraType) => {
        onCameraChange(cameraType);
        closeMenu();
    }, [onCameraChange, closeMenu]);

    if (!isVisible || isViewer) return null;

    const hasActiveIndicator = navmeshActive || cameraDataHeatmapActive || cameraDataTrackerActive
        || (activeFixedCamera != null && activeFixedCamera !== '');

    return (
        <div className="ui-controls">
            <button
                className={`hamburger-menu ${isMenuOpen ? 'open' : ''} ${hasActiveIndicator ? 'active' : ''}`}
                onClick={() => { const next = !isMenuOpen; setIsMenuOpen(next); if (!next) setActiveSubmenu(null); }}
                title="Open Controls"
            >
                <span></span><span></span><span></span>
            </button>

            {isMenuOpen && (
                <div className="controls-menu-overlay" onClick={closeMenu}>
                    <div className="controls-menu" onClick={(e) => e.stopPropagation()}>

                        {!activeSubmenu && (
                            <div className="controls-menu-categories">
                                {MENU_CATEGORIES.map((cat) => (
                                    <button key={cat.id} className="controls-menu-category-btn" onClick={() => setActiveSubmenu(cat.id)}>
                                        <span className="controls-category-icon">{cat.icon}</span>
                                        <span className="controls-category-label">{cat.label}</span>
                                        <span className="controls-category-arrow">›</span>
                                    </button>
                                ))}
                                <div className="controls-menu-divider" />
                                <button className="controls-menu-category-btn controls-mode-switch" onClick={() => { closeMenu(); setMode('cu'); }}>
                                    <span className="controls-category-icon">🎨</span>
                                    <span className="controls-category-label">CU Mode</span>
                                </button>
                            </div>
                        )}

                        {activeSubmenu === 'cameras' && (
                            <CamerasSubmenu
                                currentCamera={currentCamera}
                                onCameraChange={handleCameraChange}
                                activeFixedCamera={props.activeFixedCamera}
                                onFixedCameraChange={props.onFixedCameraChange}
                                placedCameras={props.placedCameras}
                                onRemovePlacedCamera={props.onRemovePlacedCamera}
                                cameraPlacementEnabled={props.cameraPlacementEnabled}
                                onCameraPlacementToggle={props.onCameraPlacementToggle}
                                cameraDataHeatmapActive={props.cameraDataHeatmapActive}
                                onCameraDataHeatmapToggle={props.onCameraDataHeatmapToggle}
                                cameraDataTrackerActive={props.cameraDataTrackerActive}
                                onCameraDataTrackerToggle={props.onCameraDataTrackerToggle}
                                cameraAreaCubesVisible={props.cameraAreaCubesVisible}
                                onCameraAreaCubesToggle={props.onCameraAreaCubesToggle}
                                cameraDataCalcActive={props.cameraDataCalcActive}
                                cameraDataCalcBaking={props.cameraDataCalcBaking}
                                onCameraDataCalcToggle={props.onCameraDataCalcToggle}
                                onOpenCameraPathfindingWidget={props.onOpenCameraPathfindingWidget}
                                cameraHeight={props.cameraHeight}
                                onCameraHeightChange={props.onCameraHeightChange}
                                closeMenu={closeMenu}
                            />
                        )}

                        {activeSubmenu === 'sound' && (
                            <SoundSubmenu
                                soundAreasVisible={props.soundAreasVisible}
                                onSoundAreasToggle={props.onSoundAreasToggle}
                                soundDataCalcActive={props.soundDataCalcActive}
                                soundDataCalcBaking={props.soundDataCalcBaking}
                                onSoundDataCalcToggle={props.onSoundDataCalcToggle}
                                onOpenSoundCostWidget={props.onOpenSoundCostWidget}
                                closeMenu={closeMenu}
                            />
                        )}

                        {activeSubmenu === 'navigation' && (
                            <NavigationSubmenu
                                navmeshMode={props.navmeshMode}
                                navmeshBaking={props.navmeshBaking}
                                onNavmeshModeChange={props.onNavmeshModeChange}
                                routeMeasureEnabled={props.routeMeasureEnabled}
                                onRouteMeasureToggle={props.onRouteMeasureToggle}
                                pointClickCostsActive={props.pointClickCostsActive}
                                onPointClickCostsToggle={props.onPointClickCostsToggle}
                                onCalculateRoutesToExits={props.onCalculateRoutesToExits}
                                onOpenRestroomWidget={props.onOpenRestroomWidget}
                                onOpenQuietZoneWidget={props.onOpenQuietZoneWidget}
                                onOpenSeatWidget={props.onOpenSeatWidget}
                                onOpenOsmNavigateWidget={props.onOpenOsmNavigateWidget}
                                controlMode={props.controlMode}
                                onControlModeChange={props.onControlModeChange}
                                movementSpeed={props.movementSpeed}
                                onSpeedChange={props.onSpeedChange}
                                invertTouchLook={props.invertTouchLook}
                                onInvertTouchLookToggle={props.onInvertTouchLookToggle}
                                closeMenu={closeMenu}
                            />
                        )}

                        {activeSubmenu === 'scene' && (
                            <SceneSubmenu
                                availableScenes={props.availableScenes}
                                onSceneSwitch={props.onSceneSwitch}
                                showWeather={props.showWeather}
                                onWeatherToggle={props.onWeatherToggle}
                                showEnvironmentalLight={props.showEnvironmentalLight}
                                onEnvironmentalLightToggle={props.onEnvironmentalLightToggle}
                                fogIntensity={props.fogIntensity}
                                onFogIntensityChange={props.onFogIntensityChange}
                                seatingLayout={props.seatingLayout}
                                availableSeatingLayouts={props.availableSeatingLayouts}
                                onSeatingLayoutChange={props.onSeatingLayoutChange}
                                closeMenu={closeMenu}
                            />
                        )}

                        {activeSubmenu === 'media' && (
                            <MediaSubmenu onPlayVideo={props.onPlayVideo} closeMenu={closeMenu} />
                        )}

                        {activeSubmenu === 'simulation' && (
                            <SimulationSubmenu
                                peopleVisible={props.peopleVisible}
                                onPeopleToggle={props.onPeopleToggle}
                                lightCullingEnabled={props.lightCullingEnabled}
                                onLightCullingToggle={props.onLightCullingToggle}
                                tileCullingEnabled={props.tileCullingEnabled}
                                onTileCullingToggle={props.onTileCullingToggle}
                                stadiumLodLight={props.stadiumLodLight}
                                onStadiumLodToggle={props.onStadiumLodToggle}
                                npcTestActive={props.npcTestActive}
                                onNpcTestToggle={props.onNpcTestToggle}
                                maintenanceBotsActive={props.maintenanceBotsActive}
                                onMaintenanceBotsToggle={props.onMaintenanceBotsToggle}
                                closeMenu={closeMenu}
                            />
                        )}

                        {activeSubmenu === 'tools' && (
                            <ToolsSubmenu
                                markerPlacementEnabled={props.markerPlacementEnabled}
                                onMarkerPlacementToggle={props.onMarkerPlacementToggle}
                                incidentPlacementEnabled={props.incidentPlacementEnabled}
                                onIncidentPlacementToggle={props.onIncidentPlacementToggle}
                                poiMarkersVisible={props.poiMarkersVisible}
                                onPoiMarkersToggle={props.onPoiMarkersToggle}
                                usdEditMode={props.usdEditMode}
                                onUsdEditToggle={props.onUsdEditToggle}
                                viewportCaptureStatus={props.viewportCaptureStatus}
                                cameraDepthStatus={props.cameraDepthStatus}
                                cameraDepthPointCount={props.cameraDepthPointCount}
                                cameraDepthObstacleCount={props.cameraDepthObstacleCount}
                                cameraDepthPointsVisible={props.cameraDepthPointsVisible}
                                cameraDepthAreasVisible={props.cameraDepthAreasVisible}
                                onCameraDepthCapture={props.onCameraDepthCapture}
                                onCameraDepthDetectObstacles={props.onCameraDepthDetectObstacles}
                                onCameraDepthClear={props.onCameraDepthClear}
                                onCameraDepthTogglePoints={props.onCameraDepthTogglePoints}
                                onCameraDepthToggleAreas={props.onCameraDepthToggleAreas}
                                closeMenu={closeMenu}
                            />
                        )}

                    </div>
                </div>
            )}

            <FixedCameraBar
                activeFixedCamera={props.activeFixedCamera}
                onFixedCameraChange={props.onFixedCameraChange}
                fixedCameras={props.fixedCameras}
                cameraAreaCubesVisible={props.cameraAreaCubesVisible}
                onCameraAreaCubesToggle={props.onCameraAreaCubesToggle}
                placedCameras={props.placedCameras}
                onRemovePlacedCamera={props.onRemovePlacedCamera}
                viewportCaptureStatus={props.viewportCaptureStatus}
            />

            <QuickStatus
                currentCamera={props.currentCamera}
                currentPhysics={props.currentPhysics}
                showWeather={props.showWeather}
                fogIntensity={props.fogIntensity}
                showEnvironmentalLight={props.showEnvironmentalLight}
                peopleVisible={props.peopleVisible}
                activeFixedCamera={props.activeFixedCamera}
                navmeshActive={props.navmeshActive}
                navmeshBaking={props.navmeshBaking}
                activeSpotRouteId={props.activeSpotRouteId}
                movingToSpotId={props.movingToSpotId}
                navigationSpots={props.navigationSpots}
                controlMode={props.controlMode}
                cameraDataHeatmapActive={props.cameraDataHeatmapActive}
                cameraDataTrackerActive={props.cameraDataTrackerActive}
                cameraDataStats={props.cameraDataStats}
            />

            <FloatingActions
                navigationSpots={props.navigationSpots}
                activeSpotRouteId={props.activeSpotRouteId}
                movingToSpotId={props.movingToSpotId}
                onSpotMoveStart={props.onSpotMoveStart}
                onSpotMoveStop={props.onSpotMoveStop}
                activeSeatRouteId={props.activeSeatRouteId}
                movingToSeatId={props.movingToSeatId}
                onSeatMoveStart={props.onSeatMoveStart}
                onSeatMoveStop={props.onSeatMoveStop}
                routeMeasureEnabled={props.routeMeasureEnabled}
                routeMeasureByRouteId={props.routeMeasureByRouteId}
                onRefreshRouteMeasure={props.onRefreshRouteMeasure}
            />
        </div>
    );
};

export default UIControls;
