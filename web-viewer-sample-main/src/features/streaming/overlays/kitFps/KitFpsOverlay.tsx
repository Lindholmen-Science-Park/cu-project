import React, { useSyncExternalStore } from 'react';
import { useAppMode } from '../../contexts';
import { getKitFpsSample, subscribeKitFps } from './kitFpsStore';
import './KitFpsOverlay.css';

const KitFpsOverlay: React.FC = () => {
    const { showKitFpsOverlay } = useAppMode();
    const sample = useSyncExternalStore(subscribeKitFps, getKitFpsSample, getKitFpsSample);

    if (!showKitFpsOverlay) return null;

    const fpsLabel = sample ? sample.fps.toFixed(0) : '—';
    const dtLabel = sample ? `${sample.dtAvgMs.toFixed(0)} ms` : '—';
    const ratioLabel = sample ? sample.dtWall.toFixed(2) : '—';

    return (
        <div className="kit-fps-overlay" aria-hidden="true">
            <div className="kit-fps-overlay__fps">{fpsLabel} FPS</div>
            <div className="kit-fps-overlay__meta">
                dt {dtLabel} · dt/wall {ratioLabel}
            </div>
        </div>
    );
};

export default KitFpsOverlay;
