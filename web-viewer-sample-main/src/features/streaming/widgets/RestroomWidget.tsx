import React, { useState, useCallback } from 'react';
import { PRESET_COST_VALUE } from '../messaging';
import type { PoiResult } from '../types';
import PoiRoutesWidget from './PoiRoutesWidget';

const RESTROOM_FILTERS = [
    { key: 'accessible', label: 'Accessible', icon: '\u267F' },
    { key: 'baby_care', label: 'Baby care', icon: '\uD83C\uDF7C' },
    { key: 'men', label: 'Men', icon: '\uD83D\uDEB9' },
    { key: 'women', label: 'Women', icon: '\uD83D\uDEBA' },
] as const;

const ICON_BY_PREFIX: Record<string, string> = {
    toilet_accessible_: '\u267F',
    toilet_baby_: '\uD83C\uDF7C',
    toilet_men_: '\uD83D\uDEB9',
    toilet_women_: '\uD83D\uDEBA',
};

function restroomIcon(r: PoiResult, _i: number): string {
    const ref = typeof r.poiRef === 'string' ? r.poiRef : '';
    const name = ref.replace(/^.*\//, '');
    for (const [prefix, icon] of Object.entries(ICON_BY_PREFIX)) {
        if (name.startsWith(prefix)) return icon;
    }
    return '\uD83D\uDEBB';
}

function restroomLabel(r: PoiResult, i: number): string {
    const ref = typeof r.poiRef === 'string' ? r.poiRef : '';
    const name = ref ? ref.replace(/^.*\//, '') : (r.poiId || `Restroom ${i + 1}`);
    return name
        .replace(/^toilet_/, '')
        .replace(/_/g, ' ')
        .replace(/\b\w/g, (c) => c.toUpperCase());
}

interface RestroomWidgetProps {
    results: PoiResult[];
    activeRouteId: string | null;
    movingToId: string | null;
    onClose: () => void;
    onRefresh: (filters: string[]) => void;
    onItemClick: (primPath: string, itemKey: string) => void;
    onMoveStart: () => void;
    onMoveStop: () => void;
    onTeleport?: (primPath: string, itemKey: string) => void;
    onFilterChange: (filters: string[]) => void;
    avoidCrowds: boolean;
    avoidNoise: boolean;
    onAvoidCrowdsToggle: () => void;
    onAvoidNoiseToggle: () => void;
}

const RestroomWidget: React.FC<RestroomWidgetProps> = ({
    results, activeRouteId, movingToId,
    onClose, onRefresh, onItemClick, onMoveStart, onMoveStop, onTeleport,
    onFilterChange, avoidCrowds, avoidNoise, onAvoidCrowdsToggle, onAvoidNoiseToggle,
}) => {
    const [activeFilters, setActiveFilters] = useState<string[]>([]);

    const toggleFilter = useCallback((key: string) => {
        setActiveFilters((prev) => {
            const next = prev.includes(key)
                ? prev.filter((k) => k !== key)
                : [...prev, key];
            onFilterChange(next);
            return next;
        });
    }, [onFilterChange]);

    const filterButtons = (
        <>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 6 }}>
                {RESTROOM_FILTERS.map((f) => {
                    const isActive = activeFilters.includes(f.key);
                    return (
                        <button
                            key={f.key}
                            onClick={() => toggleFilter(f.key)}
                            style={{
                                display: 'flex',
                                alignItems: 'center',
                                gap: 4,
                                padding: '4px 10px',
                                borderRadius: 16,
                                border: isActive
                                    ? '1px solid rgba(76, 175, 80, 0.6)'
                                    : '1px solid rgba(255,255,255,0.25)',
                                background: isActive
                                    ? 'rgba(76, 175, 80, 0.25)'
                                    : 'rgba(255,255,255,0.08)',
                                color: '#fff',
                                cursor: 'pointer',
                                fontSize: 12,
                                fontWeight: isActive ? 600 : 400,
                                transition: 'all 0.15s',
                            }}
                        >
                            <span>{f.icon}</span>
                            <span>{f.label}</span>
                        </button>
                    );
                })}
            </div>
            <div style={{ display: 'flex', gap: 6 }}>
                <button
                    type="button"
                    onClick={onAvoidCrowdsToggle}
                    style={{
                        flex: 1, padding: '5px 8px', borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: 'pointer',
                        border: avoidCrowds ? '1px solid rgba(255,152,0,0.6)' : '1px solid rgba(255,255,255,0.2)',
                        background: avoidCrowds ? 'rgba(255,152,0,0.25)' : 'rgba(255,255,255,0.08)',
                        color: avoidCrowds ? '#ffcc80' : 'rgba(255,255,255,0.6)',
                    }}
                    title={avoidCrowds ? 'Disable crowd avoidance (reset camera area costs to 1)' : `Enable crowd avoidance (set camera area costs to ${PRESET_COST_VALUE})`}
                >
                    {avoidCrowds ? '\u2713 Avoid crowds' : 'Avoid crowds'}
                </button>
                <button
                    type="button"
                    onClick={onAvoidNoiseToggle}
                    style={{
                        flex: 1, padding: '5px 8px', borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: 'pointer',
                        border: avoidNoise ? '1px solid rgba(33,150,243,0.6)' : '1px solid rgba(255,255,255,0.2)',
                        background: avoidNoise ? 'rgba(33,150,243,0.25)' : 'rgba(255,255,255,0.08)',
                        color: avoidNoise ? '#90caf9' : 'rgba(255,255,255,0.6)',
                    }}
                    title={avoidNoise ? 'Disable noise avoidance (reset sound area costs to 1)' : `Enable noise avoidance (set sound area costs to ${PRESET_COST_VALUE})`}
                >
                    {avoidNoise ? '\u2713 Avoid noise' : 'Avoid noise'}
                </button>
            </div>
        </>
    );

    return (
        <PoiRoutesWidget
            title="Restrooms"
            results={results}
            activeRouteId={activeRouteId}
            movingToId={movingToId}
            onClose={onClose}
            onRefresh={() => onRefresh(activeFilters)}
            onItemClick={onItemClick}
            onMoveStart={onMoveStart}
            onMoveStop={onMoveStop}
            onTeleport={onTeleport}
            headerExtra={filterButtons}
            itemIcon={restroomIcon}
            itemLabel={restroomLabel}
            emptyText="No restrooms found. Calculating\u2026"
        />
    );
};

export default RestroomWidget;
