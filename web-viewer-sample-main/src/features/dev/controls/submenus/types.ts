/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */

export {
    LENS_PRESETS,
    ZOOM_STEP,
    type CameraType,
    type PhysicsState,
    type ControlMode,
    type InteractionBehavior,
    type InteractionPointDef,
    type NavigationSpot,
    type RouteMeasure,
} from '../../../streaming/types';

import type { CameraType, PhysicsState, ControlMode, NavigationSpot, RouteMeasure } from '../../../streaming/types';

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
    movementSpeed?: number;
    onSpeedChange?: (speed: number) => void;
    showEnvironmentalLight: boolean;
    onEnvironmentalLightToggle: () => void;
    markerPlacementEnabled: boolean;
    onMarkerPlacementToggle: () => void;
    incidentPlacementEnabled?: boolean;
    onIncidentPlacementToggle?: () => void;
    poiMarkersVisible: boolean;
    onPoiMarkersToggle: () => void;
    navmeshActive: boolean;
    onNavmeshToggle: () => void;
    pointClickCostsActive?: boolean;
    onPointClickCostsToggle?: () => void;
    routeMeasureEnabled?: boolean;
    onRouteMeasureToggle?: () => void;
    onCalculateRoutesToExits?: () => void;
    onOpenRestroomWidget?: () => void;
    onOpenQuietZoneWidget?: () => void;
    onRefreshRouteMeasure?: () => void;
    routeMeasureByRouteId?: Record<string, RouteMeasure>;
    availableScenes: { id: string; label: string }[];
    onSceneSwitch?: (sceneId: string) => void;
    cameraDataHeatmapActive: boolean;
    onCameraDataHeatmapToggle: () => void;
    cameraDataTrackerActive: boolean;
    onCameraDataTrackerToggle: () => void;
    cameraDataStats?: {current: number, unique_last_1m: number, avg_concurrent_1m: number, traffic_level?: string} | null;
    controlMode: ControlMode;
    onControlModeChange: (mode: ControlMode) => void;
    navigationSpots: NavigationSpot[];
    activeSpotRouteId: string | null;
    onSpotNavigate?: (spot: NavigationSpot) => void;
    movingToSpotId?: string | null;
    onSpotMoveStart?: (spot: NavigationSpot) => void;
    onSpotMoveStop?: () => void;
    onOpenSeatWidget?: () => void;
    onOpenOsmNavigateWidget?: () => void;
    onOpenCameraPathfindingWidget?: () => void;
    navmeshMode?: 'wheelchair' | 'walking';
    navmeshBaking?: boolean;
    onNavmeshModeChange?: (mode: 'wheelchair' | 'walking') => void;
    peopleVisible: boolean;
    onPeopleToggle: () => void;
    lightCullingEnabled: boolean;
    onLightCullingToggle: () => void;
    tileCullingEnabled: boolean;
    onTileCullingToggle: () => void;
    stadiumLodLight: boolean;
    onStadiumLodToggle: () => void;
    activeFixedCamera: string | null;
    onFixedCameraChange: (cameraId: string | null) => void;
    fixedCameras?: { id: string; label: string }[];
    cameraAreaCubesVisible?: boolean;
    onCameraAreaCubesToggle?: () => void;
    npcTestActive: boolean;
    onNpcTestToggle: () => void;
    cameraDataCalcActive?: boolean;
    cameraDataCalcBaking?: boolean;
    onCameraDataCalcToggle?: () => void;
    cameraCosts?: Record<string, number>;
    onCameraCostChange?: (areaName: string, cost: number) => void;
    onSeatNavigate?: (query: { section: string; row: string; seat: string }) => void;
    activeSeatRouteId?: string | null;
    movingToSeatId?: string | null;
    onSeatMoveStart?: () => void;
    onSeatMoveStop?: () => void;
    seatingLayout?: string | null;
    availableSeatingLayouts?: string[];
    onSeatingLayoutChange?: (variant: string) => void;
    maintenanceBotsActive?: boolean;
    onMaintenanceBotsToggle?: () => void;
    soundAreasVisible?: boolean;
    onSoundAreasToggle?: () => void;
    soundDataCalcActive?: boolean;
    soundDataCalcBaking?: boolean;
    onSoundDataCalcToggle?: () => void;
    soundCosts?: Record<string, number>;
    onSoundCostChange?: (areaName: string, cost: number) => void;
    onOpenSoundCostWidget?: () => void;
    onPlayVideo?: () => void;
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
    placedCameras?: { id: string; label: string }[];
    cameraPlacementEnabled?: boolean;
    onCameraPlacementToggle?: () => void;
    onAddCameraClick?: () => void;
    nextClickPlacesCamera?: boolean;
    onRemovePlacedCamera?: (cameraId: string) => void;
    viewportCaptureStatus?: 'idle' | 'capturing';
    invertTouchLook?: boolean;
    onInvertTouchLookToggle?: () => void;
    usdEditMode?: boolean;
    onUsdEditToggle?: () => void;
    cameraHeight?: number;
    onCameraHeightChange?: (heightCm: number) => void;
}

export interface MenuActions {
    closeMenu: () => void;
}
