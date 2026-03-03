/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 *
 * NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
 * property and proprietary rights in and to this material, related
 * documentation and any modifications thereto. Any use, reproduction,
 * disclosure or distribution of this material and related documentation
 * without an express license agreement from NVIDIA CORPORATION or
 * its affiliates is strictly prohibited.
 */
import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';

// Debounce delay for traffic slider (ms) - reduces message flood when dragging
const TRAFFIC_SLIDER_DEBOUNCE_MS = 150;
// Throttle joystick input messages to avoid flooding WebRTC (ms)
const JOYSTICK_INPUT_THROTTLE_MS = 33; // ~30 Hz
import AppStream from './AppStream';
import { AppProps } from './Window';
import StreamConfig from '../../config/stream.config.json';
import { CameraType, PhysicsState } from '../camera/CameraControls';
import UIControls, { ControlMode, NavigationSpot, InteractionPointDef, InteractionBehavior } from '../ui/UIControls';
import { playTriggerSound } from '../ui/triggerSounds';
import JoystickWidget from '../ui/JoystickWidget';
import WeatherWidget from '../environment/WeatherWidget';
import EnvironmentalLightWidget from '../environment/EnvironmentalLightWidget';
import { WeatherData } from '../environment/WeatherService';
import { InteractionBoxesOverlay, UiInteractionBoxesUpdate } from '../ui/interactionBoxes/InteractionBoxesOverlay';

// Extend the Window interface to include AppStreamer
declare global {
    interface Window {
        AppStreamer?: any;
    }
}

// Debug flag to control logging verbosity
const DEBUG_VERBOSE = false; // Set to true for full debug logging

// Utility function to filter out verbose streaming messages
const shouldLogEvent = (event: any): boolean => {
    if (!event || typeof event !== 'object') return false;
    
    // If debug verbose is enabled, log everything
    if (DEBUG_VERBOSE) return true;
    
    // Skip verbose streaming library debug messages
    if (event.type === 'info' && event.title === 'unknown' && event.status === 100) {
        return false;
    }
    
    // Skip other verbose streaming messages
    if (event.type === 'info' && event.detail && typeof event.detail === 'string') {
        // Skip messages with streaming library debug patterns
        if (event.detail.includes('##[') || (event.detail.includes('{') && event.detail.includes('}'))) {
            return false;
        }
    }
    
    // Skip high-frequency per-frame update events
    if (event.event_type === 'uiInteractionBoxesUpdate') {
        return false;
    }

    // Only log important events
    return !!(event.event_type || event.action || event.type === 'error');
};

/** Draggable routes-to-exits widget with hover highlight, click-to-route, and automove */
const ExitsWidget: React.FC<{
    results: Array<{
        exitRef: string | number[];
        exitId: string;
        success: boolean;
        error?: string;
        distanceMetersBase: number;
        estimatedTimeSecondsBase: number;
        distanceMetersActual: number;
        estimatedTimeSecondsActual: number;
    }>;
    activeExitRouteId: string | null;
    movingToExitId: string | null;
    onClose: () => void;
    onRefresh: () => void;
    onExitClick: (exitRef: string, exitId: string) => void;
    onExitMoveStart: () => void;
    onExitMoveStop: () => void;
}> = ({ results, activeExitRouteId, movingToExitId, onClose, onRefresh, onExitClick, onExitMoveStart, onExitMoveStop }) => {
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
                        ↻
                    </button>
                    <button
                        type="button"
                        onClick={onClose}
                        style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.7)', cursor: 'pointer', fontSize: 18, padding: '0 4px' }}
                    >
                        ×
                    </button>
                </span>
            </div>
            <div style={{ padding: '8px 12px 12px' }}>
                {results.length === 0 ? (
                    <div style={{ color: 'rgba(255,255,255,0.6)' }}>No results yet. Calculating…</div>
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
                                        <span style={{ fontSize: 15 }}>{i === 0 ? '🟢' : '🚪'}</span>
                                        <span style={{ fontWeight: isActive ? 600 : 500 }}>{label}</span>
                                        {isActive && <span style={{ fontSize: 10, color: 'rgba(76,175,80,0.9)', marginLeft: 'auto' }}>ROUTE ACTIVE</span>}
                                    </div>
                                    {r.success ? (
                                        <div style={{ color: 'rgba(255,255,255,0.85)', marginTop: 3, marginLeft: 21 }}>
                                            {fmt(r.distanceMetersActual ?? r.distanceMetersBase)} m · ~{fmt(r.estimatedTimeSecondsActual ?? r.estimatedTimeSecondsBase)} s
                                        </div>
                                    ) : (
                                        <div style={{ color: '#ff8a80', marginTop: 3, marginLeft: 21 }}>{r.error || 'Path failed'}</div>
                                    )}
                                </li>
                            );
                        })}
                    </ul>
                )}

                {/* Auto-move button inside widget when a route is active */}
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
                        <span>{isMoving ? '⏹' : '🚶'}</span>
                        <span>{isMoving ? 'Stop moving' : `Move to ${activeExitRouteId.replace(/^.*\//, '')}`}</span>
                    </button>
                )}
            </div>
        </div>
    );
};

/** Preset cost value applied when "Avoid crowds" / "Avoid noise" toggles are active */
const PRESET_COST_VALUE = 5;

/** Draggable seat navigation widget: input seat number, Go/Stop, status, optional route measure, preset toggles */
const SeatNavigateWidget: React.FC<{
    onClose: () => void;
    onSeatNavigate: (seatNumber: string) => void;
    activeSeatRouteId: string | null;
    movingToSeatId: string | null;
    onSeatMoveStart: () => void;
    onSeatMoveStop: () => void;
    routeMeasure?: {
        success: boolean;
        distanceMetersBase: number;
        estimatedTimeSecondsBase: number;
        distanceMetersActual?: number;
        estimatedTimeSecondsActual?: number;
        distanceMetersCrowdDelta?: number;
        estimatedTimeSecondsCrowdDelta?: number;
        distanceMetersSoundDelta?: number;
        estimatedTimeSecondsSoundDelta?: number;
    };
    routeMeasureEnabled: boolean;
    onRefreshRouteMeasure?: () => void;
    avoidCrowds: boolean;
    avoidNoise: boolean;
    onAvoidCrowdsToggle: () => void;
    onAvoidNoiseToggle: () => void;
}> = ({ onClose, onSeatNavigate, activeSeatRouteId, movingToSeatId, onSeatMoveStart, onSeatMoveStop, routeMeasure, routeMeasureEnabled, onRefreshRouteMeasure, avoidCrowds, avoidNoise, onAvoidCrowdsToggle, onAvoidNoiseToggle }) => {
    const [pos, setPos] = useState({ x: 80, y: 180 });
    const [dragging, setDragging] = useState(false);
    const [seatInput, setSeatInput] = useState('');
    const dragStartRef = useRef({ mouseX: 0, mouseY: 0, posX: 0, posY: 0 });

    useEffect(() => {
        if (!dragging) return;
        const onMove = (e: MouseEvent) => {
            const { mouseX, mouseY, posX, posY } = dragStartRef.current;
            setPos({ x: posX + (e.clientX - mouseX), y: posY + (e.clientY - mouseY) });
        };
        const onUp = () => setDragging(false);
        window.addEventListener('mousemove', onMove);
        window.addEventListener('mouseup', onUp);
        return () => { window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp); };
    }, [dragging]);

    const onHeaderMouseDown = (e: React.MouseEvent) => {
        if ((e.target as HTMLElement).closest('button') || (e.target as HTMLElement).closest('input')) return;
        dragStartRef.current = { mouseX: e.clientX, mouseY: e.clientY, posX: pos.x, posY: pos.y };
        setDragging(true);
    };

    const handleGo = () => {
        const trimmed = seatInput.trim();
        if (trimmed) onSeatNavigate(trimmed);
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

    return (
        <div style={{ position: 'absolute', left: pos.x, top: pos.y, zIndex: 1100, minWidth: 260, maxWidth: 340, background: 'rgba(0,0,0,0.75)', borderRadius: 10, color: '#fff', fontSize: 13, backdropFilter: 'blur(12px)', border: '1px solid rgba(255,255,255,0.2)', boxShadow: '0 4px 20px rgba(0,0,0,0.4)' }}>
            <div role="button" tabIndex={0} onMouseDown={onHeaderMouseDown} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 12px', borderBottom: '1px solid rgba(255,255,255,0.1)', cursor: dragging ? 'grabbing' : 'grab', userSelect: 'none' }} title="Drag to move">
                <strong>Navigate to seat</strong>
                <button type="button" onClick={onClose} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.7)', cursor: 'pointer', fontSize: 18, padding: '0 4px' }}>×</button>
            </div>
            <div style={{ padding: '12px' }}>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8 }}>
                    <input
                        type="text"
                        placeholder="Seat number (e.g. 5432)"
                        value={seatInput}
                        onChange={(e) => setSeatInput(e.target.value)}
                        onKeyDown={(e) => { if (e.key === 'Enter') handleGo(); }}
                        style={{ flex: 1, padding: '8px 10px', borderRadius: 6, border: '1px solid rgba(255,255,255,0.2)', background: 'rgba(0,0,0,0.3)', color: '#fff', fontSize: '0.9rem' }}
                    />
                    <button
                        type="button"
                        onClick={() => hasValidRoute ? onSeatNavigate(activeSeatRouteId!) : handleGo()}
                        style={{ padding: '8px 14px', borderRadius: 6, border: '1px solid rgba(255,255,255,0.3)', background: hasValidRoute ? 'rgba(244,67,54,0.4)' : 'rgba(76,175,80,0.4)', color: '#fff', cursor: 'pointer', fontWeight: 600 }}
                    >
                        {hasValidRoute ? 'Stop' : 'Go'}
                    </button>
                </div>
                {activeSeatRouteId && (
                    <div style={{ fontSize: '0.8rem', color: activeSeatRouteId.startsWith('not_found:') || activeSeatRouteId.startsWith('not_available:') ? '#ff6b6b' : 'rgba(255,255,255,0.8)', marginBottom: 6 }}>
                        {activeSeatRouteId.startsWith('not_found:') ? `Seat ${activeSeatRouteId.replace('not_found:', '')} does not exist` :
                         activeSeatRouteId.startsWith('not_available:') ? `Seat ${activeSeatRouteId.replace('not_available:', '')} is not available` : `Route to seat ${activeSeatRouteId}`}
                    </div>
                )}
                {hasMeasure && (
                    <div style={{ fontSize: '0.8rem', color: 'rgba(255,255,255,0.7)', marginBottom: 4 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                            <span>{fmt(routeMeasure!.distanceMetersBase)} m · ~{fmt(routeMeasure!.estimatedTimeSecondsBase)} s</span>
                            {onRefreshRouteMeasure && <button type="button" onClick={onRefreshRouteMeasure} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.7)', cursor: 'pointer', fontSize: 14 }} title="Recalculate">↻</button>}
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
                {/* Avoid crowds / Avoid noise preset toggles */}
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
                        {avoidCrowds ? '✓ Avoid crowds' : 'Avoid crowds'}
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
                        {avoidNoise ? '✓ Avoid noise' : 'Avoid noise'}
                    </button>
                </div>
                {hasValidRoute && (
                    <button type="button" onClick={() => isMoving ? onSeatMoveStop() : onSeatMoveStart()} style={{ marginTop: 8, width: '100%', padding: '8px 12px', borderRadius: 8, border: 'none', cursor: 'pointer', fontSize: 13, fontWeight: 600, color: '#fff', background: isMoving ? 'rgba(244,67,54,0.7)' : 'rgba(76,175,80,0.7)' }}>
                        {isMoving ? '⏹ Stop moving' : `🚶 Move to seat ${activeSeatRouteId}`}
                    </button>
                )}
            </div>
        </div>
    );
};

/** Draggable camera pathfinding costs widget: CCTV1 + per-camera sliders (when Camera Data → Pathfinding is active) */
const CameraPathfindingWidget: React.FC<{
    onClose: () => void;
    cctv1TrafficValue: number;
    onCctv1TrafficChange: (value: number) => void;
    cameraCosts: Record<string, number>;
    onCameraCostChange: (areaName: string, cost: number) => void;
    cameraDataCalcActive: boolean;
    cameraDataCalcBaking: boolean;
    onCameraDataCalcToggle: () => void;
}> = ({ onClose, cctv1TrafficValue, onCctv1TrafficChange, cameraCosts, onCameraCostChange, cameraDataCalcActive, cameraDataCalcBaking, onCameraDataCalcToggle }) => {
    const [pos, setPos] = useState({ x: 320, y: 60 });
    const [dragging, setDragging] = useState(false);
    const dragStartRef = useRef({ mouseX: 0, mouseY: 0, posX: 0, posY: 0 });

    useEffect(() => {
        if (!dragging) return;
        const onMove = (e: MouseEvent) => {
            const { mouseX, mouseY, posX, posY } = dragStartRef.current;
            setPos({ x: posX + (e.clientX - mouseX), y: posY + (e.clientY - mouseY) });
        };
        const onUp = () => setDragging(false);
        window.addEventListener('mousemove', onMove);
        window.addEventListener('mouseup', onUp);
        return () => { window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp); };
    }, [dragging]);

    const onHeaderMouseDown = (e: React.MouseEvent) => {
        if ((e.target as HTMLElement).closest('button') || (e.target as HTMLElement).closest('input')) return;
        dragStartRef.current = { mouseX: e.clientX, mouseY: e.clientY, posX: pos.x, posY: pos.y };
        setDragging(true);
    };

    const areas = [
        { area: 'cctv1_navmesh_area', label: 'CCTV1 Area Traffic' },
        { area: 'camera_vip_entrance_area', label: 'VIP Entrance' },
        { area: 'camera_main_entrance_exit_area', label: 'Main Exit' },
        { area: 'camera_main_entrance_entry_area', label: 'Main Entry' },
    ] as const;

    return (
        <div style={{ position: 'absolute', left: pos.x, top: pos.y, zIndex: 1100, minWidth: 260, maxWidth: 320, background: 'rgba(0,0,0,0.75)', borderRadius: 10, color: '#fff', fontSize: 13, backdropFilter: 'blur(12px)', border: '1px solid rgba(255,255,255,0.2)', boxShadow: '0 4px 20px rgba(0,0,0,0.4)' }}>
            <div role="button" tabIndex={0} onMouseDown={onHeaderMouseDown} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 12px', borderBottom: '1px solid rgba(255,255,255,0.1)', cursor: dragging ? 'grabbing' : 'grab', userSelect: 'none' }} title="Drag to move">
                <strong>Pathfinding costs</strong>
                <button type="button" onClick={onClose} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.7)', cursor: 'pointer', fontSize: 18, padding: '0 4px' }}>×</button>
            </div>
            <div style={{ padding: '12px' }}>
                {areas.map(({ area, label }) => {
                    const value = area === 'cctv1_navmesh_area' ? cctv1TrafficValue : (cameraCosts[area] ?? 1.0);
                    const onChange = area === 'cctv1_navmesh_area' ? onCctv1TrafficChange : (v: number) => onCameraCostChange(area, v);
                    return (
                        <div key={area} style={{ marginBottom: 10 }}>
                            <div style={{ fontSize: '0.75rem', marginBottom: 4, color: 'rgba(255,255,255,0.85)' }}>{label}</div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                <input type="range" min={1} max={15} step={0.5} value={value} onChange={(e) => onChange(parseFloat(e.target.value))} style={{ flex: 1 }} />
                                <span style={{ minWidth: 28, fontSize: '0.8rem' }}>{value.toFixed(1)}</span>
                                <span style={{ fontSize: '0.7rem', color: 'rgba(255,255,255,0.6)' }}>{value <= 2 ? 'Light' : value <= 7 ? 'Medium' : 'Heavy'}</span>
                            </div>
                        </div>
                    );
                })}
                {cameraDataCalcBaking && <div style={{ fontSize: '0.75rem', color: 'rgba(255,255,255,0.7)', marginTop: 4 }}>Rebaking NavMesh…</div>}
                <div style={{ marginTop: 12, display: 'flex', gap: 8 }}>
                    <button type="button" disabled={cameraDataCalcBaking} onClick={onCameraDataCalcToggle} style={{ padding: '6px 12px', borderRadius: 6, border: '1px solid rgba(255,255,255,0.3)', background: cameraDataCalcActive ? 'rgba(76,175,80,0.3)' : 'rgba(255,255,255,0.1)', color: '#fff', cursor: cameraDataCalcBaking ? 'not-allowed' : 'pointer', fontSize: 12 }}>
                        {cameraDataCalcActive ? 'Pathfinding ON' : 'Pathfinding OFF'}
                    </button>
                </div>
            </div>
        </div>
    );
};

/** Draggable sound pathfinding costs widget: per-location cost sliders (mirrors CameraPathfindingWidget) */
const SoundCostWidget: React.FC<{
    onClose: () => void;
    soundCosts: Record<string, number>;
    onSoundCostChange: (areaName: string, cost: number) => void;
    soundDataCalcActive: boolean;
    soundDataCalcBaking: boolean;
    onSoundDataCalcToggle: () => void;
}> = ({ onClose, soundCosts, onSoundCostChange, soundDataCalcActive, soundDataCalcBaking, onSoundDataCalcToggle }) => {
    const [pos, setPos] = useState({ x: 320, y: 320 });
    const [dragging, setDragging] = useState(false);
    const dragStartRef = useRef({ mouseX: 0, mouseY: 0, posX: 0, posY: 0 });

    useEffect(() => {
        if (!dragging) return;
        const onMove = (e: MouseEvent) => {
            const { mouseX, mouseY, posX, posY } = dragStartRef.current;
            setPos({ x: posX + (e.clientX - mouseX), y: posY + (e.clientY - mouseY) });
        };
        const onUp = () => setDragging(false);
        window.addEventListener('mousemove', onMove);
        window.addEventListener('mouseup', onUp);
        return () => { window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp); };
    }, [dragging]);

    const onHeaderMouseDown = (e: React.MouseEvent) => {
        if ((e.target as HTMLElement).closest('button') || (e.target as HTMLElement).closest('input')) return;
        dragStartRef.current = { mouseX: e.clientX, mouseY: e.clientY, posX: pos.x, posY: pos.y };
        setDragging(true);
    };

    const areas = [
        { area: 'sound_location_01_area', label: 'Sound Location 1' },
        { area: 'sound_location_02_area', label: 'Sound Location 2' },
        { area: 'sound_location_03_area', label: 'Sound Location 3' },
        { area: 'sound_location_04_area', label: 'Sound Location 4' },
    ] as const;

    return (
        <div style={{ position: 'absolute', left: pos.x, top: pos.y, zIndex: 1100, minWidth: 260, maxWidth: 320, background: 'rgba(0,0,0,0.75)', borderRadius: 10, color: '#fff', fontSize: 13, backdropFilter: 'blur(12px)', border: '1px solid rgba(255,255,255,0.2)', boxShadow: '0 4px 20px rgba(0,0,0,0.4)' }}>
            <div role="button" tabIndex={0} onMouseDown={onHeaderMouseDown} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 12px', borderBottom: '1px solid rgba(255,255,255,0.1)', cursor: dragging ? 'grabbing' : 'grab', userSelect: 'none' }} title="Drag to move">
                <strong>Sound pathfinding costs</strong>
                <button type="button" onClick={onClose} style={{ background: 'none', border: 'none', color: 'rgba(255,255,255,0.7)', cursor: 'pointer', fontSize: 18, padding: '0 4px' }}>×</button>
            </div>
            <div style={{ padding: '12px' }}>
                {areas.map(({ area, label }) => {
                    const value = soundCosts[area] ?? 1.0;
                    return (
                        <div key={area} style={{ marginBottom: 10 }}>
                            <div style={{ fontSize: '0.75rem', marginBottom: 4, color: 'rgba(255,255,255,0.85)' }}>{label}</div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                <input type="range" min={1} max={15} step={0.5} value={value} onChange={(e) => onSoundCostChange(area, parseFloat(e.target.value))} style={{ flex: 1 }} />
                                <span style={{ minWidth: 28, fontSize: '0.8rem' }}>{value.toFixed(1)}</span>
                                <span style={{ fontSize: '0.7rem', color: 'rgba(255,255,255,0.6)' }}>{value <= 2 ? 'Light' : value <= 7 ? 'Medium' : 'Heavy'}</span>
                            </div>
                        </div>
                    );
                })}
                {soundDataCalcBaking && <div style={{ fontSize: '0.75rem', color: 'rgba(255,255,255,0.7)', marginTop: 4 }}>Rebaking NavMesh…</div>}
                <div style={{ marginTop: 12, display: 'flex', gap: 8 }}>
                    <button type="button" disabled={soundDataCalcBaking} onClick={onSoundDataCalcToggle} style={{ padding: '6px 12px', borderRadius: 6, border: '1px solid rgba(255,255,255,0.3)', background: soundDataCalcActive ? 'rgba(76,175,80,0.3)' : 'rgba(255,255,255,0.1)', color: '#fff', cursor: soundDataCalcBaking ? 'not-allowed' : 'pointer', fontSize: 12 }}>
                        {soundDataCalcActive ? 'Pathfinding ON' : 'Pathfinding OFF'}
                    </button>
                </div>
            </div>
        </div>
    );
};

const FIXED_CAMERAS = [
    { id: 'camera_vip_entrance', label: 'VIP Entrance' },
    { id: 'camera_main_entrance_exit', label: 'Main Exit' },
    { id: 'camera_main_entrance_entry', label: 'Main Entry' },
];

const StreamOnlyWindow: React.FC<AppProps> = (props) => {
    const [streamReady, setStreamReady] = useState(false);
    const [loadingText, setLoadingText] = useState(
        StreamConfig.source === "local" ? "Connecting to local stream..." : `User ${props.userId} connecting to stream...`
    );
    const [appStreamKey, setAppStreamKey] = useState(Date.now());
    const [currentCamera, setCurrentCamera] = useState<CameraType>('first_person');
    const [currentPhysics, setCurrentPhysics] = useState<PhysicsState>('disabled');
    const [showWeather, setShowWeather] = useState(false);
    const [showEnvironmentalLight, setShowEnvironmentalLight] = useState(false);
    const [fogIntensity, setFogIntensity] = useState(0.0); // Default to disabled (slider at 0)
    const [markerPlacementEnabled, setMarkerPlacementEnabled] = useState(false); // Default to disabled
    const [incidentPlacementEnabled, setIncidentPlacementEnabled] = useState(false); // When on, show "Add incident" — next stream click places it
    const [nextClickPlacesMarker, setNextClickPlacesMarker] = useState(false);
    const [nextClickPlacesIncident, setNextClickPlacesIncident] = useState(false);
    const [incidentSizePreset, setIncidentSizePreset] = useState<'1x1' | '2x2' | '2x1'>('1x1');
    const [poiMarkersVisible, setPoiMarkersVisible] = useState(false); // Default to hidden
    const [peopleVisible, setPeopleVisible] = useState(false); // Animated people layer (default off)
    const [navmeshActive, setNavmeshActive] = useState(false); // NavMesh navigation (experimental default route)
    const [cctv1TrafficValue, setCctv1TrafficValue] = useState(1.0); // Camera area traffic cost: light=1, medium=5, heavy=10+
    const [cameraDataHeatmapActive, setCameraDataHeatmapActive] = useState(false);
    const [cameraDataTrackerActive, setCameraDataTrackerActive] = useState(false);
    const [cameraDataStats, setCameraDataStats] = useState<{current: number, unique_last_1m: number, avg_concurrent_1m: number, traffic_level?: string} | null>(null);
    const [controlMode, setControlMode] = useState<ControlMode>('pointClick'); // Unified movement mode
    const [activeSpotRouteId, setActiveSpotRouteId] = useState<string | null>(null); // Currently active spot navigation route
    const [movingToSpotId, setMovingToSpotId] = useState<string | null>(null); // Spot the player is currently auto-moving toward
    const [navmeshMode, setNavmeshMode] = useState<'wheelchair' | 'walking'>('wheelchair'); // NavMesh bake mode
    const [navmeshBaking, setNavmeshBaking] = useState(false); // True while a mode-change rebake is in progress
    const [activeFixedCamera, setActiveFixedCamera] = useState<string | null>(null); // Scene camera view (watch-only): null = off, else camera id
    const [cameraAreaCubesVisible, setCameraAreaCubesVisible] = useState(false); // Debug: show camera navmesh area cubes
    const [npcTestActive, setNpcTestActive] = useState(false);
    const [maintenanceBotsActive, setMaintenanceBotsActive] = useState(false);
    const [cameraDepthStatus, setCameraDepthStatus] = useState<'idle' | 'capturing' | 'done' | 'detecting' | 'obstacles_done' | 'error'>('idle');
    const [cameraDepthPointCount, setCameraDepthPointCount] = useState(0);
    const [cameraDepthObstacleCount, setCameraDepthObstacleCount] = useState(0);
    const [cameraDepthPointsVisible, setCameraDepthPointsVisible] = useState(true);
    const [cameraDepthAreasVisible, setCameraDepthAreasVisible] = useState(false);
    const [activeSeatRouteId, setActiveSeatRouteId] = useState<string | null>(null);
    const [movingToSeatId, setMovingToSeatId] = useState<string | null>(null);
    const lastSeatPositionRef = useRef<number[] | null>(null);
    const [seatingLayout, setSeatingLayout] = useState<string | null>(null);
    const [availableSeatingLayouts, setAvailableSeatingLayouts] = useState<string[]>([]);
    const [cameraDataCalcActive, setCameraDataCalcActive] = useState(false); // Camera areas affect navmesh pathfinding
    const [cameraDataCalcBaking, setCameraDataCalcBaking] = useState(false); // Rebake in progress for camera data calc
    const [cameraCosts, setCameraCosts] = useState<Record<string, number>>({
        camera_vip_entrance_area: 1.0,
        camera_main_entrance_exit_area: 1.0,
        camera_main_entrance_entry_area: 1.0,
    });
    // Route measure (distance / estimated time) per routeId — for "move to x" only (top-left overlay)
    const [routeMeasureByRouteId, setRouteMeasureByRouteId] = useState<Record<string, {
        success: boolean;
        error?: string;
        distanceMetersBase: number;
        estimatedTimeSecondsBase: number;
        distanceMetersActual?: number;
        estimatedTimeSecondsActual?: number;
        distanceMetersCrowdDelta?: number;
        estimatedTimeSecondsCrowdDelta?: number;
        distanceMetersSoundDelta?: number;
        estimatedTimeSecondsSoundDelta?: number;
    }>>({});
    const [routeMeasureEnabled, setRouteMeasureEnabled] = useState(true); // toggle: calculate/show route measure for "move to x"
    // Routes to exits widget (player -> exit list; best on top)
    const [exitsWidgetOpen, setExitsWidgetOpen] = useState(false);
    const [seatWidgetOpen, setSeatWidgetOpen] = useState(false);
    const [cameraPathfindingWidgetOpen, setCameraPathfindingWidgetOpen] = useState(false);
    const [soundAreasVisible, setSoundAreasVisible] = useState(false);
    const [soundDataCalcActive, setSoundDataCalcActive] = useState(false);
    const [soundDataCalcBaking, setSoundDataCalcBaking] = useState(false);
    const [soundCostWidgetOpen, setSoundCostWidgetOpen] = useState(false);
    const [soundCosts, setSoundCosts] = useState<Record<string, number>>({
        sound_location_01_area: 1.0,
        sound_location_02_area: 1.0,
        sound_location_03_area: 1.0,
        sound_location_04_area: 1.0,
    });
    const [avoidCrowds, setAvoidCrowds] = useState(false);
    const [avoidNoise, setAvoidNoise] = useState(false);
    const [pointClickCostsActive, setPointClickCostsActive] = useState(false);
    const [exitsResults, setExitsResults] = useState<Array<{
        exitRef: string | number[];
        exitId: string;
        success: boolean;
        error?: string;
        distanceMetersBase: number;
        estimatedTimeSecondsBase: number;
        distanceMetersActual: number;
        estimatedTimeSecondsActual: number;
    }>>([]);
    const [activeExitRouteId, setActiveExitRouteId] = useState<string | null>(null);
    const [movingToExitId, setMovingToExitId] = useState<string | null>(null);
    const lastExitPrimPathRef = useRef<string | null>(null);
    const [uiInteractionBoxes, setUiInteractionBoxes] = useState<UiInteractionBoxesUpdate | null>(null);
    const [interactionPointDefs, setInteractionPointDefs] = useState<InteractionPointDef[]>([]);
    const [triggerZoneNotification, setTriggerZoneNotification] = useState<{ message: string; zoneType: string } | null>(null);
    const triggerZoneTimerRef = useRef<number | null>(null);
    // Sky controls state - initialized from mastah.usda defaults
    const [timeOfDay, setTimeOfDay] = useState(9.0); // Default 09:00, summer
    const [dayOfYear, setDayOfYear] = useState(187); // Default day 187 (summer)
    const timeoutRef = useRef<number | null>(null);
    const [sceneLoading, setSceneLoading] = useState(false);
    // Centralized loading phase from backend (loading.phase events) for clearer UI and debugging
    const [loadingPhase, setLoadingPhase] = useState<{ phase: string; message: string }>({ phase: 'idle', message: '' });
    const sceneLoadedTimeoutRef = useRef<number | null>(null);
    // Once we've received scene.loaded once, don't show "waiting for scene" again on reconnect (e.g. resolution change)
    const sceneLoadedOnceRef = useRef(false);
    // Ref mirror of sceneLoading so memoized callbacks can check it without re-rendering
    const sceneLoadingRef = useRef(false);
    sceneLoadingRef.current = sceneLoading;

    // Navigation spots derived from Kit-pushed interaction point definitions
    const navigationSpots: NavigationSpot[] = useMemo(() =>
        interactionPointDefs
            .filter((p) => p.category === 'navigation' && p.position?.primPath)
            .map((p) => ({
                id: p.id,
                label: p.label || p.id,
                icon: p.id.startsWith('wheelchair') ? '♿' : '💺',
                primPath: p.position!.primPath!,
            })),
        [interactionPointDefs]
    );

    // Keep a ref to navigationSpots so memoized callbacks always see the latest
    const navigationSpotsRef = useRef(navigationSpots);
    navigationSpotsRef.current = navigationSpots;

    // Handlers registered by children (e.g. ChatWidget, InteractionButtons) via onCustomEvent(handler)
    const customEventHandlersRef = useRef<Array<(event: any) => void>>([]);

    // Handle stream started (can fire again after resolution reconnect – don't re-show overlay if scene already loaded)
    const handleStreamStarted = useCallback(() => {
        console.log("The streaming session has started!");
        
        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current);
            timeoutRef.current = null;
        }
        
        setStreamReady(true);
        setLoadingText(`User ${props.userId} stream connected!`);

        // Only show "waiting for scene" overlay on first stream start; after reconnect we keep previous state
        if (!sceneLoadedOnceRef.current) {
            setSceneLoading(true);
            setLoadingPhase({ phase: 'connecting', message: 'Stream connected, waiting for scene...' });
            if (sceneLoadedTimeoutRef.current) window.clearTimeout(sceneLoadedTimeoutRef.current);
            const SCENE_LOADED_TIMEOUT_MS = 90000;
            sceneLoadedTimeoutRef.current = window.setTimeout(() => {
                sceneLoadedTimeoutRef.current = null;
                setSceneLoading((prev) => {
                    if (!prev) return prev;
                    setLoadingPhase((p) => ({ ...p, message: 'Loading is taking longer than expected. Try "Re-request scene status" or refresh the page.' }));
                    return true;
                });
                // Auto re-request once so if backend was already ready but scene.loaded was lost, we catch up without user click
                try {
                    (window as any).sendCustomMessage?.('ui.ready', {});
                } catch {}
            }, SCENE_LOADED_TIMEOUT_MS);
        }
        
        try { (window as any).sendCustomMessage?.('ui.ready', {}); } catch {}

        // Query available seating layout variants from Kit
        try { (window as any).sendCustomMessage?.('seatLayoutChange', { variant: '' }); } catch {}

        // Enable cumulus and ensure day lighting so the world is not dark (backend may apply before sky ref is loaded)
        const message = {
            event_type: 'skyControlRequest',
            payload: {
                cumulusEnabled: true,
                timeOfDay: 9,
                dayOfYear: 187
            }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('Cumulus and default time/day sent on stream start');
    }, [props.userId]);

    // Handle custom events
    const handleCustomEvent = useCallback((event: any) => {
        // Use utility function to filter verbose messages
        if (shouldLogEvent(event)) {
            console.log('Custom Event:', event);
        }
        
        // Handle camera switch response
        if (event.event_type === 'cameraViewSwitchResponse') {
            if (event.payload.result === 'success') {
                console.log(`Camera switch successful: ${event.payload.error || 'No error message'}`);
            } else {
                console.error(`Camera switch failed: ${event.payload.error}`);
            }
        }
        
        // Handle navmesh route status updates
        if (event.event_type === 'navmeshRouteStatus') {
            // Only tie hamburger "NavMesh Navigation" toggle to the legacy/default route.
            // Point&click uses routeId="player" and should not flip this UI state.
            const rid = (event.payload && (event.payload.routeId || event.payload.route_id)) || 'default';
            if (rid === 'default') {
                setNavmeshActive(event.payload.active === true);
                console.log(`NavMesh navigation (default route) ${event.payload.active ? 'activated' : 'deactivated'}`);
            }
            // Keep spot/exit navigation state in sync if Kit stops a route
            if (event.payload.active === false) {
                setActiveSpotRouteId((prev) => (prev === rid ? null : prev));
                setRouteMeasureByRouteId((prev) => { const next = { ...prev }; delete next[rid]; return next; });
                if (rid === 'exit_nav') {
                    setActiveExitRouteId(null);
                    setMovingToExitId(null);
                    lastExitPrimPathRef.current = null;
                }
            }
        }

        // Route measure (distance / estimated time) for "move to x" only
        if (event.event_type === 'navmeshRouteMeasure') {
            const p = event.payload || {};
            const rid = String(p.routeId || 'default');
            setRouteMeasureByRouteId((prev) => ({
                ...prev,
                [rid]: {
                    success: p.success === true,
                    error: p.error,
                    distanceMetersBase: Number(p.distanceMetersBase) || 0,
                    estimatedTimeSecondsBase: Number(p.estimatedTimeSecondsBase) || 0,
                    distanceMetersActual: p.distanceMetersActual != null ? Number(p.distanceMetersActual) : undefined,
                    estimatedTimeSecondsActual: p.estimatedTimeSecondsActual != null ? Number(p.estimatedTimeSecondsActual) : undefined,
                    distanceMetersCrowdDelta: p.distanceMetersCrowdDelta != null ? Number(p.distanceMetersCrowdDelta) : undefined,
                    estimatedTimeSecondsCrowdDelta: p.estimatedTimeSecondsCrowdDelta != null ? Number(p.estimatedTimeSecondsCrowdDelta) : undefined,
                    distanceMetersSoundDelta: p.distanceMetersSoundDelta != null ? Number(p.distanceMetersSoundDelta) : undefined,
                    estimatedTimeSecondsSoundDelta: p.estimatedTimeSecondsSoundDelta != null ? Number(p.estimatedTimeSecondsSoundDelta) : undefined,
                },
            }));
        }

        // Routes to exits result (for exit widget)
        if (event.event_type === 'navmeshRoutesToExitsResult') {
            const p = event.payload || {};
            setExitsResults(Array.isArray(p.results) ? p.results : []);
        }
        
        // Handle seat navigation result from Kit
        if (event.event_type === 'seatNavigateResult') {
            const seatNum = event.payload?.seatNumber;
            if (event.payload?.success === false) {
                const errorType = event.payload?.error === 'not_available' ? 'not_available' : 'not_found';
                setActiveSeatRouteId(`${errorType}:${seatNum}`);
                lastSeatPositionRef.current = null;
                setTimeout(() => setActiveSeatRouteId((prev) => prev === `${errorType}:${seatNum}` ? null : prev), 3000);
            } else if (event.payload?.success && Array.isArray(event.payload?.position)) {
                lastSeatPositionRef.current = event.payload.position;
            }
        }

        // Handle seating layout variant switch result from Kit
        if (event.event_type === 'seatLayoutChanged') {
            if (event.payload?.success) {
                setSeatingLayout(event.payload.variant);
                if (Array.isArray(event.payload.variants) && event.payload.variants.length > 0) {
                    setAvailableSeatingLayouts(event.payload.variants);
                }
                console.log(`Seating layout switched to: ${event.payload.variant}`);
            } else {
                console.warn(`Seating layout switch failed: ${event.payload?.error}`);
            }
        }

        // Handle camera data visualization heatmap status
        if (event.event_type === 'cameraDataVisualizationHeatmapStatus') {
            setCameraDataHeatmapActive(event.payload.active === true);
            console.log(`Camera data heatmap ${event.payload.active ? 'activated' : 'deactivated'}`);
        }

        // Handle camera data visualization tracker status
        if (event.event_type === 'cameraDataVisualizationTrackerStatus') {
            setCameraDataTrackerActive(event.payload.active === true);
            console.log(`Camera data tracker ${event.payload.active ? 'activated' : 'deactivated'}`);
            if (!event.payload.active) {
                setCameraDataStats(null);
            }
        }
        
        // Handle people toggle status updates
        if (event.event_type === 'peopleToggleStatus') {
            setPeopleVisible(event.payload.enabled === true);
            console.log(`People: enabled=${event.payload.enabled}`);
        }

        // Fixed camera status (Kit -> web sync)
        if (event.event_type === 'fixedCameraStatus') {
            const p = event.payload || {};
            if (p.active === true && p.cameraId) {
                setActiveFixedCamera(p.cameraId);
            } else {
                setActiveFixedCamera(null);
            }
        }

        // Handle camera data visualization statistics
        if (event.event_type === 'cameraDataVisualizationStats') {
            setCameraDataStats({
                current: event.payload.current || 0,
                unique_last_1m: event.payload.unique_last_1m || 0,
                avg_concurrent_1m: event.payload.avg_concurrent_1m || 0,
                traffic_level: event.payload.traffic_level || 'low',
            });
        }

        // UI Interaction Boxes overlay (world -> screen projection from Kit)
        if (event.event_type === 'uiInteractionBoxesUpdate') {
            if (sceneLoadingRef.current) return;
            try {
                const p = event.payload || {};
                setUiInteractionBoxes({
                    timestampMs: Number(p.timestampMs || Date.now()),
                    viewport: p.viewport && p.viewport.width && p.viewport.height ? { width: Number(p.viewport.width), height: Number(p.viewport.height) } : null,
                    items: Array.isArray(p.items) ? p.items : [],
                });
            } catch {
                // ignore malformed payloads
            }
        }

        // Auto-move completion/cancellation (Kit -> web)
        if (event.event_type === 'autoMoveStatus') {
            const p = event.payload || {};
            const rid = String(p.routeId || '');
            const reason = String(p.reason || 'cancelled');
            console.log(`Auto-move status: routeId=${rid}, active=${p.active}, reason=${reason}`);

            // Spot auto-move
            setMovingToSpotId((prev) => {
                if (!prev || prev !== rid) return prev;

                if (reason === 'arrived') {
                    try { (window as any).sendCustomMessage?.('navmeshRouteStop', { routeId: rid }); } catch {}
                    setActiveSpotRouteId((cur) => (cur === rid ? null : cur));
                } else {
                    const spot = navigationSpotsRef.current.find((s) => s.id === rid);
                    if (spot) {
                        try {
                            (window as any).sendCustomMessage?.('navmeshRouteCalculate', {
                                routeId: rid,
                                startpointPath: '/World/PlayerCharacter',
                                endpointPath: spot.primPath,
                                drawPath: true,
                                enablePeriodicRecalc: true,
                                startUseGround: true,
                            });
                        } catch {}
                    }
                }

                try {
                    (window as any).sendCustomMessage?.('navigationStateSet', {
                        movementMode: 'pointClick',
                        autoMove: false,
                        routeId: 'player',
                    });
                } catch {}

                return null;
            });

            // Seat auto-move
            if (rid === 'seat_nav') {
                setMovingToSeatId((prev) => {
                    if (!prev) return prev;

                    if (reason === 'arrived') {
                        try { (window as any).sendCustomMessage?.('seatNavigate', { seatNumber: prev, action: 'stop' }); } catch {}
                        setActiveSeatRouteId(null);
                        lastSeatPositionRef.current = null;
                        playTriggerSound('arrival');
                        if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                        setTriggerZoneNotification({ message: `You have arrived at seat ${prev}`, zoneType: 'navigation_arrival' });
                        triggerZoneTimerRef.current = window.setTimeout(() => {
                            setTriggerZoneNotification(null);
                            triggerZoneTimerRef.current = null;
                        }, 5000);
                    } else {
                        // Cancelled — resume periodic recalc for the seat route
                        const pos = lastSeatPositionRef.current;
                        if (pos && pos.length >= 3) {
                            try {
                                (window as any).sendCustomMessage?.('seatNavigate', {
                                    seatNumber: prev,
                                });
                            } catch {}
                        }
                    }

                    try {
                        (window as any).sendCustomMessage?.('navigationStateSet', {
                            movementMode: 'pointClick',
                            autoMove: false,
                            routeId: 'player',
                        });
                    } catch {}

                    return null;
                });
            }

            // Exit auto-move
            if (rid === 'exit_nav') {
                setMovingToExitId((prev) => {
                    if (!prev) return prev;

                    if (reason === 'arrived') {
                        try { (window as any).sendCustomMessage?.('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
                        setActiveExitRouteId(null);
                        lastExitPrimPathRef.current = null;
                    } else {
                        const primPath = lastExitPrimPathRef.current;
                        if (primPath) {
                            try {
                                (window as any).sendCustomMessage?.('navmeshRouteCalculate', {
                                    routeId: 'exit_nav',
                                    startpointPath: '/World/PlayerCharacter',
                                    endpointPath: primPath,
                                    drawPath: true,
                                    enablePeriodicRecalc: true,
                                    startUseGround: true,
                                });
                            } catch {}
                        }
                    }

                    try {
                        (window as any).sendCustomMessage?.('navigationStateSet', {
                            movementMode: 'pointClick',
                            autoMove: false,
                            routeId: 'player',
                        });
                    } catch {}

                    return null;
                });
            }
        }

        // NavMesh mode change status (Kit -> web)
        if (event.event_type === 'navmeshModeStatus') {
            const p = event.payload || {};
            const status = String(p.status || '');
            const mode = String(p.mode || '');
            if (status === 'baking') {
                setNavmeshBaking(true);
            } else {
                setNavmeshBaking(false);
                if (status === 'ready' && (mode === 'wheelchair' || mode === 'walking')) {
                    setNavmeshMode(mode);
                }
            }
        }

        // Camera data calc status (Kit -> web)
        if (event.event_type === 'cameraDataCalcStatus') {
            const p = event.payload || {};
            const status = String(p.status || '');
            const active = Boolean(p.active);
            if (status === 'baking') {
                setCameraDataCalcBaking(true);
            } else {
                setCameraDataCalcBaking(false);
                setCameraDataCalcActive(active);
            }
        }

        // Sound data calc status (Kit -> web)
        if (event.event_type === 'soundDataCalcStatus') {
            const p = event.payload || {};
            const status = String(p.status || '');
            const active = Boolean(p.active);
            if (status === 'baking') {
                setSoundDataCalcBaking(true);
            } else {
                setSoundDataCalcBaking(false);
                setSoundDataCalcActive(active);
            }
        }

        // Clickable interaction actions (Kit -> web)
        if (event.event_type === 'interactionTriggered') {
            try {
                const p = event.payload || {};
                const action = String(p.action || '');
                const interactableId = String(p.interactableId || '');
                const payload = (p.payload && typeof p.payload === 'object') ? p.payload : {};

                // Single web-side action dispatcher entrypoint (start with debug actions)
                if (action === 'debug.consoleLog') {
                    const msg = String((payload as any).message || `${interactableId} triggered`);
                    // eslint-disable-next-line no-console
                    console.log(`[interactionTriggered] ${msg}`, { interactableId, payload });
                } else {
                    // eslint-disable-next-line no-console
                    console.log(`[interactionTriggered] action=${action}`, { interactableId, payload });
                }
            } catch {
                // ignore malformed payloads
            }
        }

        // Interaction points sync (Kit -> web): cache definitions for UI
        if (event.event_type === 'interactionPointsSync') {
            try {
                const p = event.payload || {};
                const points = Array.isArray(p.points) ? p.points : [];
                setInteractionPointDefs(points as InteractionPointDef[]);
                console.log(`[interactions] Synced ${points.length} interaction point definitions from Kit`);
            } catch {}
        }

        // NPC controller status (Kit -> web)
        if (event.event_type === 'npcStatus') {
            const p = event.payload || {};
            const id = String(p.npcId || '');
            if (id.startsWith('test_npc_')) {
                setNpcTestActive(p.active === true);
            }
        }
        if (event.event_type === 'npcArrived') {
            const p = event.payload || {};
            const id = String(p.npcId || '');
            if (id.startsWith('test_npc_')) {
                // With loop=true this shouldn't fire, but handle gracefully
                setNpcTestActive(false);
            }
        }

        // Maintenance bot status (Kit -> web)
        if (event.event_type === 'maintenanceBotStatus') {
            const p = event.payload || {};
            setMaintenanceBotsActive(p.active === true);
        }

        // Maintenance bot incident orchestrator updates (Kit -> web)
        if (event.event_type === 'maintenanceBotIncidentUpdate') {
            const p = event.payload || {};
            const action = p.action || '';
            const botId = p.botId || '?';
            const incidentId = p.incidentId || '?';
            const severity = p.severity ?? '?';
            const status = p.status || '';
            const eta = p.eta != null ? ` ETA=${p.eta}s` : '';
            console.log(`[MaintenanceBot] ${action}: bot=${botId} incident=${incidentId} severity=${severity} status=${status}${eta}`);
        }

        // Camera depth status (Kit -> web)
        if (event.event_type === 'cameraDepthStatus') {
            const p = event.payload || {};
            const s = String(p.status || 'idle');
            if (s === 'capturing') {
                setCameraDepthStatus('capturing');
            } else if (s === 'done') {
                setCameraDepthStatus('done');
                setCameraDepthPointCount(Number(p.pointCount) || 0);
                console.log(`[camera_depth] Point cloud created: ${p.pointCount} points`);
            } else if (s === 'detecting') {
                setCameraDepthStatus('detecting');
            } else if (s === 'obstacles_done') {
                setCameraDepthStatus('obstacles_done');
                setCameraDepthObstacleCount(Number(p.obstacleCount) || 0);
                console.log(`[camera_depth] Obstacle areas created: ${p.obstacleCount}`);
            } else if (s === 'cleared') {
                setCameraDepthStatus('idle');
                setCameraDepthPointCount(0);
                setCameraDepthObstacleCount(0);
                setCameraDepthPointsVisible(true);
                setCameraDepthAreasVisible(true);
                console.log('[camera_depth] Point cloud and obstacles cleared');
            } else if (s === 'toggle_update') {
                if (p.pointsVisible != null) setCameraDepthPointsVisible(Boolean(p.pointsVisible));
                if (p.areasVisible != null) setCameraDepthAreasVisible(Boolean(p.areasVisible));
            } else if (s === 'error') {
                setCameraDepthStatus('error');
                console.error(`[camera_depth] Error: ${p.error}`);
            }
        }

        // Spatial trigger fired (Kit -> web) — behaviors array
        if (event.event_type === 'interactionPointTriggered') {
            try {
                const p = event.payload || {};
                const pointId = String(p.pointId || '');
                const triggerType = String(p.triggerType || 'proximity');
                const behaviors: InteractionBehavior[] = Array.isArray(p.behaviors) ? p.behaviors : [];

                console.log(`[interactions] Triggered: ${pointId} (trigger=${triggerType}, behaviors=${behaviors.length})`, behaviors);

                for (const beh of behaviors) {
                    const behType = String(beh.type || '');

                    if (behType === 'notification') {
                        const soundName = String(beh.sound || 'info');
                        const message = String(beh.message || `Arrived at ${pointId}`);
                        playTriggerSound(soundName);

                        if (triggerZoneTimerRef.current) window.clearTimeout(triggerZoneTimerRef.current);
                        setTriggerZoneNotification({ message, zoneType: triggerType });
                        triggerZoneTimerRef.current = window.setTimeout(() => {
                            setTriggerZoneNotification(null);
                            triggerZoneTimerRef.current = null;
                        }, 5000);

                        // For navigation arrivals, stop the spot route
                        setInteractionPointDefs((defs) => {
                            const def = defs.find((d) => d.id === pointId);
                            if (def?.category === 'navigation' && pointId) {
                                try { (window as any).sendCustomMessage?.('navmeshRouteStop', { routeId: pointId }); } catch {}
                                setActiveSpotRouteId((cur) => (cur === pointId ? null : cur));
                                setMovingToSpotId((cur) => (cur === pointId ? null : cur));
                            }
                            return defs;
                        });
                    }
                }
            } catch {}
        }
    }, []);

    // Handle camera switching
    const handleCameraChange = useCallback((cameraType: CameraType) => {
        console.log(`Switching to ${cameraType} camera`);
        setCurrentCamera(cameraType);
        
        // Send camera view switch message to the USD Viewer
        const message = {
            event_type: 'cameraViewSwitchRequest',
            payload: { 
                viewType: cameraType === 'first_person' ? 'firstPerson' : 'birdEye'
            }
        };
        
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log(`Camera switch message sent:`, message);
    }, []);

    // Fixed (scene) camera: watch-only view; movement disabled until Off
    const handleFixedCameraChange = useCallback((cameraId: string | null) => {
        setActiveFixedCamera(cameraId);
        if (!cameraId || cameraId === '') {
            (window as any).sendCustomMessage?.('fixedCameraExitRequest', {});
            // Restore movement mode
            const movementMode = controlMode === 'pointClick' ? 'pointClick' : controlMode === 'wasd' ? 'wasd' : 'mobileJoystick';
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode,
                navigationEnabled: true,
                drawPath: true,
                autoMove: true,
                routeId: 'player',
            });
        } else {
            (window as any).sendCustomMessage?.('fixedCameraSwitchRequest', { cameraId });
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'disabled',
                navigationEnabled: false,
                drawPath: false,
                autoMove: false,
                routeId: 'player',
            });
        }
    }, [controlMode]);

    // Handle physics change
    const handlePhysicsChange = useCallback(async (physicsState: PhysicsState) => {
        if (!streamReady) {
            console.warn('Stream not ready, cannot change physics');
            return;
        }

        try {
            console.log(`Physics state changed to: ${physicsState}`);
            
            // Send physics control message to Kit application
            const message = {
                event_type: 'physicsControlRequest',
                payload: { 
                    action: physicsState === 'enabled' ? 'start' : 'stop'
                }
            };

            (window as any).sendCustomMessage?.(message.event_type, message.payload);
            console.log('Physics control message sent:', message);
            // Update local state
            setCurrentPhysics(physicsState);
        } catch (error) {
            console.error('Error controlling physics:', error);
        }
    }, [streamReady]);

    // Handle weather changes (display only)
    const handleWeatherChange = useCallback((weather: WeatherData) => {
        console.log('Weather data received:', weather);
    }, []);


    // Weather toggle handler
    const handleWeatherToggle = useCallback(() => {
        setShowWeather(!showWeather);
    }, [showWeather]);

    // Environmental Light toggle handler
    const handleEnvironmentalLightToggle = useCallback(() => {
        setShowEnvironmentalLight(!showEnvironmentalLight);
    }, [showEnvironmentalLight]);

    // Fog intensity change handler
    const handleFogIntensityChange = useCallback((intensity: number) => {
        console.log(`Fog intensity changed to: ${intensity}`);
        setFogIntensity(intensity);
        
        // Send fog control message to Kit application
        const message = {
            event_type: 'fogControlRequest',
            payload: { 
                enabled: intensity > 0,
                intensity: intensity
            }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('Fog control message sent:', message);
    }, []);

    // Movement speed change handler
    const handleSpeedChange = useCallback((speed: number) => {
        console.log(`Movement speed changed to: ${speed}x`);
        const message = {
            event_type: 'movementSpeedChange',
            payload: { 
                speed: speed
            }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('Movement speed change message sent:', message);
    }, []);

    // Re-request scene status from backend (e.g. if scene.loaded was lost or loading is stuck)
    const handleRerequestSceneStatus = useCallback(() => {
        setLoadingPhase({ phase: 'waiting', message: 'Re-requesting scene status...' });
        try {
            (window as any).sendCustomMessage?.('ui.ready', {});
        } catch {}
    }, []);

    // Scene switch handler (hamburger menu buttons)
    const handleSceneSwitch = useCallback((sceneId: string) => {
        console.log(`Switching scene to: ${sceneId}`);
        setUiInteractionBoxes(null);
        setSceneLoading(true);
        setLoadingPhase({ phase: 'loading', message: 'Loading scene...' });
        const message = {
            event_type: 'switchScene',
            payload: {
                scene: sceneId
            }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
    }, []);

    // Unified control mode handler (pointClick | wasd | joystick)
    const handleControlModeChange = useCallback((mode: ControlMode) => {
        if (mode === controlMode) return;
        const prevMode = controlMode;
        setControlMode(mode);

        // Clear joystick inputs when leaving joystick mode
        if (prevMode === 'joystick') {
            try {
                (window as any).sendCustomMessage?.('joystickInput', { forward: 0, right: 0 });
                (window as any).sendCustomMessage?.('lookInput', { yaw: 0, pitch: 0 });
            } catch {}
        }

        // Stop point-and-click navmesh route when leaving pointClick mode
        if (prevMode === 'pointClick' && mode !== 'pointClick') {
            try { (window as any).sendCustomMessage?.('navmeshRouteStop', { routeId: 'player' }); } catch {}
        }

        // Marker and incident stay independent; double-click handles creation when modes are on

        // Send the appropriate navigationStateSet to Kit
        if (mode === 'pointClick') {
            try {
                (window as any).sendCustomMessage?.('navigationStateSet', {
                    movementMode: 'pointClick',
                    navigationEnabled: true,
                    drawPath: true,
                    autoMove: true,
                    routeId: 'player'
                });
            } catch {}
        } else if (mode === 'wasd') {
            try {
                (window as any).sendCustomMessage?.('navigationStateSet', {
                    movementMode: 'wasd',
                    navigationEnabled: true,
                    drawPath: false,
                    autoMove: false,
                    routeId: 'player'
                });
            } catch {}
        } else if (mode === 'joystick') {
            try {
                (window as any).sendCustomMessage?.('navigationStateSet', {
                    movementMode: 'mobileJoystick',
                    navigationEnabled: true,
                    drawPath: false,
                    autoMove: false,
                    routeId: 'player'
                });
            } catch {}
        }

        console.log(`Control mode: ${prevMode} -> ${mode}`);
    }, [controlMode]);

    // Marker placement toggle — when on, show "Add marker" button; next stream click places it
    const handleMarkerPlacementToggle = useCallback(() => {
        const newState = !markerPlacementEnabled;
        setMarkerPlacementEnabled(newState);
        if (!newState) setNextClickPlacesMarker(false);
        (window as any).sendCustomMessage?.('markerPlacementToggle', { enabled: newState });
    }, [markerPlacementEnabled]);

    // Incident placement toggle — when on, show "Add incident" button; next stream click places it
    const handleIncidentPlacementToggle = useCallback(() => {
        const newState = !incidentPlacementEnabled;
        setIncidentPlacementEnabled(newState);
        if (!newState) setNextClickPlacesIncident(false);
        (window as any).sendCustomMessage?.('incidentPlacementToggle', { enabled: newState });
    }, [incidentPlacementEnabled]);

    // Arm next stream click to place marker (called when user clicks "Add marker" button)
    const handleAddMarkerClick = useCallback(() => {
        setNextClickPlacesMarker(true);
    }, []);
    const handleMarkerClickConsumed = useCallback(() => {
        setNextClickPlacesMarker(false);
    }, []);

    // Arm next stream click to place incident (called when user clicks "Add incident" button)
    const handleAddIncidentClick = useCallback(() => {
        setNextClickPlacesIncident(true);
    }, []);
    const handleIncidentClickConsumed = useCallback(() => {
        setNextClickPlacesIncident(false);
    }, []);

    // POI markers toggle handler
    const handlePoiMarkersToggle = useCallback(() => {
        const newState = !poiMarkersVisible;
        setPoiMarkersVisible(newState);
        console.log(`POI markers ${newState ? 'visible' : 'hidden'}`);
        
        // Send POI markers toggle message to Omniverse
        const message = {
            event_type: 'poiMarkersToggle',
            payload: {
                enabled: newState
            }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('POI markers toggle message sent:', message);
    }, [poiMarkersVisible]);

    // Animated people toggle handler
    const handlePeopleToggle = useCallback(() => {
        const newState = !peopleVisible;
        setPeopleVisible(newState);
        console.log(`Animated people ${newState ? 'visible' : 'hidden'}`);
        const message = {
            event_type: 'peopleToggle',
            payload: {
                enabled: newState
            }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('People toggle message sent:', message);
    }, [peopleVisible]);

    // Camera area debug cubes toggle
    const handleCameraAreaCubesToggle = useCallback(() => {
        const newState = !cameraAreaCubesVisible;
        setCameraAreaCubesVisible(newState);
        (window as any).sendCustomMessage?.('showNavmeshCameraAreasRequest', { visible: newState });
        console.log(`Camera area cubes ${newState ? 'shown' : 'hidden'}`);
    }, [cameraAreaCubesVisible]);

    // Camera data affects navmesh calculations toggle; open pathfinding widget when turning on
    const handleCameraDataCalcToggle = useCallback(() => {
        if (cameraDataCalcBaking) return;
        const newState = !cameraDataCalcActive;
        setCameraDataCalcActive(newState);
        if (newState) setCameraPathfindingWidgetOpen(true);
        (window as any).sendCustomMessage?.('cameraDataCalcToggle', { active: newState });
        console.log(`Camera data calc ${newState ? 'activated' : 'deactivated'}`);
    }, [cameraDataCalcActive, cameraDataCalcBaking]);

    // Sound areas visibility toggle
    const handleSoundAreasToggle = useCallback(() => {
        const newState = !soundAreasVisible;
        setSoundAreasVisible(newState);
        (window as any).sendCustomMessage?.('showSoundAreasRequest', { visible: newState });
        console.log(`Sound areas ${newState ? 'shown' : 'hidden'}`);
    }, [soundAreasVisible]);

    // Sound areas affect navmesh calculations toggle
    const handleSoundDataCalcToggle = useCallback(() => {
        if (soundDataCalcBaking) return;
        const newState = !soundDataCalcActive;
        setSoundDataCalcActive(newState);
        if (newState) setSoundCostWidgetOpen(true);
        (window as any).sendCustomMessage?.('soundDataCalcToggle', { active: newState });
        console.log(`Sound data calc ${newState ? 'activated' : 'deactivated'}`);
    }, [soundDataCalcActive, soundDataCalcBaking]);

    // Per-sound-area cost slider change (debounced)
    const soundCostDebounceRef = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
    const handleSoundCostChange = useCallback((areaName: string, cost: number) => {
        setSoundCosts(prev => ({ ...prev, [areaName]: cost }));
        if (soundCostDebounceRef.current[areaName]) {
            clearTimeout(soundCostDebounceRef.current[areaName]);
        }
        soundCostDebounceRef.current[areaName] = window.setTimeout(() => {
            delete soundCostDebounceRef.current[areaName];
            (window as any).sendCustomMessage?.('soundAreaCostUpdate', {
                areaName,
                cost,
            });
            console.log(`Sound area cost updated: ${areaName} = ${cost}`);
        }, TRAFFIC_SLIDER_DEBOUNCE_MS);
    }, []);

    // Per-camera cost slider change (debounced to avoid flooding WebRTC)
    const cameraCostDebounceRef = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
    const handleCameraCostChange = useCallback((areaName: string, cost: number) => {
        setCameraCosts(prev => ({ ...prev, [areaName]: cost }));
        if (cameraCostDebounceRef.current[areaName]) {
            clearTimeout(cameraCostDebounceRef.current[areaName]);
        }
        cameraCostDebounceRef.current[areaName] = window.setTimeout(() => {
            delete cameraCostDebounceRef.current[areaName];
            (window as any).sendCustomMessage?.('navmeshCameraAreaCostUpdate', {
                areaName,
                cost,
            });
            console.log(`Camera cost updated: ${areaName} = ${cost}`);
        }, TRAFFIC_SLIDER_DEBOUNCE_MS);
    }, []);

    // Preset toggles: "Avoid crowds" / "Avoid noise" — tell Kit whether to include each cost category in pathfinding.
    // Slider values remain unchanged; Kit ignores them (treats as 1.0) when the category is inactive.
    const handleAvoidCrowdsToggle = useCallback(() => {
        const next = !avoidCrowds;
        setAvoidCrowds(next);
        (window as any).sendCustomMessage?.('navmeshCostCategoryToggle', { category: 'crowd', active: next });
    }, [avoidCrowds]);

    const handleAvoidNoiseToggle = useCallback(() => {
        const next = !avoidNoise;
        setAvoidNoise(next);
        (window as any).sendCustomMessage?.('navmeshCostCategoryToggle', { category: 'sound', active: next });
    }, [avoidNoise]);

    const handlePointClickCostsToggle = useCallback(() => {
        const next = !pointClickCostsActive;
        setPointClickCostsActive(next);
        (window as any).sendCustomMessage?.('navmeshCostCategoryToggle', { category: 'player', active: next });
    }, [pointClickCostsActive]);

    // Sky control handlers
    const handleTimeOfDayChange = useCallback((time: number) => {
        console.log(`Time of day changed to: ${time}`);
        setTimeOfDay(time);
        
        const message = {
            event_type: 'skyControlRequest',
            payload: {
                timeOfDay: time
            }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('Sky control message sent:', message);
    }, []);

    // Interaction boxes overlay toggle handler (also enables/disables backend computation)

    // Joystick movement -> send to Kit (throttled; release 0,0 sent immediately)
    const joystickThrottleRef = useRef<{ lastSend: number; pending: { f: number; r: number } | null }>({ lastSend: 0, pending: null });
    const handleJoystickChange = useCallback((forward: number, right: number) => {
        if (!streamReady) return;
        const now = Date.now();
        const ref = joystickThrottleRef.current;
        const isRelease = Math.abs(forward) < 0.01 && Math.abs(right) < 0.01;
        if (isRelease) {
            ref.pending = null;
            ref.lastSend = now;
            try { (window as any).sendCustomMessage?.('joystickInput', { forward: 0, right: 0 }); } catch {}
            return;
        }
        ref.pending = { f: forward, r: right };
        if (now - ref.lastSend >= JOYSTICK_INPUT_THROTTLE_MS) {
            ref.lastSend = now;
            ref.pending = null;
            try { (window as any).sendCustomMessage?.('joystickInput', { forward, right }); } catch {}
        }
    }, [streamReady]);

    // Flush pending joystick updates (throttle catch-up)
    useEffect(() => {
        if (!streamReady || controlMode !== 'joystick') return;
        const id = setInterval(() => {
            const ref = joystickThrottleRef.current;
            if (ref.pending && Date.now() - ref.lastSend >= JOYSTICK_INPUT_THROTTLE_MS) {
                ref.lastSend = Date.now();
                const { f, r } = ref.pending;
                ref.pending = null;
                try { (window as any).sendCustomMessage?.('joystickInput', { forward: f, right: r }); } catch {}
            }
        }, JOYSTICK_INPUT_THROTTLE_MS);
        return () => clearInterval(id);
    }, [streamReady, controlMode]);

    // Look joystick (right) -> send to Kit: yaw (turn), pitch (look up/down)
    const lookJoystickThrottleRef = useRef<{ lastSend: number; pending: { y: number; p: number } | null }>({ lastSend: 0, pending: null });
    const handleLookJoystickChange = useCallback((forward: number, right: number) => {
        if (!streamReady) return;
        // forward = stick up/down -> pitch (look up/down), right = stick left/right -> yaw (turn)
        const pitch = forward;  // stick up = look up = positive pitch
        const yaw = -right;     // stick right = turn right = negative yaw (matches Q/E convention)
        const now = Date.now();
        const ref = lookJoystickThrottleRef.current;
        const isRelease = Math.abs(forward) < 0.01 && Math.abs(right) < 0.01;
        if (isRelease) {
            ref.pending = null;
            ref.lastSend = now;
            try { (window as any).sendCustomMessage?.('lookInput', { yaw: 0, pitch: 0 }); } catch {}
            return;
        }
        ref.pending = { y: yaw, p: pitch };
        if (now - ref.lastSend >= JOYSTICK_INPUT_THROTTLE_MS) {
            ref.lastSend = now;
            ref.pending = null;
            try { (window as any).sendCustomMessage?.('lookInput', { yaw, pitch }); } catch {}
        }
    }, [streamReady]);

    // Flush pending look joystick updates
    useEffect(() => {
        if (!streamReady || controlMode !== 'joystick') return;
        const id = setInterval(() => {
            const ref = lookJoystickThrottleRef.current;
            if (ref.pending && Date.now() - ref.lastSend >= JOYSTICK_INPUT_THROTTLE_MS) {
                ref.lastSend = Date.now();
                const { y, p } = ref.pending;
                ref.pending = null;
                try { (window as any).sendCustomMessage?.('lookInput', { yaw: y, pitch: p }); } catch {}
            }
        }, JOYSTICK_INPUT_THROTTLE_MS);
        return () => clearInterval(id);
    }, [streamReady, controlMode]);

    const handleCameraDataHeatmapToggle = useCallback(() => {
        const newState = !cameraDataHeatmapActive;
        setCameraDataHeatmapActive(newState);
        const message = {
            event_type: 'cameraDataVisualizationRequest',
            payload: { action: newState ? 'start' : 'stop', mode: 'heatmap' }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('Heatmap toggle:', message);
    }, [cameraDataHeatmapActive]);

    const handleCameraDataTrackerToggle = useCallback(() => {
        const newState = !cameraDataTrackerActive;
        setCameraDataTrackerActive(newState);
        const message = {
            event_type: 'cameraDataVisualizationRequest',
            payload: { action: newState ? 'start' : 'stop', mode: 'tracker' }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('Sphere tracker toggle:', message);
    }, [cameraDataTrackerActive]);

    const handleDayOfYearChange = useCallback((day: number) => {
        console.log(`Day of year changed to: ${day}`);
        setDayOfYear(day);
        
        const message = {
            event_type: 'skyControlRequest',
            payload: {
                dayOfYear: day
            }
        };
        (window as any).sendCustomMessage?.(message.event_type, message.payload);
        console.log('Sky control message sent:', message);
    }, []);

    // CCTV1 area traffic cost change (affects navmesh pathfinding)
    const trafficDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const handleCctv1TrafficChange = useCallback((value: number) => {
        setCctv1TrafficValue(value); // Update UI immediately
        if (trafficDebounceRef.current) clearTimeout(trafficDebounceRef.current);
        trafficDebounceRef.current = window.setTimeout(() => {
            trafficDebounceRef.current = null;
            const message = {
                event_type: 'navmeshCameraAreaCostUpdate',
                payload: {
                    areaName: 'cctv1_navmesh_area',
                    cost: value
                }
            };
            (window as any).sendCustomMessage?.(message.event_type, message.payload);

            // Also update standing people density to visually reflect traffic level
            (window as any).sendCustomMessage?.('peopleDensityUpdate', {
                density: value,
                maxDensity: 15
            });

            console.log('CCTV1 traffic cost updated:', value);
        }, TRAFFIC_SLIDER_DEBOUNCE_MS);
    }, []);

    // NavMesh toggle handler
    const handleNavmeshToggle = useCallback(() => {
        const newState = !navmeshActive;
        setNavmeshActive(newState);
        console.log(`NavMesh navigation ${newState ? 'starting' : 'stopping'}`);
        
        if (newState) {
            const allCosts: Record<string, number> = {
                cctv1_navmesh_area: cctv1TrafficValue,
                ...cameraCosts,
                ...soundCosts,
            };
            const message = {
                event_type: 'navmeshRouteCalculate',
                payload: {
                    routeId: 'default',
                    startpointPath: '/World/PlayerCharacter',
                    endpointPath: '/World/EndPoint_Cube',
                    cameraAreaCosts: allCosts
                }
            };
            (window as any).sendCustomMessage?.(message.event_type, message.payload);
            console.log('NavMesh route calculation message sent:', message);
        } else {
            const message = {
                event_type: 'navmeshRouteStop',
                payload: { routeId: 'default' }
            };
            (window as any).sendCustomMessage?.(message.event_type, message.payload);
            console.log('NavMesh route stop message sent:', message);
        }
    }, [navmeshActive, cctv1TrafficValue, cameraCosts, soundCosts]);

    const handleRouteMeasureToggle = useCallback(() => {
        setRouteMeasureEnabled((prev) => {
            const next = !prev;
            try { (window as any).sendCustomMessage?.('routeMeasureSet', { enabled: next }); } catch {}
            return next;
        });
    }, []);

    // Open exits widget and request routes from player to all exit_point_* prims (top 5 quickest returned)
    const handleCalculateRoutesToExits = useCallback(() => {
        setExitsWidgetOpen(true);
        setExitsResults([]);
        try {
            (window as any).sendCustomMessage?.('navmeshRoutesToExitsRequest', {});
        } catch {}
    }, []);

    // Click an exit in the list: start/toggle navmesh route with drawn path (spheres)
    const handleExitClick = useCallback((exitPrimPath: string, exitKey: string) => {
        const isSameExit = activeExitRouteId === exitKey;

        // Stop auto-move if running
        if (movingToExitId) {
            try { (window as any).sendCustomMessage?.('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToExitId(null);
        }

        // Stop the current exit route
        if (activeExitRouteId) {
            try { (window as any).sendCustomMessage?.('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
        }

        if (isSameExit) {
            setActiveExitRouteId(null);
            lastExitPrimPathRef.current = null;
            return;
        }

        setActiveExitRouteId(exitKey);
        lastExitPrimPathRef.current = exitPrimPath;
        try {
            (window as any).sendCustomMessage?.('navmeshRouteCalculate', {
                routeId: 'exit_nav',
                startpointPath: '/World/PlayerCharacter',
                endpointPath: exitPrimPath,
                drawPath: true,
                enablePeriodicRecalc: true,
                startUseGround: true,
            });
        } catch {}
    }, [activeExitRouteId, movingToExitId]);

    // Start auto-moving to the active exit route
    const handleExitMoveStart = useCallback(() => {
        if (!activeExitRouteId) return;
        const primPath = lastExitPrimPathRef.current;
        if (!primPath) return;

        setMovingToExitId(activeExitRouteId);
        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick',
                autoMove: true,
                routeId: 'exit_nav',
                endpointPath: primPath,
                endPos: null,
            });
        } catch {}
    }, [activeExitRouteId]);

    // Stop auto-moving to exit and resume periodic recalc
    const handleExitMoveStop = useCallback(() => {
        if (!movingToExitId) return;
        const primPath = lastExitPrimPathRef.current;

        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick', autoMove: false,
            });
        } catch {}

        if (primPath) {
            try {
                (window as any).sendCustomMessage?.('navmeshRouteCalculate', {
                    routeId: 'exit_nav',
                    startpointPath: '/World/PlayerCharacter',
                    endpointPath: primPath,
                    drawPath: true,
                    enablePeriodicRecalc: true,
                    startUseGround: true,
                });
            } catch {}
        }

        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick', autoMove: false, routeId: 'player',
            });
        } catch {}

        setMovingToExitId(null);
    }, [movingToExitId]);

    // Spot navigation handler: one route at a time, toggle same spot to stop
    const handleSpotNavigate = useCallback((spot: NavigationSpot) => {
        const isSameSpot = activeSpotRouteId === spot.id;

        // If auto-moving, stop movement first and restore orchestrator state
        if (movingToSpotId) {
            try {
                (window as any).sendCustomMessage?.('navigationStateSet', {
                    movementMode: 'pointClick', autoMove: false,
                });
            } catch {}
            try {
                (window as any).sendCustomMessage?.('navigationStateSet', {
                    movementMode: 'pointClick', autoMove: true, routeId: 'player',
                });
            } catch {}
            setMovingToSpotId(null);
        }

        // Stop the currently active spot route and deactivate its trigger
        if (activeSpotRouteId) {
            try { (window as any).sendCustomMessage?.('navmeshRouteStop', { routeId: activeSpotRouteId }); } catch {}
            try { (window as any).sendCustomMessage?.('interactionPointDeactivate', { pointId: activeSpotRouteId }); } catch {}
            console.log(`Spot route stopped: ${activeSpotRouteId}`);
        }

        if (isSameSpot) {
            setActiveSpotRouteId(null);
            return;
        }

        // Start new spot route and activate its trigger in Kit
        setActiveSpotRouteId(spot.id);
        try {
            (window as any).sendCustomMessage?.('navmeshRouteCalculate', {
                routeId: spot.id,
                startpointPath: '/World/PlayerCharacter',
                endpointPath: spot.primPath,
                drawPath: true,
                enablePeriodicRecalc: true,
                startUseGround: true,
            });
        } catch {}
        try { (window as any).sendCustomMessage?.('interactionPointActivate', { pointId: spot.id }); } catch {}
        console.log(`Spot route started: ${spot.id} -> ${spot.primPath}`);
    }, [activeSpotRouteId, movingToSpotId]);

    // Recalculate route measure for the current spot (refresh distance measurement)
    const handleRefreshRouteMeasure = useCallback(() => {
        if (!activeSpotRouteId) return;
        const spot = navigationSpots.find((s) => s.id === activeSpotRouteId);
        if (!spot) return;
        try {
            (window as any).sendCustomMessage?.('navmeshRouteCalculate', {
                routeId: spot.id,
                startpointPath: '/World/PlayerCharacter',
                endpointPath: spot.primPath,
                drawPath: true,
                enablePeriodicRecalc: true,
                startUseGround: true,
            });
        } catch {}
    }, [activeSpotRouteId, navigationSpots]);

    // Seat navigation: send seat number to Kit, which looks up position and starts route
    const handleSeatNavigate = useCallback((seatNumber: string) => {
        // Toggle off if same seat
        if (activeSeatRouteId === seatNumber) {
            if (movingToSeatId) {
                try { (window as any).sendCustomMessage?.('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
                setMovingToSeatId(null);
            }
            try { (window as any).sendCustomMessage?.('seatNavigate', { seatNumber, action: 'stop' }); } catch {}
            setActiveSeatRouteId(null);
            lastSeatPositionRef.current = null;
            console.log(`Seat route stopped: ${seatNumber}`);
            return;
        }

        // Stop any previous seat route (including auto-move)
        if (movingToSeatId) {
            try { (window as any).sendCustomMessage?.('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
            setMovingToSeatId(null);
        }
        if (activeSeatRouteId && !activeSeatRouteId.startsWith('not_found:') && !activeSeatRouteId.startsWith('not_available:')) {
            try { (window as any).sendCustomMessage?.('seatNavigate', { seatNumber: activeSeatRouteId, action: 'stop' }); } catch {}
        }

        lastSeatPositionRef.current = null;
        setActiveSeatRouteId(seatNumber);
        try {
            (window as any).sendCustomMessage?.('seatNavigate', { seatNumber });
        } catch {}
        console.log(`Seat navigate request sent: ${seatNumber}`);
    }, [activeSeatRouteId, movingToSeatId]);

    // Start auto-moving to the currently active seat route destination
    const handleSeatMoveStart = useCallback(() => {
        if (!activeSeatRouteId || activeSeatRouteId.includes(':')) return;
        const pos = lastSeatPositionRef.current;
        if (!pos || pos.length < 3) return;

        setMovingToSeatId(activeSeatRouteId);

        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick',
                autoMove: true,
                routeId: 'seat_nav',
                endPos: pos,
                endpointPath: null,
            });
        } catch {}
        console.log(`Seat auto-move started: seat ${activeSeatRouteId}`);
    }, [activeSeatRouteId]);

    // Stop auto-moving to seat and resume periodic recalc
    const handleSeatMoveStop = useCallback(() => {
        if (!movingToSeatId) return;
        const seatNum = movingToSeatId;

        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick', autoMove: false,
            });
        } catch {}

        // Re-request the seat route so it resumes periodic recalc
        try {
            (window as any).sendCustomMessage?.('seatNavigate', { seatNumber: seatNum });
        } catch {}

        // Restore default orchestrator state
        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick', autoMove: false, routeId: 'player',
            });
        } catch {}

        setMovingToSeatId(null);
        console.log(`Seat auto-move stopped: seat ${seatNum}`);
    }, [movingToSeatId]);

    // Re-request seat route to refresh distance/time measure
    const handleRefreshSeatRouteMeasure = useCallback(() => {
        if (!activeSeatRouteId || activeSeatRouteId.includes(':')) return;
        try { (window as any).sendCustomMessage?.('seatNavigate', { seatNumber: activeSeatRouteId }); } catch {}
    }, [activeSeatRouteId]);

    // Switch seating layout variant on the USD stage
    const handleSeatingLayoutChange = useCallback((variant: string) => {
        try {
            (window as any).sendCustomMessage?.('seatLayoutChange', { variant });
        } catch {}
        console.log(`Seating layout change request sent: ${variant}`);
    }, []);

    // Start auto-moving to the currently active spot route destination
    const handleSpotMoveStart = useCallback((spot: NavigationSpot) => {
        if (!activeSpotRouteId || activeSpotRouteId !== spot.id) return;
        setMovingToSpotId(spot.id);

        // Configure the auto-mover to follow this spot's route.
        // Clear endPos (null) to prevent a stale point-and-click position from
        // overriding the spot's endpointPath in the orchestrator's _apply_state.
        // The orchestrator dispatches navmeshRouteCalculate with enablePeriodicRecalc=false
        // (pointClick mode), which pauses periodic recalc and emits waypoints immediately.
        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick',
                autoMove: true,
                routeId: spot.id,
                endpointPath: spot.primPath,
                endPos: null,
            });
        } catch {}
        console.log(`Spot auto-move started: ${spot.id}`);
    }, [activeSpotRouteId]);

    // Stop auto-moving and resume periodic recalc for the spot route
    const handleSpotMoveStop = useCallback(() => {
        const rid = movingToSpotId;
        if (!rid) return;

        // Stop the auto-mover
        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick', autoMove: false,
            });
        } catch {}

        // Resume periodic recalc for the spot route from the player's current position
        const spot = navigationSpotsRef.current.find((s) => s.id === rid);
        if (spot) {
            try {
                (window as any).sendCustomMessage?.('navmeshRouteCalculate', {
                    routeId: rid,
                    startpointPath: '/World/PlayerCharacter',
                    endpointPath: spot.primPath,
                    drawPath: true,
                    enablePeriodicRecalc: true,
                    startUseGround: true,
                });
            } catch {}
        }

        // Restore default orchestrator state (autoMove: false so the player route's
        // periodic recalc doesn't immediately re-activate the auto-mover; clicking on
        // the world will re-enable autoMove via _on_pick_response).
        try {
            (window as any).sendCustomMessage?.('navigationStateSet', {
                movementMode: 'pointClick', autoMove: false, routeId: 'player',
            });
        } catch {}

        setMovingToSpotId(null);
        console.log(`Spot auto-move stopped: ${rid}`);
    }, [movingToSpotId]);

    // NPC Test Walk toggle — Kit extension owns the NPC config
    const handleNpcTestToggle = useCallback(() => {
        if (npcTestActive) {
            setNpcTestActive(false);
            (window as any).sendCustomMessage?.('npcStopAll', {});
        } else {
            setNpcTestActive(true);
            (window as any).sendCustomMessage?.('npcStartAll', {});
        }
    }, [npcTestActive]);

    // Maintenance Bots toggle
    const handleMaintenanceBotsToggle = useCallback(() => {
        if (maintenanceBotsActive) {
            setMaintenanceBotsActive(false);
            (window as any).sendCustomMessage?.('maintenanceBotDespawn', {});
        } else {
            setMaintenanceBotsActive(true);
            (window as any).sendCustomMessage?.('maintenanceBotSpawn', {});
        }
    }, [maintenanceBotsActive]);

    // Camera depth capture
    const handleCameraDepthCapture = useCallback(() => {
        setCameraDepthStatus('capturing');
        (window as any).sendCustomMessage?.('cameraDepthRequest', { action: 'capture' });
    }, []);

    const handleCameraDepthDetectObstacles = useCallback(() => {
        setCameraDepthStatus('detecting');
        (window as any).sendCustomMessage?.('cameraDepthRequest', { action: 'detect_obstacles' });
    }, []);

    const handleCameraDepthClear = useCallback(() => {
        (window as any).sendCustomMessage?.('cameraDepthRequest', { action: 'clear' });
    }, []);

    const handleCameraDepthTogglePoints = useCallback((visible: boolean) => {
        setCameraDepthPointsVisible(visible);
        (window as any).sendCustomMessage?.('cameraDepthRequest', { action: 'toggle_points', visible });
    }, []);

    const handleCameraDepthToggleAreas = useCallback((visible: boolean) => {
        setCameraDepthAreasVisible(visible);
        (window as any).sendCustomMessage?.('showCameraDepthAreasRequest', { visible });
    }, []);

    // Switch navmesh mode (wheelchair / walking) — changes agentMaxStepHeight and rebakes
    const handleNavmeshModeChange = useCallback((mode: 'wheelchair' | 'walking') => {
        if (navmeshBaking) return;
        try {
            (window as any).sendCustomMessage?.('navmeshModeSet', { mode });
        } catch {}
    }, [navmeshBaking]);

    // Handle stream failed
    const handleStreamFailed = useCallback(() => {
        console.log('Stream connection failed');
        
        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current);
            timeoutRef.current = null;
        }
        if (sceneLoadedTimeoutRef.current) {
            window.clearTimeout(sceneLoadedTimeoutRef.current);
            sceneLoadedTimeoutRef.current = null;
        }
        
        setStreamReady(false);
        setSceneLoading(false);
        setLoadingPhase({ phase: 'idle', message: '' });
        sceneLoadedOnceRef.current = false;
        setLoadingText(`User ${props.userId} connection failed. Cleaning up...`);
        
        // Call the parent cleanup function first
        if (props.onStreamFailed) {
            props.onStreamFailed();
        }
        
        // Wait a bit for cleanup, then show retry option
        setTimeout(() => {
            setLoadingText(`User ${props.userId} connection failed. Click retry to try again.`);
        }, 1000);
    }, [props]);

    // Manual retry connection
    const retryConnection = useCallback(() => {
        console.log('Manual retry connection');
        
        // Clear any existing timeout
        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current);
            timeoutRef.current = null;
        }
        
        // Reset state and restart connection with new key to force remount
        setStreamReady(false);
        customEventHandlersRef.current = []; // Clear so remounted children (e.g. ChatWidget) register once
        setLoadingText(StreamConfig.source === "local" ? "Retrying connection to local stream..." : `User ${props.userId} retrying connection to stream...`);
        setAppStreamKey(prev => prev + 1);
        
        // Set a new timeout
        timeoutRef.current = window.setTimeout(() => {
            setLoadingText(`User ${props.userId} connection timeout. Please check if the stream server is running.`);
        }, 10000);
    }, []);


    // Setup timeout on mount
    // Sync route measure toggle to backend (only for "move to x" calculation)
    useEffect(() => {
        if (!streamReady) return;
        try {
            (window as any).sendCustomMessage?.('routeMeasureSet', { enabled: routeMeasureEnabled });
        } catch { /* no-op */ }
    }, [streamReady, routeMeasureEnabled]);

    useEffect(() => {
        timeoutRef.current = window.setTimeout(() => {
            if (!streamReady) {
                setLoadingText(`User ${props.userId} connection timeout. Please check if the stream server is running.`);
            }
        }, 10000);

        // Cleanup on unmount
        return () => {
            if (timeoutRef.current) {
                clearTimeout(timeoutRef.current);
                timeoutRef.current = null;
            }
            if (sceneLoadedTimeoutRef.current) {
                window.clearTimeout(sceneLoadedTimeoutRef.current);
                sceneLoadedTimeoutRef.current = null;
            }
            if (trafficDebounceRef.current) {
                clearTimeout(trafficDebounceRef.current);
                trafficDebounceRef.current = null;
            }
            Object.values(cameraCostDebounceRef.current).forEach(clearTimeout);
            cameraCostDebounceRef.current = {};
            Object.values(soundCostDebounceRef.current).forEach(clearTimeout);
            soundCostDebounceRef.current = {};
            if (triggerZoneTimerRef.current) {
                window.clearTimeout(triggerZoneTimerRef.current);
                triggerZoneTimerRef.current = null;
            }
        };
    }, [streamReady]);

    // Handle scene loading and loading-phase events (Events 2.0; backend sends loading.phase for each step)
    const handleSceneEvents = useCallback((event: any) => {
        try {
            if (event.event_type === 'scene.loading') {
                setSceneLoading(true);
                setUiInteractionBoxes(null);
                setLoadingPhase((p) => ({ phase: 'loading', message: p.message || 'Loading scene...' }));
            } else if (event.event_type === 'scene.loaded') {
                if (sceneLoadedTimeoutRef.current) {
                    window.clearTimeout(sceneLoadedTimeoutRef.current);
                    sceneLoadedTimeoutRef.current = null;
                }
                sceneLoadedOnceRef.current = true;
                setUiInteractionBoxes(null);
                setSceneLoading(false);
                setActiveFixedCamera(null); // Clear fixed camera view on new scene
                setLoadingPhase({ phase: 'ready', message: 'Ready' });
                // Send default point-and-click navigation state on scene load
                try {
                    (window as any).sendCustomMessage?.('navigationStateSet', {
                        movementMode: 'pointClick',
                        navigationEnabled: true,
                        drawPath: true,
                        autoMove: true,
                        routeId: 'player'
                    });
                    console.log('Default navigation state sent: point-and-click mode');
                } catch {}
                // Re-query seating variants now that the scene and extensions are fully loaded
                try { (window as any).sendCustomMessage?.('seatLayoutChange', { variant: '' }); } catch {}
                // Kit handles always-active interaction points (ambient triggers, overlays).
                // No web-side trigger zone creation needed — Kit pushes definitions via interactionPointsSync.
            } else if (event.event_type === 'loading.phase') {
                const payload = event.payload || {};
                const phase = String(payload.phase || 'idle');
                const message = String(payload.message || phase);
                setLoadingPhase({ phase, message });
                if (phase === 'ready') {
                    sceneLoadedOnceRef.current = true;
                    if (sceneLoadedTimeoutRef.current) {
                        window.clearTimeout(sceneLoadedTimeoutRef.current);
                        sceneLoadedTimeoutRef.current = null;
                    }
                    setSceneLoading(false);
                }
            }
        } catch {}
    }, []);
    
    // Combine custom event handlers. Children (ChatWidget, InteractionButtons) register by calling
    // onCustomEvent(handler); when a real event arrives from Kit, we invoke all registered handlers.
    // Dedupe by identity so React Strict Mode / double-mount doesn't register the same handler twice (avoids double messages).
    const combinedHandleCustomEvent = useCallback((eventOrHandler: any) => {
        if (typeof eventOrHandler === 'function') {
            const arr = customEventHandlersRef.current;
            if (!arr.includes(eventOrHandler)) {
                arr.push(eventOrHandler);
            }
            return;
        }
        handleCustomEvent(eventOrHandler);
        handleSceneEvents(eventOrHandler);
        for (const handler of customEventHandlersRef.current) {
            try {
                handler(eventOrHandler);
            } catch (e) {
                console.warn('[StreamOnlyWindow] custom event handler error:', e);
            }
        }
    }, [handleCustomEvent, handleSceneEvents]);

    return (
        <div
            style={{
                position: 'fixed',
                top: 0,
                left: 0,
                width: '100vw',
                height: '100vh',
                padding: 0,
                margin: 0,
                overflow: 'hidden'
            }}
        >
            {/* Loading indicator */}
            {!streamReady && (
                <div style={{
                    position: 'absolute',
                    top: 0,
                    left: 0,
                    right: 0,
                    bottom: 0,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'center',
                    alignItems: 'center',
                    backgroundColor: '#1a1a1a',
                    color: '#ffffff',
                    zIndex: 1000
                }}>
                    <div style={{
                        width: '50px',
                        height: '50px',
                        border: '4px solid #333',
                        borderTop: '4px solid #76b900',
                        borderRadius: '50%',
                        animation: 'spin 1s linear infinite',
                        marginBottom: '20px'
                    }}></div>
                    <div style={{
                        fontSize: '18px',
                        fontWeight: '500',
                        textAlign: 'center',
                        marginBottom: '20px'
                    }}>
                        {loadingText}
                    </div>
                    {(loadingText.includes('timeout') || loadingText.includes('failed')) && (
                        <button 
                            onClick={retryConnection}
                            style={{
                                padding: '10px 20px',
                                backgroundColor: '#76b900',
                                color: 'white',
                                border: 'none',
                                borderRadius: '4px',
                                fontSize: '16px',
                                cursor: 'pointer',
                                fontWeight: '500'
                            }}
                        >
                            Retry Connection
                        </button>
                    )}
                    <style>{`
                        @keyframes spin {
                            0% { transform: rotate(0deg); }
                            100% { transform: rotate(360deg); }
                        }
                    `}</style>
                </div>
            )}

            {/* Floating "Add marker" / "Add incident" — outside wrapper so always visible when mode is on (top right) */}
            {(markerPlacementEnabled || incidentPlacementEnabled) && (
                <div style={{
                    position: 'fixed',
                    top: 20,
                    right: 20,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 8,
                    zIndex: 1500,
                    pointerEvents: 'auto',
                }}>
                    {markerPlacementEnabled && (
                        <button
                            type="button"
                            onClick={handleAddMarkerClick}
                            style={{
                                padding: '10px 18px',
                                fontSize: 14,
                                fontWeight: 600,
                                color: '#fff',
                                backgroundColor: nextClickPlacesMarker ? 'rgba(118, 185, 0, 0.85)' : 'rgba(0, 0, 0, 0.85)',
                                border: nextClickPlacesMarker ? '2px solid #76b900' : '1px solid rgba(255,255,255,0.25)',
                                borderRadius: 10,
                                cursor: 'pointer',
                                backdropFilter: 'blur(12px)',
                                boxShadow: nextClickPlacesMarker ? '0 0 16px rgba(118,185,0,0.5)' : '0 4px 16px rgba(0,0,0,0.4)',
                                transition: 'all 0.2s ease',
                            }}
                        >
                            {nextClickPlacesMarker ? '📍 Click ground to place marker' : '📍 Add marker'}
                        </button>
                    )}
                    {incidentPlacementEnabled && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                            <button
                                type="button"
                                onClick={handleAddIncidentClick}
                                style={{
                                    padding: '10px 18px',
                                    fontSize: 14,
                                    fontWeight: 600,
                                    color: '#fff',
                                    backgroundColor: nextClickPlacesIncident ? 'rgba(230, 140, 0, 0.85)' : 'rgba(0, 0, 0, 0.85)',
                                    border: nextClickPlacesIncident ? '2px solid #e68c00' : '1px solid rgba(255,200,100,0.5)',
                                    borderRadius: 10,
                                    cursor: 'pointer',
                                    backdropFilter: 'blur(12px)',
                                    boxShadow: nextClickPlacesIncident ? '0 0 16px rgba(230,140,0,0.5)' : '0 4px 16px rgba(0,0,0,0.4)',
                                    transition: 'all 0.2s ease',
                                }}
                            >
                                {nextClickPlacesIncident ? '🚧 Click ground to place incident' : '🚧 Add incident'}
                            </button>
                            <div style={{ display: 'flex', gap: 4 }}>
                                {([['1x1', '1×1m'], ['2x2', '2×2m'], ['2x1', '2×1m']] as const).map(([key, label]) => (
                                    <button
                                        key={key}
                                        type="button"
                                        onClick={() => setIncidentSizePreset(key as '1x1' | '2x2' | '2x1')}
                                        style={{
                                            flex: 1,
                                            padding: '5px 0',
                                            fontSize: 12,
                                            fontWeight: incidentSizePreset === key ? 700 : 500,
                                            color: '#fff',
                                            backgroundColor: incidentSizePreset === key ? 'rgba(230, 140, 0, 0.7)' : 'rgba(0, 0, 0, 0.7)',
                                            border: incidentSizePreset === key ? '1px solid #e68c00' : '1px solid rgba(255,255,255,0.15)',
                                            borderRadius: 6,
                                            cursor: 'pointer',
                                            transition: 'all 0.15s ease',
                                        }}
                                    >
                                        {label}
                                    </button>
                                ))}
                            </div>
                        </div>
                    )}
                </div>
            )}

            <div id="streamonly-wrapper" style={{
                width: '100vw',
                height: '100vh',
                visibility: streamReady ? 'visible' : 'hidden',
                position: 'absolute',
                top: 0,
                left: 0
            }}>
                {/* Routes to exits widget — draggable, above left UI panel */}
                {exitsWidgetOpen && (
                    <ExitsWidget
                        results={exitsResults}
                        activeExitRouteId={activeExitRouteId}
                        movingToExitId={movingToExitId}
                        onClose={() => {
                            if (movingToExitId) {
                                try { (window as any).sendCustomMessage?.('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
                                setMovingToExitId(null);
                            }
                            if (activeExitRouteId) {
                                try { (window as any).sendCustomMessage?.('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
                                setActiveExitRouteId(null);
                                lastExitPrimPathRef.current = null;
                            }
                            setExitsWidgetOpen(false);
                        }}
                        onRefresh={() => {
                            if (movingToExitId) {
                                try { (window as any).sendCustomMessage?.('navigationStateSet', { movementMode: 'pointClick', autoMove: false }); } catch {}
                                setMovingToExitId(null);
                            }
                            if (activeExitRouteId) {
                                try { (window as any).sendCustomMessage?.('navmeshRouteStop', { routeId: 'exit_nav' }); } catch {}
                                setActiveExitRouteId(null);
                                lastExitPrimPathRef.current = null;
                            }
                            setExitsResults([]);
                            try {
                                (window as any).sendCustomMessage?.('navmeshRoutesToExitsRequest', {});
                            } catch {}
                        }}
                        onExitClick={handleExitClick}
                        onExitMoveStart={handleExitMoveStart}
                        onExitMoveStop={handleExitMoveStop}
                    />
                )}

                {seatWidgetOpen && (
                    <SeatNavigateWidget
                        onClose={() => setSeatWidgetOpen(false)}
                        onSeatNavigate={handleSeatNavigate}
                        activeSeatRouteId={activeSeatRouteId}
                        movingToSeatId={movingToSeatId}
                        onSeatMoveStart={handleSeatMoveStart}
                        onSeatMoveStop={handleSeatMoveStop}
                        routeMeasure={routeMeasureByRouteId['seat_nav']}
                        routeMeasureEnabled={routeMeasureEnabled}
                        onRefreshRouteMeasure={handleRefreshSeatRouteMeasure}
                        avoidCrowds={avoidCrowds}
                        avoidNoise={avoidNoise}
                        onAvoidCrowdsToggle={handleAvoidCrowdsToggle}
                        onAvoidNoiseToggle={handleAvoidNoiseToggle}
                    />
                )}

                {cameraPathfindingWidgetOpen && (
                    <CameraPathfindingWidget
                        onClose={() => setCameraPathfindingWidgetOpen(false)}
                        cctv1TrafficValue={cctv1TrafficValue}
                        onCctv1TrafficChange={handleCctv1TrafficChange}
                        cameraCosts={cameraCosts}
                        onCameraCostChange={handleCameraCostChange}
                        cameraDataCalcActive={cameraDataCalcActive}
                        cameraDataCalcBaking={cameraDataCalcBaking}
                        onCameraDataCalcToggle={handleCameraDataCalcToggle}
                    />
                )}

                {soundCostWidgetOpen && (soundAreasVisible || soundDataCalcActive) && (
                    <SoundCostWidget
                        onClose={() => setSoundCostWidgetOpen(false)}
                        soundCosts={soundCosts}
                        onSoundCostChange={handleSoundCostChange}
                        soundDataCalcActive={soundDataCalcActive}
                        soundDataCalcBaking={soundDataCalcBaking}
                        onSoundDataCalcToggle={handleSoundDataCalcToggle}
                    />
                )}

                {/* Screen-space overlay for iBox_* anchors */}
                {/* Interaction boxes: hidden during scene load to avoid showing stale/transient boxes */}
                <InteractionBoxesOverlay update={sceneLoading ? null : uiInteractionBoxes} videoElementId="remote-video" />

                {/* Trigger zone notification toast */}
                {triggerZoneNotification && (
                    <div style={{
                        position: 'absolute',
                        bottom: 40,
                        left: '50%',
                        transform: 'translateX(-50%)',
                        backgroundColor: 'rgba(0, 0, 0, 0.85)',
                        color: '#fff',
                        padding: '14px 28px',
                        borderRadius: 12,
                        fontSize: 16,
                        fontWeight: 500,
                        display: 'flex',
                        alignItems: 'center',
                        gap: 10,
                        zIndex: 2000,
                        backdropFilter: 'blur(8px)',
                        border: '1px solid rgba(118, 185, 0, 0.4)',
                        boxShadow: '0 4px 24px rgba(0,0,0,0.5)',
                        animation: 'triggerZoneToastIn 0.3s ease-out',
                        pointerEvents: 'auto',
                        maxWidth: '90vw',
                    }}>
                        <span style={{ fontSize: 22, lineHeight: 1 }}>
                            {triggerZoneNotification.zoneType === 'navigation_arrival' ? '\u2714' : '\u26A0'}
                        </span>
                        <span>{triggerZoneNotification.message}</span>
                        <button
                            onClick={() => setTriggerZoneNotification(null)}
                            style={{
                                background: 'none',
                                border: 'none',
                                color: 'rgba(255,255,255,0.6)',
                                fontSize: 18,
                                cursor: 'pointer',
                                padding: '0 0 0 8px',
                                lineHeight: 1,
                            }}
                        >{'\u2715'}</button>
                    </div>
                )}
                <style>{`
                    @keyframes triggerZoneToastIn {
                        from { opacity: 0; transform: translateX(-50%) translateY(20px); }
                        to   { opacity: 1; transform: translateX(-50%) translateY(0); }
                    }
                `}</style>

                {/* Scene Loading Overlay - shows backend loading phase for clarity and debugging */}
                {sceneLoading && (
                    <div style={{
                        position: 'absolute',
                        top: 0,
                        left: 0,
                        right: 0,
                        bottom: 0,
                        display: 'flex',
                        flexDirection: 'column',
                        justifyContent: 'center',
                        alignItems: 'center',
                        backgroundColor: '#000000',
                        color: '#ffffff',
                        zIndex: 1000
                    }}>
                        <div style={{
                            width: '48px',
                            height: '48px',
                            border: '4px solid rgba(255,255,255,0.25)',
                            borderTop: '4px solid #76b900',
                            borderRadius: '50%',
                            animation: 'spin 1s linear infinite',
                            marginBottom: '16px'
                        }}></div>
                        <div style={{
                            fontSize: '16px',
                            fontWeight: 500,
                            textAlign: 'center',
                            marginBottom: loadingPhase.message.includes('longer than expected') ? 12 : 0
                        }}>
                            {loadingPhase.message || 'Loading scene...'}
                        </div>
                        {(loadingPhase.message.includes('longer than expected') || loadingPhase.phase === 'waiting') && (
                            <button
                                type="button"
                                onClick={handleRerequestSceneStatus}
                                style={{
                                    marginTop: 12,
                                    padding: '8px 16px',
                                    backgroundColor: '#76b900',
                                    color: '#000',
                                    border: 'none',
                                    borderRadius: 4,
                                    fontSize: 14,
                                    fontWeight: 600,
                                    cursor: 'pointer'
                                }}
                            >
                                Re-request scene status
                            </button>
                        )}
                        <style>{`
                            @keyframes spin {
                                0% { transform: rotate(0deg); }
                                100% { transform: rotate(360deg); }
                            }
                        `}</style>
                    </div>
                )}
                {/* UI Controls - Always visible on left side */}
                <UIControls
                    currentCamera={currentCamera}
                    onCameraChange={handleCameraChange}
                    currentPhysics={currentPhysics}
                    onPhysicsChange={handlePhysicsChange}
                    isVisible={streamReady}
                    showWeather={showWeather}
                    onWeatherToggle={handleWeatherToggle}
                    fogIntensity={fogIntensity}
                    onFogIntensityChange={handleFogIntensityChange}
                    onSpeedChange={handleSpeedChange}
                    showEnvironmentalLight={showEnvironmentalLight}
                    onEnvironmentalLightToggle={handleEnvironmentalLightToggle}
                    markerPlacementEnabled={markerPlacementEnabled}
                    onMarkerPlacementToggle={handleMarkerPlacementToggle}
                    incidentPlacementEnabled={incidentPlacementEnabled}
                    onIncidentPlacementToggle={handleIncidentPlacementToggle}
                    poiMarkersVisible={poiMarkersVisible}
                    onPoiMarkersToggle={handlePoiMarkersToggle}
                    navmeshActive={navmeshActive}
                    onNavmeshToggle={handleNavmeshToggle}
                    pointClickCostsActive={pointClickCostsActive}
                    onPointClickCostsToggle={handlePointClickCostsToggle}
                    routeMeasureEnabled={routeMeasureEnabled}
                    onRouteMeasureToggle={handleRouteMeasureToggle}
                    onCalculateRoutesToExits={handleCalculateRoutesToExits}
                    routeMeasureByRouteId={routeMeasureByRouteId}
                    onRefreshRouteMeasure={handleRefreshRouteMeasure}
                    onSceneSwitch={handleSceneSwitch}
                    fixedCameras={FIXED_CAMERAS}
                    onOpenSeatWidget={() => setSeatWidgetOpen(true)}
                    onOpenCameraPathfindingWidget={() => setCameraPathfindingWidgetOpen(true)}
                    cameraDataHeatmapActive={cameraDataHeatmapActive}
                    onCameraDataHeatmapToggle={handleCameraDataHeatmapToggle}
                    cameraDataTrackerActive={cameraDataTrackerActive}
                    onCameraDataTrackerToggle={handleCameraDataTrackerToggle}
                    cameraDataStats={cameraDataStats}
                    controlMode={controlMode}
                    onControlModeChange={handleControlModeChange}
                    navigationSpots={navigationSpots}
                    activeSpotRouteId={activeSpotRouteId}
                    onSpotNavigate={handleSpotNavigate}
                    movingToSpotId={movingToSpotId}
                    onSpotMoveStart={handleSpotMoveStart}
                    onSpotMoveStop={handleSpotMoveStop}
                    navmeshMode={navmeshMode}
                    navmeshBaking={navmeshBaking}
                    onNavmeshModeChange={handleNavmeshModeChange}
                    peopleVisible={peopleVisible}
                    onPeopleToggle={handlePeopleToggle}
                    activeFixedCamera={activeFixedCamera}
                    onFixedCameraChange={handleFixedCameraChange}
                    cameraAreaCubesVisible={cameraAreaCubesVisible}
                    onCameraAreaCubesToggle={handleCameraAreaCubesToggle}
                    npcTestActive={npcTestActive}
                    onNpcTestToggle={handleNpcTestToggle}
                    maintenanceBotsActive={maintenanceBotsActive}
                    onMaintenanceBotsToggle={handleMaintenanceBotsToggle}
                    cameraDepthStatus={cameraDepthStatus}
                    cameraDepthPointCount={cameraDepthPointCount}
                    cameraDepthObstacleCount={cameraDepthObstacleCount}
                    cameraDepthPointsVisible={cameraDepthPointsVisible}
                    cameraDepthAreasVisible={cameraDepthAreasVisible}
                    onCameraDepthCapture={handleCameraDepthCapture}
                    onCameraDepthDetectObstacles={handleCameraDepthDetectObstacles}
                    onCameraDepthClear={handleCameraDepthClear}
                    onCameraDepthTogglePoints={handleCameraDepthTogglePoints}
                    onCameraDepthToggleAreas={handleCameraDepthToggleAreas}
                    cameraDataCalcActive={cameraDataCalcActive}
                    cameraDataCalcBaking={cameraDataCalcBaking}
                    onCameraDataCalcToggle={handleCameraDataCalcToggle}
                    cameraCosts={cameraCosts}
                    onCameraCostChange={handleCameraCostChange}
                    onSeatNavigate={handleSeatNavigate}
                    activeSeatRouteId={activeSeatRouteId}
                    movingToSeatId={movingToSeatId}
                    onSeatMoveStart={handleSeatMoveStart}
                    onSeatMoveStop={handleSeatMoveStop}
                    seatingLayout={seatingLayout}
                    availableSeatingLayouts={availableSeatingLayouts}
                    onSeatingLayoutChange={handleSeatingLayoutChange}
                    soundAreasVisible={soundAreasVisible}
                    onSoundAreasToggle={handleSoundAreasToggle}
                    soundDataCalcActive={soundDataCalcActive}
                    soundDataCalcBaking={soundDataCalcBaking}
                    onSoundDataCalcToggle={handleSoundDataCalcToggle}
                    soundCosts={soundCosts}
                    onSoundCostChange={handleSoundCostChange}
                    onOpenSoundCostWidget={() => setSoundCostWidgetOpen(true)}
                />
                
                {/* Joystick Widgets - Left: movement, Right: look/camera (mobile view) */}
                <JoystickWidget
                    isVisible={streamReady && controlMode === 'joystick'}
                    position="left"
                    onJoystickChange={handleJoystickChange}
                />
                <JoystickWidget
                    isVisible={streamReady && controlMode === 'joystick'}
                    position="right"
                    onJoystickChange={handleLookJoystickChange}
                />

                {/* Weather Widget - Only visible when weather is enabled */}
                <WeatherWidget
                    isVisible={streamReady && showWeather}
                    onWeatherChange={handleWeatherChange}
                />
                
                {/* Environmental Light Widget - Only visible when environmental light is enabled */}
                <EnvironmentalLightWidget
                    isVisible={streamReady && showEnvironmentalLight}
                    timeOfDay={timeOfDay}
                    onTimeOfDayChange={handleTimeOfDayChange}
                    dayOfYear={dayOfYear}
                    onDayOfYearChange={handleDayOfYearChange}
                    onClose={() => setShowEnvironmentalLight(false)}
                />
                
                
                <AppStream
                    key={appStreamKey}
                    sessionId={StreamConfig.source === "local" ? "" : props.sessionId}
                    backendUrl={StreamConfig.source === "local" ? "" : props.backendUrl}
                    signalingserver={StreamConfig.source === "local" ? StreamConfig.local.server : props.signalingserver}
                    signalingport={StreamConfig.source === "local" ? StreamConfig.local.signalingPort : props.signalingport}
                    mediaserver={StreamConfig.source === "local" ? StreamConfig.local.server : props.mediaserver}
                    mediaport={StreamConfig.source === "local" ? (StreamConfig.local.mediaPort || 0) : props.mediaport}
                    accessToken={props.accessToken}
                    onStarted={handleStreamStarted}
                    style={{
                        width: '100%',
                        height: '100%',
                        padding: 0,
                        margin: 0
                    }}
                    onLoggedIn={(userId) => console.log(`User logged in: ${userId}`)}
                    handleCustomEvent={combinedHandleCustomEvent}
                    onStreamFailed={handleStreamFailed}
                    nextClickPlacesMarker={nextClickPlacesMarker}
                    nextClickPlacesIncident={nextClickPlacesIncident}
                    incidentSizePreset={incidentSizePreset}
                    onMarkerClickConsumed={handleMarkerClickConsumed}
                    onIncidentClickConsumed={handleIncidentClickConsumed}
                    pointClickEnabled={controlMode === 'pointClick'}
                />
            </div>
        </div>
    );
};

export default StreamOnlyWindow;


