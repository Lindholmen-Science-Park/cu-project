import React, { useState, useEffect, useRef } from 'react';
import { ExitResult } from '../streamConstants';

interface ExitsWidgetProps {
    results: ExitResult[];
    activeExitRouteId: string | null;
    movingToExitId: string | null;
    onClose: () => void;
    onRefresh: () => void;
    onExitClick: (exitRef: string, exitId: string) => void;
    onExitMoveStart: () => void;
    onExitMoveStop: () => void;
}

const ExitsWidget: React.FC<ExitsWidgetProps> = ({
    results, activeExitRouteId, movingToExitId,
    onClose, onRefresh, onExitClick, onExitMoveStart, onExitMoveStop,
}) => {
    const [pos, setPos] = useState({ x: 80, y: 60 });
    const [dragging, setDragging] = useState(false);
    const [hoveredId, setHoveredId] = useState<string | null>(null);
    const dragStartRef = useRef({ mouseX: 0, mouseY: 0, posX: 0, posY: 0 });

    useEffect(() => {
        if (!dragging) return;
        const onMove = (e: MouseEvent) => {
            const { mouseX, mouseY, posX, posY } = dragStartRef.current;
            setPos({
                x: posX + (e.clientX - mouseX),
                y: posY + (e.clientY - mouseY),
            });
        };
        const onUp = () => setDragging(false);
        window.addEventListener('mousemove', onMove);
        window.addEventListener('mouseup', onUp);
        return () => {
            window.removeEventListener('mousemove', onMove);
            window.removeEventListener('mouseup', onUp);
        };
    }, [dragging]);

    const onHeaderMouseDown = (e: React.MouseEvent) => {
        if ((e.target as HTMLElement).closest('button')) return;
        dragStartRef.current = { mouseX: e.clientX, mouseY: e.clientY, posX: pos.x, posY: pos.y };
        setDragging(true);
    };

    const fmt = (n: number) => (n < 10 ? n.toFixed(1) : Math.round(n).toString());
    const isMoving = !!movingToExitId;

    return (
        <div
            style={{
                position: 'absolute',
                left: pos.x,
                top: pos.y,
                zIndex: 1100,
                minWidth: 240,
                maxWidth: 340,
                maxHeight: '70vh',
                overflow: 'auto',
                background: 'rgba(0,0,0,0.75)',
                borderRadius: 10,
                color: '#fff',
                fontSize: 13,
                backdropFilter: 'blur(12px)',
                border: '1px solid rgba(255,255,255,0.2)',
                boxShadow: '0 4px 20px rgba(0,0,0,0.4)',
            }}
        >
            <div
                role="button"
                tabIndex={0}
                onMouseDown={onHeaderMouseDown}
                style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    padding: '10px 12px',
                    borderBottom: '1px solid rgba(255,255,255,0.1)',
                    cursor: dragging ? 'grabbing' : 'grab',
                    userSelect: 'none',
                }}
                title="Drag to move"
            >
                <strong>Nearest exits (top 5)</strong>
                <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                    <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); onRefresh(); }}
                        title="Recalculate routes"
                        style={{
                            background: 'none',
                            border: 'none',
                            color: 'rgba(255,255,255,0.8)',
                            cursor: 'pointer',
                            fontSize: 16,
                            padding: '2px 4px',
                            lineHeight: 1,
                        }}
                    >
                        {'\u21BB'}
                    </button>
                    <button
                        type="button"
                        onClick={onClose}
                        style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.7)', cursor: 'pointer', fontSize: 18, padding: '0 4px' }}
                    >
                        {'\u00D7'}
                    </button>
                </span>
            </div>
            <div style={{ padding: '8px 12px 12px' }}>
                {results.length === 0 ? (
                    <div style={{ color: 'rgba(255,255,255,0.6)' }}>No results yet. Calculating\u2026</div>
                ) : (
                    <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
                        {results.map((r, i) => {
                            const exitPrimPath = typeof r.exitRef === 'string' ? r.exitRef : '';
                            const label = exitPrimPath ? exitPrimPath.replace(/^.*\//, '') : (r.exitId || `Exit ${i + 1}`);
                            const exitKey = r.exitId || exitPrimPath || `exit_${i}`;
                            const isActive = activeExitRouteId === exitKey;
                            const isHovered = hoveredId === exitKey;
                            return (
                                <li
                                    key={exitKey}
                                    onMouseEnter={() => setHoveredId(exitKey)}
                                    onMouseLeave={() => setHoveredId(null)}
                                    onClick={() => {
                                        if (r.success && exitPrimPath) {
                                            onExitClick(exitPrimPath, exitKey);
                                        }
                                    }}
                                    style={{
                                        padding: '8px 10px',
                                        margin: '2px 0',
                                        borderRadius: 6,
                                        borderBottom: 'none',
                                        cursor: r.success ? 'pointer' : 'default',
                                        background: isActive
                                            ? 'rgba(76, 175, 80, 0.25)'
                                            : isHovered
                                                ? 'rgba(255,255,255,0.1)'
                                                : 'transparent',
                                        border: isActive
                                            ? '1px solid rgba(76, 175, 80, 0.5)'
                                            : '1px solid transparent',
                                        transition: 'background 0.15s, border-color 0.15s',
                                    }}
                                >
                                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                        <span style={{ fontSize: 15 }}>{i === 0 ? '\uD83D\uDFE2' : '\uD83D\uDEAA'}</span>
                                        <span style={{ fontWeight: isActive ? 600 : 500 }}>{label}</span>
                                        {isActive && <span style={{ fontSize: 10, color: 'rgba(76,175,80,0.9)', marginLeft: 'auto' }}>ROUTE ACTIVE</span>}
                                    </div>
                                    {r.success ? (
                                        <div style={{ color: 'rgba(255,255,255,0.85)', marginTop: 3, marginLeft: 21 }}>
                                            {fmt(r.distanceMetersActual ?? r.distanceMetersBase)} m {'\u00B7'} ~{fmt(r.estimatedTimeSecondsActual ?? r.estimatedTimeSecondsBase)} s
                                        </div>
                                    ) : (
                                        <div style={{ color: '#ff8a80', marginTop: 3, marginLeft: 21 }}>{r.error || 'Path failed'}</div>
                                    )}
                                </li>
                            );
                        })}
                    </ul>
                )}

                {activeExitRouteId && (
                    <button
                        onClick={(e) => {
                            e.stopPropagation();
                            if (isMoving) onExitMoveStop();
                            else onExitMoveStart();
                        }}
                        style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            gap: 6,
                            width: '100%',
                            marginTop: 10,
                            padding: '8px 12px',
                            borderRadius: 8,
                            border: 'none',
                            cursor: 'pointer',
                            fontSize: 13,
                            fontWeight: 600,
                            color: '#fff',
                            background: isMoving
                                ? 'rgba(244, 67, 54, 0.7)'
                                : 'rgba(76, 175, 80, 0.7)',
                            transition: 'background 0.2s',
                        }}
                    >
                        <span>{isMoving ? '\u23F9' : '\uD83D\uDEB6'}</span>
                        <span>{isMoving ? 'Stop moving' : `Move to ${activeExitRouteId.replace(/^.*\//, '')}`}</span>
                    </button>
                )}
            </div>
        </div>
    );
};

export default ExitsWidget;
