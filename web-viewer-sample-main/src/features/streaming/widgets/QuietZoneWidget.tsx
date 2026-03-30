import React from 'react';
import { PoiResult } from '../streamConstants';
import PoiRoutesWidget from './PoiRoutesWidget';

interface QuietZoneWidgetProps {
    results: PoiResult[];
    activeRouteId: string | null;
    movingToId: string | null;
    onClose: () => void;
    onRefresh: () => void;
    onItemClick: (primPath: string, itemKey: string) => void;
    onMoveStart: () => void;
    onMoveStop: () => void;
    onTeleport?: (primPath: string, itemKey: string) => void;
    accessibilityMode?: 'wheelchair' | 'walking';
}

function quietZoneLabel(r: PoiResult, i: number): string {
    const ref = typeof r.poiRef === 'string' ? r.poiRef : '';
    const name = ref ? ref.replace(/^.*\//, '') : (r.poiId || `Quiet zone ${i + 1}`);
    return name
        .replace(/^quiet_zone_/, 'Quiet zone ')
        .replace(/_/g, ' ')
        .trim();
}

const quietZoneIcon = (_r: PoiResult, i: number) => (i === 0 ? '\uD83D\uDFE2' : '\uD83E\uDDD8');

const QuietZoneWidget: React.FC<QuietZoneWidgetProps> = ({
    results, activeRouteId, movingToId,
    onClose, onRefresh, onItemClick, onMoveStart, onMoveStop, onTeleport,
    accessibilityMode = 'walking',
}) => {
    return (
        <PoiRoutesWidget
            title="Quiet zones"
            results={results}
            activeRouteId={activeRouteId}
            movingToId={movingToId}
            onClose={onClose}
            onRefresh={onRefresh}
            onItemClick={onItemClick}
            onMoveStart={onMoveStart}
            onMoveStop={onMoveStop}
            onTeleport={onTeleport}
            itemIcon={quietZoneIcon}
            itemLabel={quietZoneLabel}
            emptyText="No quiet zones found. Calculating\u2026"
            hideUnreachable={accessibilityMode === 'wheelchair'}
        />
    );
};

export default QuietZoneWidget;
