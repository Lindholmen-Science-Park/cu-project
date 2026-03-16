import React, { useMemo } from 'react';
import { ExitResult, PoiResult } from '../streamConstants';
import PoiRoutesWidget from './PoiRoutesWidget';

interface ExitsWidgetProps {
    results: ExitResult[];
    activeExitRouteId: string | null;
    movingToExitId: string | null;
    onClose: () => void;
    onRefresh: () => void;
    onExitClick: (exitRef: string, exitId: string) => void;
    onExitMoveStart: () => void;
    onExitMoveStop: () => void;
    onTeleport?: (primPath: string, itemKey: string) => void;
}

function exitToPoiResult(r: ExitResult): PoiResult {
    return {
        poiRef: r.exitRef,
        poiId: r.exitId,
        success: r.success,
        error: r.error,
        distanceMetersBase: r.distanceMetersBase,
        estimatedTimeSecondsBase: r.estimatedTimeSecondsBase,
        distanceMetersActual: r.distanceMetersActual,
        estimatedTimeSecondsActual: r.estimatedTimeSecondsActual,
    };
}

const exitIcon = (_r: PoiResult, i: number) => (i === 0 ? '\uD83D\uDFE2' : '\uD83D\uDEAA');

const ExitsWidget: React.FC<ExitsWidgetProps> = ({
    results, activeExitRouteId, movingToExitId,
    onClose, onRefresh, onExitClick, onExitMoveStart, onExitMoveStop, onTeleport,
}) => {
    const poiResults = useMemo(() => results.map(exitToPoiResult), [results]);

    return (
        <PoiRoutesWidget
            title="Nearest exits (top 5)"
            results={poiResults}
            activeRouteId={activeExitRouteId}
            movingToId={movingToExitId}
            onClose={onClose}
            onRefresh={onRefresh}
            onItemClick={onExitClick}
            onMoveStart={onExitMoveStart}
            onMoveStop={onExitMoveStop}
            onTeleport={onTeleport}
            itemIcon={exitIcon}
        />
    );
};

export default ExitsWidget;
