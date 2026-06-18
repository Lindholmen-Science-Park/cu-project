import React, { useCallback, useMemo } from 'react';
import { useEnvironment } from '../contexts';
import { stopRangeSliderKeyPropagation } from '../utils/immersiveMediaKeyboard';
import './HeatmapTimelineBar.css';

const FAUX_DAY_TICKS = ['08:00', '12:00', '16:00', '19:00', '00:00'] as const;

const HeatmapTimelineBar: React.FC = () => {
    const {
        cameraDataHeatmapActive,
        heatmapPlayback,
        heatmapTimelineMeta: meta,
        handleHeatmapTimelineScrub,
        handleHeatmapTimelineShowAll,
    } = useEnvironment();

    const binCount = meta?.binCount ?? 0;
    const maxBin = Math.max(0, binCount - 1);
    const selectedBin = meta?.selectedStartBin ?? 0;
    const isFullRange = meta != null && meta.selectedStartBin === 0 && meta.selectedEndBin === maxBin;

    const maxActivity = useMemo(() => {
        if (!meta?.bins?.length) return 1;
        return Math.max(1, ...meta.bins.map((b) => b.activity));
    }, [meta]);

    const currentLabel = meta?.bins[selectedBin]?.label ?? FAUX_DAY_TICKS[0];

    const onSliderChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
        const bin = parseInt(e.target.value, 10);
        if (!Number.isFinite(bin)) return;
        handleHeatmapTimelineScrub(bin, bin);
    }, [handleHeatmapTimelineScrub]);

    if (!cameraDataHeatmapActive || heatmapPlayback !== 'timeline' || !meta) {
        return null;
    }

    return (
        <div className="heatmap-timeline-bar" role="region" aria-label="Heatmap timeline">
            <div className="heatmap-timeline-bar__inner">
                <div className="heatmap-timeline-bar__header">
                    <span className="heatmap-timeline-bar__title">Crowd density</span>
                    <button
                        type="button"
                        className={`heatmap-timeline-bar__all-btn${isFullRange ? ' active' : ''}`}
                        onClick={handleHeatmapTimelineShowAll}
                        aria-pressed={isFullRange}
                    >
                        Show all
                    </button>
                </div>

                <div className="heatmap-timeline-bar__chart" aria-hidden="true">
                    {meta.bins.map((bin) => {
                        const h = Math.max(4, Math.round((bin.activity / maxActivity) * 100));
                        return (
                            <div
                                key={bin.index}
                                className={`heatmap-timeline-bar__bar${bin.index === selectedBin ? ' selected' : ''}`}
                                style={{ height: `${h}%` }}
                            />
                        );
                    })}
                </div>

                <input
                    type="range"
                    className="heatmap-timeline-bar__slider"
                    min={0}
                    max={maxBin}
                    step={1}
                    value={selectedBin}
                    onChange={onSliderChange}
                    onKeyDown={stopRangeSliderKeyPropagation}
                    aria-valuemin={0}
                    aria-valuemax={maxBin}
                    aria-valuenow={selectedBin}
                    aria-valuetext={currentLabel}
                    aria-label="Heatmap time"
                />

                <div className="heatmap-timeline-bar__ticks" aria-hidden="true">
                    {FAUX_DAY_TICKS.map((tick) => (
                        <span key={tick} className="heatmap-timeline-bar__tick">{tick}</span>
                    ))}
                </div>

                <div className="heatmap-timeline-bar__current" aria-live="polite">
                    {currentLabel}
                    {isFullRange ? ' · full clip' : ''}
                </div>
            </div>
        </div>
    );
};

export default HeatmapTimelineBar;
