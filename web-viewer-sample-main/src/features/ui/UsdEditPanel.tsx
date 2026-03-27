import React, { useEffect, useState } from 'react';

type SubMode = 'transform' | 'vertices' | 'markers';
type Phase = 'idle' | 'selectMesh' | 'selectVertex' | 'selectPrim' | 'primSelected' | 'markerCreated' | 'markerSelected';

interface TransformInfo {
    primPath: string;
    primName: string;
    x: number; y: number; z: number;
    rotX: number; rotY: number; rotZ: number;
}

interface MarkerInfo {
    primPath: string;
    primName: string;
    x: number; y: number; z: number;
    layerDisplayName?: string;
}

interface UsdEditPanelProps {
    subMode: SubMode;
    phase: Phase;
    onSubModeChange: (mode: SubMode) => void;
    meshPath?: string | null;
    vertexCount?: number;
    selectedVertex?: { index: number; x: number; y: number; z: number } | null;
    transformInfo?: TransformInfo | null;
    saveStatus?: { status: string; message?: string } | null;
    onVertexNudge: (dx: number, dy: number, dz: number) => void;
    onTranslateNudge: (dx: number, dy: number, dz: number) => void;
    onRotateNudge: (dx: number, dy: number, dz: number) => void;
    onSelectVertexClick: () => void;
    nextClickSelectsVertex: boolean;
    vertexDragEnabled: boolean;
    onVertexDragToggle: () => void;
    onSelectPrimClick: () => void;
    nextClickSelectsPrim: boolean;
    onSave: () => void;
    onResetSession: () => void;
    onHardReset: () => void;
    onExit: () => void;
    sublayerList?: { identifier: string; displayName: string }[];
    selectedSublayer?: string;
    onSelectedSublayerChange?: (identifier: string) => void;
    markerName?: string;
    onMarkerNameChange?: (name: string) => void;
    showMarkers?: boolean;
    onShowMarkersToggle?: () => void;
    markerPlacementArmed?: boolean;
    onArmMarkerPlacement?: () => void;
    selectedMarkerInfo?: MarkerInfo | null;
    onMarkerNudgeTranslate?: (dx: number, dy: number, dz: number) => void;
    editOriginalLayer?: boolean;
    onEditOriginalLayerChange?: (value: boolean) => void;
    onRemoveMarker?: () => void;
}

const POS_STEP = 1.0;
const POS_LARGE = 10.0;
const ROT_STEP = 5.0;
const ROT_LARGE = 45.0;

// ── Styles ───────────────────────────────────────────────────────

const panelStyle: React.CSSProperties = {
    position: 'fixed', bottom: 20, right: 20, minWidth: 280, maxWidth: 340,
    padding: 16, backgroundColor: 'rgba(0,0,0,0.88)',
    border: '1px solid rgba(100,180,255,0.4)', borderRadius: 12,
    backdropFilter: 'blur(14px)', boxShadow: '0 4px 24px rgba(0,0,0,0.5)',
    color: '#fff', fontSize: 13, zIndex: 1500, pointerEvents: 'auto',
    fontFamily: 'system-ui, -apple-system, sans-serif',
};

const headerStyle: React.CSSProperties = { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 };

const btnBase: React.CSSProperties = {
    padding: '4px 10px', fontSize: 12, fontWeight: 600, color: '#fff',
    backgroundColor: 'rgba(255,255,255,0.12)', border: '1px solid rgba(255,255,255,0.2)',
    borderRadius: 6, cursor: 'pointer', transition: 'background-color 0.15s ease',
};

const nudgeBtnStyle: React.CSSProperties = { ...btnBase, padding: '6px 12px', fontSize: 13, fontWeight: 700, minWidth: 36, textAlign: 'center' };

const tabContainerStyle: React.CSSProperties = { display: 'flex', gap: 4, marginBottom: 10 };

const tabStyle = (active: boolean): React.CSSProperties => ({
    ...btnBase, flex: 1, textAlign: 'center', padding: '6px 0',
    backgroundColor: active ? 'rgba(100,180,255,0.35)' : 'rgba(255,255,255,0.08)',
    border: active ? '1px solid rgba(100,180,255,0.6)' : '1px solid rgba(255,255,255,0.15)',
});

const axisRowStyle: React.CSSProperties = { display: 'flex', alignItems: 'center', gap: 4, marginBottom: 4 };
const axisLabelStyle: React.CSSProperties = { width: 18, fontWeight: 700, fontSize: 14, textAlign: 'center' };
const actionBtnStyle: React.CSSProperties = { ...btnBase, flex: 1, padding: '7px 0', fontSize: 12, textAlign: 'center' };
const dividerStyle: React.CSSProperties = { height: 1, backgroundColor: 'rgba(255,255,255,0.1)', margin: '10px 0' };

const meshName = (path: string | null | undefined): string => {
    if (!path) return '?';
    const parts = path.split('/');
    return parts[parts.length - 1] || path;
};

// ── Axis nudge row ──────────────────────────────────────────────

const AxisRow: React.FC<{
    axis: 'x' | 'y' | 'z'; value: number; smallStep: number; largeStep: number;
    onNudge: (dx: number, dy: number, dz: number) => void; label?: string;
}> = ({ axis, value, smallStep, largeStep, onNudge, label }) => {
    const color = axis === 'x' ? '#ff4444' : axis === 'y' ? '#44cc44' : '#4488ff';
    const d = (v: number) => ({ x: axis === 'x' ? v : 0, y: axis === 'y' ? v : 0, z: axis === 'z' ? v : 0 });
    return (
        <div style={axisRowStyle}>
            <span style={{ ...axisLabelStyle, color }}>{label ?? axis.toUpperCase()}</span>
            <button style={nudgeBtnStyle} onClick={() => { const a = d(-largeStep); onNudge(a.x, a.y, a.z); }}>&laquo;</button>
            <button style={nudgeBtnStyle} onClick={() => { const a = d(-smallStep); onNudge(a.x, a.y, a.z); }}>&lsaquo;</button>
            <span style={{ flex: 1, textAlign: 'center', fontFamily: 'monospace', fontSize: 12, color: 'rgba(255,255,255,0.9)' }}>
                {value.toFixed(1)}
            </span>
            <button style={nudgeBtnStyle} onClick={() => { const a = d(smallStep); onNudge(a.x, a.y, a.z); }}>&rsaquo;</button>
            <button style={nudgeBtnStyle} onClick={() => { const a = d(largeStep); onNudge(a.x, a.y, a.z); }}>&raquo;</button>
        </div>
    );
};

// ── Main panel ──────────────────────────────────────────────────

const selectStyle: React.CSSProperties = {
    width: '100%', padding: '6px 8px', fontSize: 12, fontFamily: 'system-ui, sans-serif',
    backgroundColor: '#1e1e1e', color: '#fff',
    border: '1px solid rgba(255,255,255,0.2)', borderRadius: 6,
    outline: 'none', marginBottom: 8,
};

const optionStyle: React.CSSProperties = {
    backgroundColor: '#1e1e1e', color: '#fff',
};

const inputStyle: React.CSSProperties = {
    ...selectStyle, marginBottom: 8,
};

const checkboxRowStyle: React.CSSProperties = {
    display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8, cursor: 'pointer',
};

const pickBtnStyle = (armed: boolean): React.CSSProperties => ({
    ...btnBase, padding: '6px 0', fontSize: 12, textAlign: 'center', width: '100%', marginBottom: 6,
    backgroundColor: armed ? 'rgba(100,180,255,0.4)' : 'rgba(255,255,255,0.12)',
    border: armed ? '1px solid rgba(100,180,255,0.7)' : '1px solid rgba(255,255,255,0.2)',
});

const UsdEditPanel: React.FC<UsdEditPanelProps> = ({
    subMode, phase, onSubModeChange,
    meshPath, vertexCount = 0, selectedVertex,
    transformInfo, saveStatus,
    onVertexNudge, onTranslateNudge, onRotateNudge,
    onSelectVertexClick, nextClickSelectsVertex,
    vertexDragEnabled, onVertexDragToggle,
    onSelectPrimClick, nextClickSelectsPrim,
    onSave, onResetSession, onHardReset, onExit,
    sublayerList = [], selectedSublayer = '', onSelectedSublayerChange,
    markerName = '', onMarkerNameChange,
    showMarkers = false, onShowMarkersToggle,
    markerPlacementArmed = false, onArmMarkerPlacement,
    selectedMarkerInfo, onMarkerNudgeTranslate,
    editOriginalLayer = false, onEditOriginalLayerChange,
    onRemoveMarker,
}) => {
    const [statusMessage, setStatusMessage] = useState<string | null>(null);
    const [confirmingRemove, setConfirmingRemove] = useState(false);

    useEffect(() => {
        if (saveStatus?.message) {
            setStatusMessage(saveStatus.message);
            const timer = window.setTimeout(() => setStatusMessage(null), 4000);
            return () => window.clearTimeout(timer);
        }
    }, [saveStatus]);

    useEffect(() => { setConfirmingRemove(false); }, [selectedMarkerInfo?.primPath]);

    useEffect(() => {
        if (!confirmingRemove) return;
        const timer = window.setTimeout(() => setConfirmingRemove(false), 4000);
        return () => window.clearTimeout(timer);
    }, [confirmingRemove]);

    return (
        <div style={panelStyle}>
            {/* Header */}
            <div style={headerStyle}>
                <span style={{ fontWeight: 700, fontSize: 14 }}>USD Editing</span>
                <button style={{ ...btnBase, backgroundColor: 'rgba(200,60,60,0.7)', border: '1px solid rgba(255,80,80,0.5)' }} onClick={onExit}>Exit</button>
            </div>

            {/* Mode tabs */}
            <div style={tabContainerStyle}>
                <button style={tabStyle(subMode === 'transform')} onClick={() => onSubModeChange('transform')}>Transform</button>
                <button style={tabStyle(subMode === 'vertices')} onClick={() => onSubModeChange('vertices')}>Vertices</button>
                <button style={tabStyle(subMode === 'markers')} onClick={() => onSubModeChange('markers')}>Markers</button>
            </div>

            {/* ── Transform mode ── */}
            {subMode === 'transform' && (
                <>
                    {(phase === 'selectPrim') && (
                        <div style={{ color: 'rgba(255,255,255,0.7)' }}>Click a prim in the scene to select it.</div>
                    )}

                    {transformInfo && (
                        <div>
                            <div style={{ marginBottom: 8, color: 'rgba(255,255,255,0.7)' }}>
                                <strong style={{ color: '#6bb8ff' }}>{transformInfo.primName}</strong>
                            </div>

                            <button style={pickBtnStyle(nextClickSelectsPrim)} onClick={onSelectPrimClick}>
                                {nextClickSelectsPrim ? 'Click a prim\u2026' : 'Pick Prim'}
                            </button>

                            <div style={{ marginBottom: 6, fontSize: 11, color: 'rgba(255,255,255,0.5)', textTransform: 'uppercase', letterSpacing: 1 }}>Position</div>
                            <AxisRow axis="x" value={transformInfo.x} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onTranslateNudge} />
                            <AxisRow axis="y" value={transformInfo.y} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onTranslateNudge} />
                            <AxisRow axis="z" value={transformInfo.z} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onTranslateNudge} />

                            <div style={{ marginTop: 8, marginBottom: 6, fontSize: 11, color: 'rgba(255,255,255,0.5)', textTransform: 'uppercase', letterSpacing: 1 }}>Rotation</div>
                            <AxisRow axis="x" value={transformInfo.rotX} smallStep={ROT_STEP} largeStep={ROT_LARGE} onNudge={onRotateNudge} />
                            <AxisRow axis="y" value={transformInfo.rotY} smallStep={ROT_STEP} largeStep={ROT_LARGE} onNudge={onRotateNudge} />
                            <AxisRow axis="z" value={transformInfo.rotZ} smallStep={ROT_STEP} largeStep={ROT_LARGE} onNudge={onRotateNudge} />
                        </div>
                    )}
                </>
            )}

            {/* ── Vertices mode ── */}
            {subMode === 'vertices' && (
                <>
                    {phase === 'selectMesh' && (
                        <div style={{ color: 'rgba(255,255,255,0.7)' }}>Click a mesh in the scene to view its vertices.</div>
                    )}

                    {(phase === 'selectVertex') && (
                        <>
                            <div style={{ marginBottom: 8, color: 'rgba(255,255,255,0.7)' }}>
                                <strong style={{ color: '#6bb8ff' }}>{meshName(meshPath)}</strong>
                                {' '}&mdash; {vertexCount} vertices
                            </div>

                            <button style={pickBtnStyle(nextClickSelectsVertex)} onClick={onSelectVertexClick}>
                                {nextClickSelectsVertex ? 'Click a vertex dot\u2026' : 'Pick Vertex'}
                            </button>

                            {selectedVertex && (
                                <div>
                                    <div style={{ marginBottom: 8, color: 'rgba(255,255,255,0.8)' }}>
                                        Vertex <strong style={{ color: '#ff6b6b' }}>#{selectedVertex.index}</strong>
                                    </div>
                                    <AxisRow axis="x" value={selectedVertex.x} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onVertexNudge} />
                                    <AxisRow axis="y" value={selectedVertex.y} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onVertexNudge} />
                                    <AxisRow axis="z" value={selectedVertex.z} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onVertexNudge} />

                                    <button style={pickBtnStyle(vertexDragEnabled)} onClick={onVertexDragToggle}>
                                        {vertexDragEnabled ? 'Drag to Move: ON' : 'Drag to Move: OFF'}
                                    </button>
                                </div>
                            )}
                        </>
                    )}
                </>
            )}

            {/* ── Markers mode ── */}
            {subMode === 'markers' && (
                <>
                    <div style={{ marginBottom: 6, fontSize: 11, color: 'rgba(255,255,255,0.5)', textTransform: 'uppercase', letterSpacing: 1 }}>Create Marker</div>

                    <select
                        style={selectStyle}
                        value={selectedSublayer}
                        onChange={(e) => onSelectedSublayerChange?.(e.target.value)}
                    >
                        <option value="" style={optionStyle}>Select sublayer...</option>
                        {sublayerList.map((s) => (
                            <option key={s.identifier} value={s.identifier} style={optionStyle}>{s.displayName}</option>
                        ))}
                    </select>

                    <input
                        type="text"
                        style={inputStyle}
                        placeholder="Marker name"
                        value={markerName}
                        onChange={(e) => onMarkerNameChange?.(e.target.value)}
                    />

                    <button
                        style={{
                            ...btnBase, width: '100%', padding: '8px 0', textAlign: 'center', marginBottom: 10,
                            backgroundColor: markerPlacementArmed
                                ? 'rgba(255,180,30,0.6)'
                                : 'rgba(50,160,80,0.6)',
                            border: markerPlacementArmed
                                ? '1px solid rgba(255,200,50,0.7)'
                                : '1px solid rgba(80,200,110,0.5)',
                        }}
                        onClick={onArmMarkerPlacement}
                        disabled={!selectedSublayer || !markerName.trim()}
                    >
                        {markerPlacementArmed ? 'Click scene to place...' : 'Place Marker'}
                    </button>

                    {phase === 'markerCreated' && (
                        <div style={{ marginBottom: 8, padding: '6px 10px', backgroundColor: 'rgba(50,200,80,0.15)', borderRadius: 6, fontSize: 12, color: 'rgba(255,255,255,0.85)', textAlign: 'center' }}>
                            Marker created
                        </div>
                    )}

                    <div style={dividerStyle} />

                    <label style={checkboxRowStyle} onClick={onShowMarkersToggle}>
                        <input
                            type="checkbox"
                            checked={showMarkers}
                            onChange={() => {}}
                            style={{ accentColor: '#6bb8ff', width: 16, height: 16 }}
                        />
                        <span style={{ fontSize: 13, color: 'rgba(255,255,255,0.85)' }}>Show Markers</span>
                    </label>

                    {selectedMarkerInfo && (
                        <div>
                            <div style={{ marginBottom: 4, color: 'rgba(255,255,255,0.7)' }}>
                                <strong style={{ color: '#6bb8ff' }}>{selectedMarkerInfo.primName}</strong>
                            </div>
                            {selectedMarkerInfo.layerDisplayName && (
                                <div style={{ marginBottom: 8, fontSize: 11, color: 'rgba(255,255,255,0.45)' }}>
                                    Layer: <span style={{ color: 'rgba(255,255,255,0.7)' }}>{selectedMarkerInfo.layerDisplayName}</span>
                                </div>
                            )}

                            <label style={{ ...checkboxRowStyle, marginBottom: 10 }} onClick={() => onEditOriginalLayerChange?.(!editOriginalLayer)}>
                                <input
                                    type="checkbox"
                                    checked={editOriginalLayer}
                                    onChange={() => {}}
                                    style={{ accentColor: '#ff9944', width: 16, height: 16 }}
                                />
                                <span style={{ fontSize: 12, color: 'rgba(255,255,255,0.85)' }}>
                                    Edit original layer
                                </span>
                            </label>
                            <div style={{ marginBottom: 4, fontSize: 10, color: editOriginalLayer ? 'rgba(255,160,50,0.8)' : 'rgba(255,255,255,0.35)', fontStyle: 'italic' }}>
                                {editOriginalLayer
                                    ? `Saving to ${selectedMarkerInfo.layerDisplayName || 'original layer'}`
                                    : 'Saving to usd_edits (session)'}
                            </div>

                            <div style={{ marginTop: 6, marginBottom: 6, fontSize: 11, color: 'rgba(255,255,255,0.5)', textTransform: 'uppercase', letterSpacing: 1 }}>Position</div>
                            <AxisRow axis="x" value={selectedMarkerInfo.x} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onMarkerNudgeTranslate ?? (() => {})} />
                            <AxisRow axis="y" value={selectedMarkerInfo.y} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onMarkerNudgeTranslate ?? (() => {})} />
                            <AxisRow axis="z" value={selectedMarkerInfo.z} smallStep={POS_STEP} largeStep={POS_LARGE} onNudge={onMarkerNudgeTranslate ?? (() => {})} />

                            <div style={{ marginTop: 10 }}>
                                <button
                                    style={{
                                        ...btnBase, width: '100%', padding: '7px 0', fontSize: 12, textAlign: 'center',
                                        backgroundColor: confirmingRemove ? 'rgba(220,50,50,0.7)' : 'rgba(180,50,50,0.4)',
                                        border: confirmingRemove ? '1px solid rgba(255,80,80,0.8)' : '1px solid rgba(220,70,70,0.4)',
                                    }}
                                    onClick={() => {
                                        if (confirmingRemove) {
                                            onRemoveMarker?.();
                                            setConfirmingRemove(false);
                                        } else {
                                            setConfirmingRemove(true);
                                        }
                                    }}
                                >
                                    {confirmingRemove ? 'Click again to confirm removal' : 'Remove Marker'}
                                </button>
                                {confirmingRemove && (
                                    <div style={{ marginTop: 4, fontSize: 10, color: 'rgba(255,100,100,0.8)', textAlign: 'center' }}>
                                        This will delete from {selectedMarkerInfo.layerDisplayName || 'its layer'}
                                    </div>
                                )}
                            </div>
                        </div>
                    )}
                </>
            )}

            {/* Save / Reset controls */}
            <div style={dividerStyle} />
            <div style={{ display: 'flex', gap: 6 }}>
                <button style={{ ...actionBtnStyle, backgroundColor: 'rgba(50,160,80,0.6)', border: '1px solid rgba(80,200,110,0.5)' }} onClick={onSave} title="Save edits to persistent sublayer">Save</button>
                <button style={{ ...actionBtnStyle, backgroundColor: 'rgba(180,140,30,0.5)', border: '1px solid rgba(220,180,50,0.5)' }} onClick={onResetSession} title="Revert this session's edits">Reset Session</button>
                <button style={{ ...actionBtnStyle, backgroundColor: 'rgba(180,50,50,0.5)', border: '1px solid rgba(220,70,70,0.5)' }} onClick={onHardReset} title="Clear ALL saved edits">Hard Reset</button>
            </div>

            {statusMessage && (
                <div style={{ marginTop: 8, padding: '6px 10px', backgroundColor: 'rgba(100,180,255,0.15)', borderRadius: 6, fontSize: 12, color: 'rgba(255,255,255,0.85)', textAlign: 'center' }}>
                    {statusMessage}
                </div>
            )}
        </div>
    );
};

export default UsdEditPanel;
