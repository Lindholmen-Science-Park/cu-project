import React, { useState, useCallback } from 'react';
import { PoiResult } from '../streamConstants';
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
    onFilterChange: (filters: string[]) => void;
}

const RestroomWidget: React.FC<RestroomWidgetProps> = ({
    results, activeRouteId, movingToId,
    onClose, onRefresh, onItemClick, onMoveStart, onMoveStop,
    onFilterChange,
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
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 4 }}>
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
            headerExtra={filterButtons}
            itemIcon={restroomIcon}
            itemLabel={restroomLabel}
            emptyText="No restrooms found. Calculating\u2026"
        />
    );
};

export default RestroomWidget;
