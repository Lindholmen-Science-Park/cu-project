import React, { useEffect, useState } from 'react';

type SubMode = 'transform' | 'vertices';
type Phase = 'idle' | 'selectMesh' | 'selectVertex' | 'selectPrim' | 'primSelected';

interface TransformInfo {
    primPath: string;
    primName: string;
    x: number; y: number; z: number;
    rotX: number; rotY: number; rotZ: number;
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
}) => {
    const [statusMessage, setStatusMessage] = useState<string | null>(null);

    useEffect(() => {
        if (saveStatus?.message) {
            setStatusMessage(saveStatus.message);
            const timer = window.setTimeout(() => setStatusMessage(null), 4000);
            return () => window.clearTimeout(timer);
        }
    }, [saveStatus]);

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
