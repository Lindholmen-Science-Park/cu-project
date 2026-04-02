import React from 'react';
import type { AppMode } from '../../context/AppModeContext';
import type { useNavigationHandlers } from './hooks/navigationHandlers';
import type { useEnvironmentHandlers } from './hooks/useEnvironmentHandlers';
import ExitsWidget from './widgets/ExitsWidget';
import RestroomWidget from './widgets/RestroomWidget';
import QuietZoneWidget from './widgets/QuietZoneWidget';
import SeatNavigateWidget from './widgets/SeatNavigateWidget';
import CameraPathfindingWidget from './widgets/CameraPathfindingWidget';
import SoundCostWidget from './widgets/SoundCostWidget';
import OsmNavigateWidget from './widgets/OsmNavigateWidget';

interface SharedWidgetLayerProps {
    nav: ReturnType<typeof useNavigationHandlers>;
    env: ReturnType<typeof useEnvironmentHandlers>;
    appMode: AppMode;
    seatArrivalCelebrationVisible: boolean;
    seatPanelStickyOpen: boolean;
    closeSeatPanel: () => void;
    seatStreamOverlayActive: boolean;
    seatForceExpandSignal: number;
    seatPanelDraft: { section: string; row: string; seat: string };
    onSeatPanelDraftChange: (draft: { section: string; row: string; seat: string }) => void;
}

const SharedWidgetLayer: React.FC<SharedWidgetLayerProps> = ({
    nav,
    env,
    appMode,
    seatArrivalCelebrationVisible,
    seatPanelStickyOpen,
    closeSeatPanel,
    seatStreamOverlayActive,
    seatForceExpandSignal,
    seatPanelDraft,
    onSeatPanelDraftChange,
}) => {
    if (seatArrivalCelebrationVisible) return null;

    return (
        <>
            {nav.exitsWidgetOpen && (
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

            {nav.restroomWidgetOpen && (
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

            {nav.quietZoneWidgetOpen && (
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

            {(nav.seatWidgetOpen || seatPanelStickyOpen) && (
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
                    onDraftChange={onSeatPanelDraftChange}
                />
            )}

            {env.cameraPathfindingWidgetOpen && (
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

            {env.soundCostWidgetOpen && (env.soundAreasVisible || env.soundDataCalcActive) && (
                <SoundCostWidget
                    onClose={() => env.setSoundCostWidgetOpen(false)}
                    soundCosts={env.soundCosts}
                    onSoundCostChange={env.handleSoundCostChange}
                    soundDataCalcActive={env.soundDataCalcActive}
                    soundDataCalcBaking={env.soundDataCalcBaking}
                    onSoundDataCalcToggle={env.handleSoundDataCalcToggle}
                />
            )}

            {nav.osmNavigateOpen && (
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
        </>
    );
};

export default SharedWidgetLayer;
