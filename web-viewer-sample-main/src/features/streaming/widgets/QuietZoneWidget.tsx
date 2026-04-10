import React from 'react';
import type { PoiResult } from '../types';
import { useNavigation, useAppUI } from '../contexts';
import PoiRoutesWidget from './PoiRoutesWidget';

function quietZoneLabel(r: PoiResult, i: number): string {
    const ref = typeof r.poiRef === 'string' ? r.poiRef : '';
    const name = ref ? ref.replace(/^.*\//, '') : (r.poiId || `Quiet zone ${i + 1}`);
    return name
        .replace(/^quiet_zone_/, 'Quiet zone ')
        .replace(/_/g, ' ')
        .trim();
}

const quietZoneIcon = (_r: PoiResult, i: number) => (i === 0 ? '\uD83D\uDFE2' : '\uD83E\uDDD8');

const QuietZoneWidget: React.FC = () => {
    const nav = useNavigation();
    const appUI = useAppUI();

    if (appUI.seatArrivalCelebrationVisible) return null;
    if (!nav.quietZoneWidgetOpen) return null;

    return (
        <PoiRoutesWidget
            title="Quiet zones"
            results={nav.quietZoneResults}
            activeRouteId={nav.activeQuietZoneRouteId}
            movingToId={nav.movingToQuietZoneId}
            onClose={nav.handleQuietZoneWidgetClose}
            onRefresh={nav.handleQuietZoneWidgetRefresh}
            onItemClick={nav.handleQuietZoneClick}
            onMoveStart={nav.handleQuietZoneMoveStart}
            onMoveStop={nav.handleQuietZoneMoveStop}
            onTeleport={nav.handlePoiTeleport}
            itemIcon={quietZoneIcon}
            itemLabel={quietZoneLabel}
            emptyText="No quiet zones found. Calculating\u2026"
            hideUnreachable={nav.navmeshMode === 'wheelchair'}
        />
    );
};

export default QuietZoneWidget;
