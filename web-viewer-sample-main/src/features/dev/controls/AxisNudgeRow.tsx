import React, { useEffect, useRef, useState } from 'react';

export type AxisNudgeRowProps = {
    axis: 'x' | 'y' | 'z';
    value: number;
    smallStep: number;
    largeStep: number;
    onNudge: (dx: number, dy: number, dz: number) => void;
    label?: string;
    className?: string;
    decimals?: number;
};

/** X/Y/Z row with « ‹ value › » nudge buttons (matches USD Edit panel). */
const AxisNudgeRow: React.FC<AxisNudgeRowProps> = ({
    axis,
    value,
    smallStep,
    largeStep,
    onNudge,
    label,
    className = 'axis-nudge-row',
    decimals = 1,
}) => {
    const color = axis === 'x' ? '#ff6666' : axis === 'y' ? '#66cc66' : '#6699ff';
    const d = (v: number) => ({ x: axis === 'x' ? v : 0, y: axis === 'y' ? v : 0, z: axis === 'z' ? v : 0 });
    const fmt = (v: number) => v.toFixed(decimals);

    const [draft, setDraft] = useState(fmt(value));
    const focusedRef = useRef(false);
    useEffect(() => {
        if (!focusedRef.current) setDraft(fmt(value));
    }, [value, decimals]);

    const commit = () => {
        const parsed = parseFloat(draft);
        if (!Number.isFinite(parsed)) {
            setDraft(fmt(value));
            return;
        }
        const delta = parsed - value;
        if (Math.abs(delta) < 1e-4) {
            setDraft(fmt(value));
            return;
        }
        const a = d(delta);
        onNudge(a.x, a.y, a.z);
    };

    return (
        <div className={className}>
            <span className="axis-nudge-label" style={{ color }}>{label ?? axis.toUpperCase()}</span>
            <button type="button" className="axis-nudge-btn" onClick={() => { const a = d(-largeStep); onNudge(a.x, a.y, a.z); }} aria-label={`Decrease ${axis} large`}>&laquo;</button>
            <button type="button" className="axis-nudge-btn" onClick={() => { const a = d(-smallStep); onNudge(a.x, a.y, a.z); }} aria-label={`Decrease ${axis}`}>&lsaquo;</button>
            <input
                type="number"
                step="any"
                className="axis-nudge-input"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onFocus={(e) => { focusedRef.current = true; e.target.select(); }}
                onBlur={() => { focusedRef.current = false; commit(); }}
                onKeyDown={(e) => {
                    if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
                    else if (e.key === 'Escape') {
                        setDraft(fmt(value));
                        (e.target as HTMLInputElement).blur();
                    }
                }}
                aria-label={`${axis} position`}
            />
            <button type="button" className="axis-nudge-btn" onClick={() => { const a = d(smallStep); onNudge(a.x, a.y, a.z); }} aria-label={`Increase ${axis}`}>&rsaquo;</button>
            <button type="button" className="axis-nudge-btn" onClick={() => { const a = d(largeStep); onNudge(a.x, a.y, a.z); }} aria-label={`Increase ${axis} large`}>&raquo;</button>
        </div>
    );
};

export default AxisNudgeRow;
