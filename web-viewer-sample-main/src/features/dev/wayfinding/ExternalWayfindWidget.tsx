import React, { useEffect, useRef, useState } from 'react';
import { useNavigation } from '../../streaming/contexts';
import './ExternalWayfindWidget.css';

function formatDistance(m: number): string {
    return m >= 1000 ? `${(m / 1000).toFixed(1)} km` : `${Math.round(m)} m`;
}

function formatTime(s: number): string {
    if (s < 60) return `${Math.round(s)} sec`;
    const mins = Math.floor(s / 60);
    const secs = Math.round(s % 60);
    return secs > 0 ? `${mins} min ${secs} sec` : `${mins} min`;
}

const CoordField: React.FC<{
    id: string;
    label: string;
    value: string;
    onChange: (v: string) => void;
    disabled?: boolean;
}> = ({ id, label, value, onChange, disabled }) => (
    <label className="external-wayfind-field">
        <span className="external-wayfind-field-label">{label}</span>
        <input
            id={id}
            type="number"
            step="any"
            className="external-wayfind-input"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            disabled={disabled}
        />
    </label>
);

const ExternalWayfindWidget: React.FC = () => {
    const nav = useNavigation();
    const {
        externalWayfindOpen,
        loading,
        usePlayerStart,
        setUsePlayerStart,
        accessibleRoute,
        setAccessibleRoute,
        preferElevator,
        setPreferElevator,
        model,
        setModel,
        startLat,
        setStartLat,
        startLon,
        setStartLon,
        startH,
        setStartH,
        destLat,
        setDestLat,
        destLon,
        setDestLon,
        destH,
        setDestH,
        result,
        error,
        handleExternalWayfindClose,
        handleExternalWayfindClear,
        handleExternalWayfindFetch,
    } = nav;

    const [pos, setPos] = useState({ x: -1, y: 140 });
    const [dragging, setDragging] = useState(false);
    const dragStartRef = useRef({ mouseX: 0, mouseY: 0, posX: 0, posY: 0 });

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
        return () => {
            window.removeEventListener('pointermove', onMove);
            window.removeEventListener('pointerup', onUp);
            window.removeEventListener('pointercancel', onUp);
        };
    }, [dragging]);

    if (!externalWayfindOpen) return null;

    const posStyle =
        pos.x < 0
            ? { top: pos.y, right: 16 }
            : { top: pos.y, left: pos.x };

    const onHeaderPointerDown = (e: React.PointerEvent) => {
        if ((e.target as HTMLElement).closest('button, input, label, select')) return;
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
        dragStartRef.current = {
            mouseX: e.clientX,
            mouseY: e.clientY,
            posX: pos.x,
            posY: pos.y,
        };
        setDragging(true);
    };

    return (
        <div className="external-wayfind-widget" style={posStyle}>
            <div
                className="external-wayfind-header"
                role="button"
                tabIndex={0}
                onPointerDown={onHeaderPointerDown}
                title="Drag to move"
            >
                <span className="external-wayfind-title">Gate Wayfinding (dev)</span>
                <button
                    type="button"
                    className="external-wayfind-close"
                    onClick={handleExternalWayfindClose}
                    aria-label="Close"
                >
                    ×
                </button>
            </div>

            <p className="external-wayfind-hint">
                Sends the start and destination below, plus accessible route, elevator, and model.
                Draws the coordinates Gate returns. Debug draw only — no NavMesh navigation.
            </p>

            <label className="external-wayfind-checkbox">
                <input
                    type="checkbox"
                    checked={usePlayerStart}
                    onChange={(e) => setUsePlayerStart(e.target.checked)}
                />
                <span>Use player position as start (first-person, on walkable mesh)</span>
            </label>

            {!usePlayerStart && (
                <fieldset className="external-wayfind-fieldset">
                    <legend>Start (lat, lon, RH2000 m)</legend>
                    <div className="external-wayfind-coord-row">
                        <CoordField id="ew-start-lat" label="Lat" value={startLat} onChange={setStartLat} />
                        <CoordField id="ew-start-lon" label="Lon" value={startLon} onChange={setStartLon} />
                        <CoordField id="ew-start-h" label="H" value={startH} onChange={setStartH} />
                    </div>
                </fieldset>
            )}

            <fieldset className="external-wayfind-fieldset">
                <legend>Destination (lat, lon, RH2000 m) — seat P-35-5</legend>
                <div className="external-wayfind-coord-row">
                    <CoordField id="ew-dest-lat" label="Lat" value={destLat} onChange={setDestLat} />
                    <CoordField id="ew-dest-lon" label="Lon" value={destLon} onChange={setDestLon} />
                    <CoordField id="ew-dest-h" label="H" value={destH} onChange={setDestH} />
                </div>
            </fieldset>

            <div className="external-wayfind-options">
                <label className="external-wayfind-checkbox">
                    <input
                        type="checkbox"
                        checked={accessibleRoute}
                        onChange={(e) => setAccessibleRoute(e.target.checked)}
                    />
                    <span>Accessible route</span>
                </label>
                <label className="external-wayfind-checkbox">
                    <input
                        type="checkbox"
                        checked={preferElevator}
                        onChange={(e) => setPreferElevator(e.target.checked)}
                    />
                    <span>Prefer elevator</span>
                </label>
            </div>

            <label className="external-wayfind-field external-wayfind-model">
                <span className="external-wayfind-field-label">Model</span>
                <input
                    type="text"
                    className="external-wayfind-input"
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                />
            </label>

            <button
                type="button"
                className="external-wayfind-primary"
                onClick={handleExternalWayfindFetch}
                disabled={loading}
            >
                {loading ? 'Fetching…' : 'Fetch & visualize'}
            </button>

            {error && (
                <div className="external-wayfind-error" role="alert">
                    {error}
                </div>
            )}

            {result && (
                <div className="external-wayfind-result">
                    <div className="external-wayfind-result-distance">
                        {formatDistance(result.distanceMeters)}
                    </div>
                    <div>~{formatTime(result.estimatedDurationSeconds)} walk (API estimate)</div>
                    <div>
                        {result.waypointCount} API node
                        {result.waypointCount === 1 ? '' : 's'}
                        {result.drawnCount != null ? ` · ${result.drawnCount} drawn` : ''}
                    </div>
                </div>
            )}

            {(result || error) && (
                <button
                    type="button"
                    className="external-wayfind-secondary"
                    onClick={handleExternalWayfindClear}
                >
                    Clear visualization
                </button>
            )}
        </div>
    );
};

export default ExternalWayfindWidget;
