import React from 'react';
import { PRESET_COST_VALUE } from '../../../streamConstants';

interface AvoidanceTogglesProps {
    avoidCrowds: boolean;
    avoidNoise: boolean;
    onAvoidCrowdsToggle: () => void;
    onAvoidNoiseToggle: () => void;
    useWaypoints: boolean;
    onUseWaypointsToggle: () => void;
    hasValidRoute: boolean;
    isMoving: boolean;
    activeSeatRouteId: string | null;
    onMoveStart: () => void;
    onMoveStop: () => void;
    moveDisabled: boolean;
}

const AvoidanceToggles: React.FC<AvoidanceTogglesProps> = ({
    avoidCrowds,
    avoidNoise,
    onAvoidCrowdsToggle,
    onAvoidNoiseToggle,
    useWaypoints,
    onUseWaypointsToggle,
    hasValidRoute,
    isMoving,
    activeSeatRouteId,
    onMoveStart,
    onMoveStop,
    moveDisabled,
}) => (
    <>
        <label className="seat-panel-default__checkbox-label">
            <input
                type="checkbox"
                checked={useWaypoints}
                onChange={onUseWaypointsToggle}
                className="seat-panel-default__checkbox"
            />
            Use corridor waypoints
        </label>
        <div className="seat-panel-default__toggle-row">
            <button
                type="button"
                onClick={onAvoidCrowdsToggle}
                className={`seat-panel-default__toggle${avoidCrowds ? ' seat-panel-default__toggle--crowd-on' : ''}`}
                title={
                    avoidCrowds
                        ? 'Disable crowd avoidance (reset camera area costs to 1)'
                        : `Enable crowd avoidance (set camera area costs to ${PRESET_COST_VALUE})`
                }
            >
                {avoidCrowds ? '\u2713 Avoid crowds' : 'Avoid crowds'}
            </button>
            <button
                type="button"
                onClick={onAvoidNoiseToggle}
                className={`seat-panel-default__toggle${avoidNoise ? ' seat-panel-default__toggle--noise-on' : ''}`}
                title={
                    avoidNoise
                        ? 'Disable noise avoidance (reset sound area costs to 1)'
                        : `Enable noise avoidance (set sound area costs to ${PRESET_COST_VALUE})`
                }
            >
                {avoidNoise ? '\u2713 Avoid noise' : 'Avoid noise'}
            </button>
        </div>
        {hasValidRoute && (
            <button
                type="button"
                onClick={() => {
                    if (isMoving) onMoveStop();
                    else onMoveStart();
                }}
                disabled={moveDisabled}
                className={`seat-panel-default__move-btn ${isMoving ? 'seat-panel-default__move-btn--stop' : 'seat-panel-default__move-btn--go'}`}
            >
                {isMoving ? '\u23F9 Stop moving' : `\uD83D\uDEB6 Move to seat ${activeSeatRouteId}`}
            </button>
        )}
    </>
);

export default AvoidanceToggles;
