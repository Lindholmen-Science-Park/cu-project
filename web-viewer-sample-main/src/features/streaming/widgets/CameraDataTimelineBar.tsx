import React, { useCallback, useMemo } from 'react';
import { useEnvironment } from '../contexts';
import { stopRangeSliderKeyPropagation } from '../utils/immersiveMediaKeyboard';
import { crowdDensityTimelineDefaultPosition, useDraggablePanel } from './useDraggablePanel';
import './CameraDataTimelineBar.css';

const FAUX_DAY_TICKS = ['08:00', '12:00', '16:00', '19:00', '00:00'] as const;
const POSITION_STORAGE_KEY = 'goteverse.crowdDensityTimeline.pos.v1';

const CameraDataTimelineBar: React.FC = () => {
    const {
        crowdDensityActive,
        heatmapVizActive,
        cameraDataPlayback,
        cameraDataTimelineMeta: meta,
        handleCameraDataTimelineScrub,
        handleCameraDataTimelineShowAll,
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
    const panelTitle = crowdDensityActive ? 'Crowd density' : 'Heatmap';

    const onSliderChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
        const bin = parseInt(e.target.value, 10);
        if (!Number.isFinite(bin)) return;
        handleCameraDataTimelineScrub(bin, bin);
    }, [handleCameraDataTimelineScrub]);

    const vizActive = crowdDensityActive || heatmapVizActive;
    if (!vizActive || cameraDataPlayback !== 'timeline' || !meta) {
        return null;
    }

    return (
        <div
            ref={panelRef}
            className={`camera-data-timeline${dragging ? ' camera-data-timeline--dragging' : ''}`}
            style={{ left: pos.x, top: pos.y }}
            role="region"
            aria-label={`${panelTitle} timeline`}
        >
            <div className="camera-data-timeline__inner">
                <div
                    className="camera-data-timeline__drag-handle"
                    onPointerDown={onDragHandlePointerDown}
                    title="Drag to move"
                >
                    <span className="camera-data-timeline__grip" aria-hidden="true" />
                    <span className="camera-data-timeline__title">{panelTitle}</span>
                    <span className="camera-data-timeline__drag-hint">Drag</span>
                </div>

                <div className="camera-data-timeline__header">
                    <button
                        type="button"
                        className={`camera-data-timeline__all-btn${isFullRange ? ' active' : ''}`}
                        onClick={handleCameraDataTimelineShowAll}
                        aria-pressed={isFullRange}
                    >
                        Show all
                    </button>
                </div>

                <div className="camera-data-timeline__chart" aria-hidden="true">
                    {meta.bins.map((bin) => {
                        const h = Math.max(4, Math.round((bin.activity / maxActivity) * 100));
                        return (
                            <div
                                key={bin.index}
                                className={`camera-data-timeline__bar${bin.index === selectedBin ? ' selected' : ''}`}
                                style={{ height: `${h}%` }}
                            />
                        );
                    })}
                </div>

                <input
                    type="range"
                    className="camera-data-timeline__slider"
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
                    aria-label={`${panelTitle} time`}
                />

                <div className="camera-data-timeline__ticks" aria-hidden="true">
                    {FAUX_DAY_TICKS.map((tick) => (
                        <span key={tick} className="camera-data-timeline__tick">{tick}</span>
                    ))}
                </div>

                <div className="camera-data-timeline__current" aria-live="polite">
                    {currentLabel}
                    {isFullRange ? ' · full clip' : ''}
                </div>
            </div>
        </div>
    );
};

export default CameraDataTimelineBar;
