import React, { useState, useEffect, useRef } from 'react';
import { PRESET_COST_VALUE, RouteMeasure } from '../streamConstants';

export interface SeatQuery {
    section: string;
    row: string;
    seat: string;
    useWaypoints?: boolean;
}

interface SeatNavigateWidgetProps {
    onClose: () => void;
    onSeatNavigate: (query: SeatQuery) => void;
    activeSeatRouteId: string | null;
    movingToSeatId: string | null;
    onSeatMoveStart: () => void;
    onSeatMoveStop: () => void;
    onSeatTeleport?: (query: SeatQuery) => void;
    accessibilityMode: 'wheelchair' | 'walking';
    routeMeasure?: RouteMeasure;
    routeMeasureEnabled: boolean;
    onRefreshRouteMeasure?: () => void;
    avoidCrowds: boolean;
    avoidNoise: boolean;
    onAvoidCrowdsToggle: () => void;
    onAvoidNoiseToggle: () => void;
}

const SeatNavigateWidget: React.FC<SeatNavigateWidgetProps> = ({
    onClose, onSeatNavigate, activeSeatRouteId, movingToSeatId,
    onSeatMoveStart, onSeatMoveStop, onSeatTeleport, accessibilityMode,
    routeMeasure, routeMeasureEnabled,
    onRefreshRouteMeasure, avoidCrowds, avoidNoise, onAvoidCrowdsToggle, onAvoidNoiseToggle,
}) => {
    const [pos, setPos] = useState({ x: 80, y: 180 });
    const [dragging, setDragging] = useState(false);
    const [section, setSection] = useState('');
    const [row, setRow] = useState('');
    const [seat, setSeat] = useState('');
    const [useWaypoints, setUseWaypoints] = useState(true);
    const dragStartRef = useRef({ mouseX: 0, mouseY: 0, posX: 0, posY: 0 });

    const isWheelchair = accessibilityMode === 'wheelchair';
    const effectiveRow = isWheelchair ? 'WC' : row.trim();
    const isComplete = section.trim() !== '' && effectiveRow !== '' && seat.trim() !== '';

    const buildQuery = (): SeatQuery => ({
        section: section.trim(),
        row: effectiveRow,
        seat: seat.trim(),
        useWaypoints,
    });

    useEffect(() => {
        if (!dragging) return;
        const onMove = (e: PointerEvent) => {
            const { mouseX, mouseY, posX, posY } = dragStartRef.current;
            setPos({ x: posX + (e.clientX - mouseX), y: posY + (e.clientY - mouseY) });
        };
        const onUp = () => setDragging(false);
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
        window.addEventListener('pointercancel', onUp);
        return () => { window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', onUp); window.removeEventListener('pointercancel', onUp); };
    }, [dragging]);

    const onHeaderPointerDown = (e: React.PointerEvent) => {
        if ((e.target as HTMLElement).closest('button') || (e.target as HTMLElement).closest('input')) return;
        (e.target as HTMLElement).setPointerCapture(e.pointerId);
        dragStartRef.current = { mouseX: e.clientX, mouseY: e.clientY, posX: pos.x, posY: pos.y };
        setDragging(true);
    };

    const handleGo = () => {
        if (isComplete) onSeatNavigate(buildQuery());
    };

    const fmt = (n: number) => (n < 10 ? n.toFixed(1) : Math.round(n).toString());
    const isMoving = !!movingToSeatId;
    const hasValidRoute = activeSeatRouteId && !activeSeatRouteId.includes(':');

    const hasMeasure = hasValidRoute && routeMeasureEnabled && routeMeasure?.success && (routeMeasure.distanceMetersBase > 0 || (routeMeasure.distanceMetersActual ?? 0) > 0);
    const hasAnyDelta = hasMeasure && (
        ((routeMeasure?.distanceMetersCrowdDelta ?? 0) > 0.05 || (routeMeasure?.estimatedTimeSecondsCrowdDelta ?? 0) > 0.05) ||
        ((routeMeasure?.distanceMetersSoundDelta ?? 0) > 0.05 || (routeMeasure?.estimatedTimeSecondsSoundDelta ?? 0) > 0.05)
    );
    const hasCrowdDelta = (routeMeasure?.distanceMetersCrowdDelta ?? 0) > 0.05 || (routeMeasure?.estimatedTimeSecondsCrowdDelta ?? 0) > 0.05;
    const hasSoundDelta = (routeMeasure?.distanceMetersSoundDelta ?? 0) > 0.05 || (routeMeasure?.estimatedTimeSecondsSoundDelta ?? 0) > 0.05;

    const inputStyle: React.CSSProperties = {
        width: '100%', padding: '8px 10px', borderRadius: 6,
        border: '1px solid rgba(255,255,255,0.2)', background: 'rgba(0,0,0,0.3)',
        color: '#fff', fontSize: '0.9rem', boxSizing: 'border-box',
    };
    const labelStyle: React.CSSProperties = {
        fontSize: 11, color: 'rgba(255,255,255,0.6)', marginBottom: 3, fontWeight: 600,
    };

    return (
        <div style={{ position: 'absolute', left: pos.x, top: pos.y, zIndex: 1100, width: 320, background: 'rgba(0,0,0,0.75)', borderRadius: 10, color: '#fff', fontSize: 13, backdropFilter: 'blur(12px)', border: '1px solid rgba(255,255,255,0.2)', boxShadow: '0 4px 20px rgba(0,0,0,0.4)', overflow: 'hidden' }}>
            <div role="button" tabIndex={0} onPointerDown={onHeaderPointerDown} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 12px', borderBottom: '1px solid rgba(255,255,255,0.1)', cursor: dragging ? 'grabbing' : 'grab', userSelect: 'none', touchAction: 'none' }} title="Drag to move">
                <strong>Find my seat</strong>
                <button type="button" onClick={onClose} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.7)', cursor: 'pointer', fontSize: 18, padding: '0 4px' }}>{'\u00D7'}</button>
            </div>
            <div style={{ padding: '12px' }}>
                <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
                    <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={labelStyle}>Section</div>
                        <input
                            type="text" placeholder="ex: L" value={section}
                            onChange={(e) => setSection(e.target.value)}
                            onKeyDown={(e) => { if (e.key === 'Enter') handleGo(); }}
                            style={inputStyle}
                        />
                    </div>
                    {!isWheelchair && (
                        <div style={{ flex: 1, minWidth: 0 }}>
                            <div style={labelStyle}>Row</div>
                            <input
                                type="text" placeholder="ex: 8" value={row}
                                onChange={(e) => setRow(e.target.value)}
                                onKeyDown={(e) => { if (e.key === 'Enter') handleGo(); }}
                                style={inputStyle}
                            />
                        </div>
                    )}
                    <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={labelStyle}>Seat</div>
                        <input
                            type="text" placeholder="ex: 14" value={seat}
                            onChange={(e) => setSeat(e.target.value)}
                            onKeyDown={(e) => { if (e.key === 'Enter') handleGo(); }}
                            style={inputStyle}
                        />
                    </div>
                </div>
                {isWheelchair && (
                    <div style={{ fontSize: 11, color: 'rgba(255,255,255,0.45)', marginBottom: 6 }}>
                        Wheelchair mode — row is set to WC automatically
                    </div>
                )}
                <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
                    <button
                        type="button"
                        onClick={() => hasValidRoute ? onSeatNavigate(buildQuery()) : handleGo()}
                        disabled={!hasValidRoute && !isComplete}
                        style={{
                            flex: 1, padding: '8px 14px', borderRadius: 6, fontWeight: 600, fontSize: 13,
                            border: '1px solid rgba(255,255,255,0.3)',
                            background: hasValidRoute ? 'rgba(244,67,54,0.4)' : (isComplete ? 'rgba(76,175,80,0.4)' : 'rgba(76,175,80,0.15)'),
                            color: (hasValidRoute || isComplete) ? '#fff' : 'rgba(255,255,255,0.4)',
                            cursor: (hasValidRoute || isComplete) ? 'pointer' : 'default',
                        }}
                    >
                        {hasValidRoute ? 'Stop' : 'Get directions'}
                    </button>
                    {onSeatTeleport && (
                        <button
                            type="button"
                            onClick={() => { if (isComplete) onSeatTeleport(buildQuery()); }}
                            disabled={!isComplete}
                            style={{
                                flex: 1, padding: '8px 14px', borderRadius: 6, fontWeight: 600, fontSize: 13,
                                border: '1px solid rgba(156,39,176,0.5)',
                                background: isComplete ? 'rgba(156,39,176,0.4)' : 'rgba(156,39,176,0.15)',
                                color: isComplete ? '#fff' : 'rgba(255,255,255,0.4)',
                                cursor: isComplete ? 'pointer' : 'default',
                            }}
                            title="Teleport directly to this seat"
                        >
                            Teleport me there
                        </button>
                    )}
                </div>
                {activeSeatRouteId && (
                    <div style={{ fontSize: '0.8rem', color: activeSeatRouteId.includes(':') ? '#ff6b6b' : 'rgba(255,255,255,0.8)', marginBottom: 6 }}>
                        {activeSeatRouteId.startsWith('not_found:') ? `Seat ${activeSeatRouteId.replace('not_found:', '')} does not exist` :
                         activeSeatRouteId.startsWith('not_available:') ? `Seat ${activeSeatRouteId.replace('not_available:', '')} is not available` :
                         activeSeatRouteId.startsWith('unreachable:') ? `Seat ${activeSeatRouteId.replace('unreachable:', '')} is unreachable — no walkable path found` :
                         `Route to seat ${activeSeatRouteId}`}
                    </div>
                )}
                {hasMeasure && (
                    <div style={{ fontSize: '0.8rem', color: 'rgba(255,255,255,0.7)', marginBottom: 4 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                            <span>{fmt(routeMeasure!.distanceMetersBase)} m {'\u00B7'} ~{fmt(routeMeasure!.estimatedTimeSecondsBase)} s</span>
                            {onRefreshRouteMeasure && <button type="button" onClick={onRefreshRouteMeasure} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.7)', cursor: 'pointer', fontSize: 14 }} title="Recalculate">{'\u21BB'}</button>}
                        </div>
                        {hasAnyDelta && (
                            <div style={{ fontSize: '0.75rem', color: 'rgba(255,255,255,0.5)', marginTop: 2 }}>
                                ({[
                                    hasCrowdDelta ? `crowd: +${fmt(routeMeasure!.distanceMetersCrowdDelta!)} m, +${fmt(routeMeasure!.estimatedTimeSecondsCrowdDelta!)} s` : null,
                                    hasSoundDelta ? `sound: +${fmt(routeMeasure!.distanceMetersSoundDelta!)} m, +${fmt(routeMeasure!.estimatedTimeSecondsSoundDelta!)} s` : null,
                                ].filter(Boolean).join(', ')})
                            </div>
                        )}
                    </div>
                )}
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 6, marginBottom: 4, cursor: 'pointer', fontSize: 11, color: 'rgba(255,255,255,0.6)' }}>
                    <input
                        type="checkbox"
                        checked={useWaypoints}
                        onChange={() => setUseWaypoints(!useWaypoints)}
                        style={{ accentColor: '#4caf50' }}
                    />
                    Use corridor waypoints
                </label>
                <div style={{ display: 'flex', gap: 6, marginBottom: hasValidRoute ? 4 : 0, marginTop: 4 }}>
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
                {hasValidRoute && (
                    <button type="button" onClick={() => isMoving ? onSeatMoveStop() : onSeatMoveStart()} style={{ marginTop: 8, width: '100%', padding: '8px 12px', borderRadius: 8, border: 'none', cursor: 'pointer', fontSize: 13, fontWeight: 600, color: '#fff', background: isMoving ? 'rgba(244,67,54,0.7)' : 'rgba(76,175,80,0.7)' }}>
                        {isMoving ? '\u23F9 Stop moving' : `\uD83D\uDEB6 Move to seat ${activeSeatRouteId}`}
                    </button>
                )}
            </div>
        </div>
    );
};

export default SeatNavigateWidget;
