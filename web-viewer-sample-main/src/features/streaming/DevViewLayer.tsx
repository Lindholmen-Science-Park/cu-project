import React from 'react';
import UIControls from '../dev/controls/UIControls';
import type { CameraType } from './types';
import JoystickWidget from './widgets/JoystickWidget';
import WeatherWidget from '../dev/environment/WeatherWidget';
import EnvironmentalLightWidget from '../dev/environment/EnvironmentalLightWidget';
import UsdEditPanel from '../dev/controls/UsdEditPanel';
import type { useNavigationHandlers } from './hooks/navigationHandlers';
import type { useEnvironmentHandlers } from './hooks/useEnvironmentHandlers';
import type { useControlHandlers } from './hooks/useControlHandlers';
import type { useJoystickHandlers } from './hooks/useJoystickHandlers';

interface DevViewLayerProps {
    isViewer: boolean;
    streamReady: boolean;
    nav: ReturnType<typeof useNavigationHandlers>;
    env: ReturnType<typeof useEnvironmentHandlers>;
    ctrl: ReturnType<typeof useControlHandlers>;
    joystick: ReturnType<typeof useJoystickHandlers>;
    handleCameraChangeForUi: (cameraType: CameraType) => void;
    handleNavmeshToggle: () => void;
    handleFixedCameraChange: (cameraId: string | null) => void;
    handleSceneSwitch: (sceneId: string) => void;
    allFixedCameras: Array<{ id: string; label: string }>;
    availableScenes: Array<{ id: string; label: string }>;
    viewportCaptureStatus: 'idle' | 'capturing';
    invertTouchLook: boolean;
    onInvertTouchLookToggle: () => void;
    onOpenSeatWidget: () => void;
}

const DevViewLayer: React.FC<DevViewLayerProps> = ({
    isViewer,
    streamReady,
    nav,
    env,
    ctrl,
    joystick,
    handleCameraChangeForUi,
    handleNavmeshToggle,
    handleFixedCameraChange,
    handleSceneSwitch,
    allFixedCameras,
    availableScenes,
    viewportCaptureStatus,
    invertTouchLook,
    onInvertTouchLookToggle,
    onOpenSeatWidget,
}) => (
    <>
        <UIControls
            isViewer={isViewer}
            currentCamera={env.currentCamera}
            onCameraChange={handleCameraChangeForUi}
            currentPhysics={env.currentPhysics}
            onPhysicsChange={env.handlePhysicsChange}
            isVisible={streamReady}
            showWeather={env.showWeather}
            onWeatherToggle={env.handleWeatherToggle}
            fogIntensity={env.fogIntensity}
            onFogIntensityChange={env.handleFogIntensityChange}
            movementSpeed={env.movementSpeed}
            onSpeedChange={env.handleSpeedChange}
            cameraHeight={env.cameraHeight}
            onCameraHeightChange={env.handleCameraHeightChange}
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
            onOpenSeatWidget={onOpenSeatWidget}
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
            onInvertTouchLookToggle={onInvertTouchLookToggle}
            usdEditMode={ctrl.usdEditMode}
            onUsdEditToggle={ctrl.handleUsdEditToggle}
        />

        <JoystickWidget isVisible={streamReady && ctrl.controlMode === 'joystick'} position="left" onJoystickChange={joystick.handleJoystickChange} />
        <JoystickWidget isVisible={streamReady && ctrl.controlMode === 'joystick'} position="right" onJoystickChange={joystick.handleLookJoystickChange} />

        <WeatherWidget isVisible={streamReady && env.showWeather} onWeatherChange={env.handleWeatherChange} />

        <EnvironmentalLightWidget
            isVisible={streamReady && env.showEnvironmentalLight}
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
                measureMode={ctrl.measureMode}
                measurePoint1={ctrl.measurePoint1}
                measurePoint2={ctrl.measurePoint2}
                measureResult={ctrl.measureResult}
                onMeasureDistanceClick={ctrl.handleMeasureDistanceClick}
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
                onMarkerNudgeRotate={ctrl.handleMarkerNudgeRotate}
                editOriginalLayer={ctrl.editOriginalLayer}
                onEditOriginalLayerChange={ctrl.setEditOriginalLayer}
                onRemoveMarker={ctrl.handleRemoveMarker}
            />
        )}
    </>
);

export default DevViewLayer;
