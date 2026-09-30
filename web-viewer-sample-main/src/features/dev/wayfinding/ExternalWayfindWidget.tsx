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
        startE,
        setStartE,
        startN,
        setStartN,
        startH,
        setStartH,
        destE,
        setDestE,
        destN,
        setDestN,
        destH,
        setDestH,
        result,
        error,
        handleExternalWayfindClose,
        handleExternalWayfindClear,
        handleExternalWayfindFetch,
        handleExternalWayfindShowNodes,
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
                Gate nodes use the same CBO frame as this stage (X east, Y height, −Z north).
                Show the graph, or fetch a route. Debug draw only — no NavMesh navigation.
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
                    <legend>Start (E, N, RH2000 m)</legend>
                    <div className="external-wayfind-coord-row">
                        <CoordField id="ew-start-e" label="E" value={startE} onChange={setStartE} />
                        <CoordField id="ew-start-n" label="N" value={startN} onChange={setStartN} />
                        <CoordField id="ew-start-h" label="H" value={startH} onChange={setStartH} />
                    </div>
                </fieldset>
            )}

            <fieldset className="external-wayfind-fieldset">
                <legend>Destination (E, N, RH2000 m) — default seat P-35-5</legend>
                <div className="external-wayfind-coord-row">
                    <CoordField id="ew-dest-e" label="E" value={destE} onChange={setDestE} />
                    <CoordField id="ew-dest-n" label="N" value={destN} onChange={setDestN} />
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
                onClick={handleExternalWayfindShowNodes}
                disabled={loading}
            >
                {loading ? 'Loading…' : 'Show Gate nodes'}
            </button>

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

            {result && result.kind === 'graph' && (
                <div className="external-wayfind-result">
                    <div className="external-wayfind-result-distance">
                        {(result.nodeCount ?? result.drawnCount ?? 0).toLocaleString()} nodes
                    </div>
                    <div>
                        {(result.edgeCount ?? 0).toLocaleString()} edges drawn in the stage
                    </div>
                </div>
            )}

            {result && result.kind !== 'graph' && (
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
