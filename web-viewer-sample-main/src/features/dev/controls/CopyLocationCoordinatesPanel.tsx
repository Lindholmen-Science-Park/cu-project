import React, { useEffect, useState } from 'react';
import { useControl } from '../../streaming/contexts';

/** Same physical nudges as the old cm stage: ‹ = 1 cm, « = 10 cm. */
const POS_STEP = 0.01;
const POS_LARGE = 0.10;
const ROT_STEP = 1.0;
const ROT_LARGE = 45.0;

const panelStyle: React.CSSProperties = {
    position: 'fixed', bottom: 20, right: 20, minWidth: 280, maxWidth: 340,
    padding: 16, backgroundColor: 'rgba(0,0,0,0.88)',
    border: '1px solid rgba(255,200,80,0.45)', borderRadius: 12,
    backdropFilter: 'blur(14px)', boxShadow: '0 4px 24px rgba(0,0,0,0.5)',
    color: '#fff', fontSize: 13, zIndex: 1500, pointerEvents: 'auto',
    fontFamily: 'Lexend, system-ui, sans-serif',
};

const headerStyle: React.CSSProperties = { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 };

const btnBase: React.CSSProperties = {
    padding: '4px 10px', fontSize: 12, fontWeight: 600, color: '#fff',
    backgroundColor: 'rgba(255,255,255,0.12)', border: '1px solid rgba(255,255,255,0.2)',
    borderRadius: 6, cursor: 'pointer', transition: 'background-color 0.15s ease',
};

const nudgeBtnStyle: React.CSSProperties = { ...btnBase, padding: '6px 12px', fontSize: 13, fontWeight: 700, minWidth: 36, textAlign: 'center' };
const axisRowStyle: React.CSSProperties = { display: 'flex', alignItems: 'center', gap: 4, marginBottom: 4 };
const axisLabelStyle: React.CSSProperties = { width: 18, fontWeight: 700, fontSize: 14, textAlign: 'center' };
const actionBtnStyle: React.CSSProperties = { ...btnBase, flex: 1, padding: '7px 0', fontSize: 12, textAlign: 'center' };
const checkboxRowStyle: React.CSSProperties = { display: 'flex', alignItems: 'flex-start', gap: 8, cursor: 'pointer' };

const valueInputStyle: React.CSSProperties = {
    flex: 1, minWidth: 0, width: '100%', textAlign: 'center',
    fontFamily: 'Lexend, system-ui, sans-serif', fontSize: 12, color: '#e6e6e6',
    backgroundColor: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.12)',
    borderRadius: 4, padding: '3px 4px', outline: 'none',
};

const AxisRow: React.FC<{
    axis: 'x' | 'y' | 'z'; value: number; smallStep: number; largeStep: number;
    onNudge: (dx: number, dy: number, dz: number) => void; decimals?: number;
}> = ({ axis, value, smallStep, largeStep, onNudge, decimals = 1 }) => {
    const color = axis === 'x' ? '#ff4444' : axis === 'y' ? '#44cc44' : '#4488ff';
    const d = (v: number) => ({ x: axis === 'x' ? v : 0, y: axis === 'y' ? v : 0, z: axis === 'z' ? v : 0 });
    const fmt = (v: number) => v.toFixed(decimals);
    const [draft, setDraft] = useState(fmt(value));
    const focusedRef = React.useRef(false);
    useEffect(() => {
        if (!focusedRef.current) setDraft(fmt(value));
    }, [value, decimals]);

    const commit = () => {
        const parsed = parseFloat(draft);
        if (!Number.isFinite(parsed)) { setDraft(fmt(value)); return; }
        const delta = parsed - value;
        if (Math.abs(delta) < 1e-4) { setDraft(fmt(value)); return; }
        const a = d(delta);
        onNudge(a.x, a.y, a.z);
    };

    return (
        <div style={axisRowStyle}>
            <span style={{ ...axisLabelStyle, color }}>{axis.toUpperCase()}</span>
            <button type="button" style={nudgeBtnStyle} onClick={() => { const a = d(-largeStep); onNudge(a.x, a.y, a.z); }}>&laquo;</button>
            <button type="button" style={nudgeBtnStyle} onClick={() => { const a = d(-smallStep); onNudge(a.x, a.y, a.z); }}>&lsaquo;</button>
            <input
                type="number"
                step="any"
                className="usd-edit-axis-input"
                style={valueInputStyle}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onFocus={(e) => { focusedRef.current = true; e.target.select(); }}
                onBlur={() => { focusedRef.current = false; commit(); }}
                onKeyDown={(e) => {
                    if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
                    else if (e.key === 'Escape') { setDraft(fmt(value)); (e.target as HTMLInputElement).blur(); }
                }}
            />
            <button type="button" style={nudgeBtnStyle} onClick={() => { const a = d(smallStep); onNudge(a.x, a.y, a.z); }}>&rsaquo;</button>
            <button type="button" style={nudgeBtnStyle} onClick={() => { const a = d(largeStep); onNudge(a.x, a.y, a.z); }}>&raquo;</button>
        </div>
    );
};

const CopyLocationCoordinatesPanel: React.FC = () => {
    const ctrl = useControl();
    const probe = ctrl.copyLocationCoordinatesProbe;
    const placementArmed = ctrl.copyLocationCoordinatesPlacementArmed ?? false;
    const status = ctrl.copyLocationCoordinatesStatus;
    const includeFull = ctrl.copyLocationCoordinatesIncludeFullDiagnostic ?? false;

    return (
        <div style={panelStyle} role="dialog" aria-label="Copy location coordinates">
            <div style={headerStyle}>
                <strong style={{ fontSize: 14, color: '#ffd966' }}>Copy location coordinates</strong>
                <button type="button" style={btnBase} onClick={ctrl.handleCopyLocationCoordinatesToggle} aria-label="Exit">
                    ✕
                </button>
            </div>

            <p style={{ margin: '0 0 10px', fontSize: 11, color: '#a6a6a6', lineHeight: 1.4 }}>
                Temporary session marker only — nothing is saved to scene layers. Yellow arrow shows facing direction.
            </p>

            <button
                type="button"
                style={{
                    ...btnBase, width: '100%', padding: '8px 0', textAlign: 'center', marginBottom: 10,
                    backgroundColor: placementArmed ? 'rgba(255,180,30,0.6)' : 'rgba(50,160,80,0.6)',
                    border: placementArmed ? '1px solid rgba(255,200,50,0.7)' : '1px solid rgba(80,200,110,0.5)',
                }}
                onClick={ctrl.handleCopyLocationCoordinatesArmPlacement}
            >
                {placementArmed ? 'Click scene to place...' : probe ? 'Re-place on ground' : 'Place on ground'}
            </button>

            {probe && (
                <>
                    <div style={{ marginBottom: 6, fontSize: 11, color: '#808080', textTransform: 'uppercase', letterSpacing: 1 }}>Position (m)</div>
                    <AxisRow axis="x" value={probe.x} smallStep={POS_STEP} largeStep={POS_LARGE} decimals={3} onNudge={ctrl.handleCopyLocationCoordinatesNudgeTranslate} />
                    <AxisRow axis="y" value={probe.y} smallStep={POS_STEP} largeStep={POS_LARGE} decimals={3} onNudge={ctrl.handleCopyLocationCoordinatesNudgeTranslate} />
                    <AxisRow axis="z" value={probe.z} smallStep={POS_STEP} largeStep={POS_LARGE} decimals={3} onNudge={ctrl.handleCopyLocationCoordinatesNudgeTranslate} />

                    <div style={{ marginTop: 8, marginBottom: 6, fontSize: 11, color: '#808080', textTransform: 'uppercase', letterSpacing: 1 }}>Rotation (facing)</div>
                    <AxisRow axis="x" value={probe.rotX} smallStep={ROT_STEP} largeStep={ROT_LARGE} onNudge={ctrl.handleCopyLocationCoordinatesNudgeRotate} />
                    <AxisRow axis="y" value={probe.rotY} smallStep={ROT_STEP} largeStep={ROT_LARGE} onNudge={ctrl.handleCopyLocationCoordinatesNudgeRotate} />
                    <AxisRow axis="z" value={probe.rotZ} smallStep={ROT_STEP} largeStep={ROT_LARGE} onNudge={ctrl.handleCopyLocationCoordinatesNudgeRotate} />

                    <div style={{ marginTop: 10 }}>
                        <button
                            type="button"
                            style={{ ...actionBtnStyle, marginBottom: 6 }}
                            onClick={ctrl.handleCopyLocationCoordinatesWorldTransform}
                            title={includeFull ? 'Copy CMS geo placement + full USD diagnostic' : 'Copy placement (crs, coordinates, axisOrder, rotation)'}
                        >
                            Copy location JSON
                        </button>
                        <label htmlFor="copy-location-coordinates-full-diagnostic" style={{ ...checkboxRowStyle, marginBottom: 8, minHeight: 44 }}>
                            <input
                                id="copy-location-coordinates-full-diagnostic"
                                type="checkbox"
                                checked={includeFull}
                                onChange={(e) => ctrl.setCopyLocationCoordinatesIncludeFullDiagnostic?.(e.target.checked)}
                                style={{ accentColor: '#ffd966', width: 18, height: 18, flexShrink: 0 }}
                            />
                            <span style={{ fontSize: 12, color: '#d9d9d9', lineHeight: 1.35 }}>
                                Include full diagnostic (USD world matrix, quaternion, usdWorld)
                            </span>
                        </label>
                    </div>
                </>
            )}

            {status?.message && (
                <div style={{
                    marginTop: 8, padding: '6px 10px', borderRadius: 6, fontSize: 12, textAlign: 'center',
                    color: status.status === 'error' ? '#ff8a8a' : '#b8e6b8',
                    backgroundColor: status.status === 'error' ? 'rgba(220,50,50,0.15)' : 'rgba(50,200,80,0.12)',
                }}>
                    {status.message}
                </div>
            )}
        </div>
    );
};

export default CopyLocationCoordinatesPanel;
