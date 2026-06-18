import React, { useCallback, useMemo } from 'react';
import { useEnvironment } from '../contexts';
import { stopRangeSliderKeyPropagation } from '../utils/immersiveMediaKeyboard';
import { crowdDensityTimelineDefaultPosition, useDraggablePanel } from './useDraggablePanel';
import './HeatmapTimelineBar.css';

const FAUX_DAY_TICKS = ['08:00', '12:00', '16:00', '19:00', '00:00'] as const;
const POSITION_STORAGE_KEY = 'goteverse.crowdDensityTimeline.pos.v1';

const HeatmapTimelineBar: React.FC = () => {
    const {
        cameraDataVizActive,
        cameraDataVizStyle,
        heatmapPlayback,
        heatmapTimelineMeta: meta,
        handleHeatmapTimelineScrub,
        handleHeatmapTimelineShowAll,
        handleCameraDataVizStyleChange,
    } = useEnvironment();

    const { panelRef, pos, dragging, onDragHandlePointerDown } = useDraggablePanel({
        storageKey: POSITION_STORAGE_KEY,
        getDefaultPosition: crowdDensityTimelineDefaultPosition,
    });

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

    if (!cameraDataVizActive || heatmapPlayback !== 'timeline' || !meta) {
        return null;
    }

    return (
        <div
            ref={panelRef}
            className={`heatmap-timeline-bar${dragging ? ' heatmap-timeline-bar--dragging' : ''}`}
            style={{ left: pos.x, top: pos.y }}
            role="region"
            aria-label="Crowd density timeline"
        >
            <div className="heatmap-timeline-bar__inner">
                <div
                    className="heatmap-timeline-bar__drag-handle"
                    onPointerDown={onDragHandlePointerDown}
                    title="Drag to move"
                >
                    <span className="heatmap-timeline-bar__grip" aria-hidden="true" />
                    <span className="heatmap-timeline-bar__title">Crowd density</span>
                    <span className="heatmap-timeline-bar__drag-hint">Drag</span>
                </div>

                <div className="heatmap-timeline-bar__header">
                    <div className="heatmap-timeline-bar__style-toggle" role="group" aria-label="Display style">
                        <button
                            type="button"
                            className={`heatmap-timeline-bar__style-btn${cameraDataVizStyle === 'floor' ? ' active' : ''}`}
                            onClick={() => handleCameraDataVizStyleChange('floor')}
                            aria-pressed={cameraDataVizStyle === 'floor'}
                        >
                            Floor
                        </button>
                        <button
                            type="button"
                            className={`heatmap-timeline-bar__style-btn${cameraDataVizStyle === 'cloud' ? ' active' : ''}`}
                            onClick={() => handleCameraDataVizStyleChange('cloud')}
                            aria-pressed={cameraDataVizStyle === 'cloud'}
                        >
                            Point cloud
                        </button>
                    </div>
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
                    aria-label="Crowd density time"
                />

                <div className="heatmap-timeline-bar__ticks" aria-hidden="true">
                    {FAUX_DAY_TICKS.map((tick) => (
                        <span key={tick} className="heatmap-timeline-bar__tick">{tick}</span>
                    ))}
                </div>

                <div className="heatmap-timeline-bar__current" aria-live="polite">
                    {currentLabel}
                    {isFullRange ? ' · full clip' : ''}
                    {cameraDataVizStyle === 'cloud' ? ' · point cloud' : ' · floor'}
                </div>
            </div>
        </div>
    );
};

export default HeatmapTimelineBar;
