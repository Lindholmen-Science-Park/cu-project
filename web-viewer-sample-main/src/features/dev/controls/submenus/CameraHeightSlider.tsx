import React, { useCallback } from 'react';
import { useEnvironment } from '../../../streaming/contexts';

import { CU_DEFAULT_CAMERA_HEIGHT_M } from '../../../cu/constants';

const DEFAULT_HEIGHT = CU_DEFAULT_CAMERA_HEIGHT_M;
const MIN_HEIGHT = 0.90;
const MAX_HEIGHT = 1.85;
const STEP = 0.01;

function heightLabel(metres: number): string {
    if (metres <= 1.00) return 'Wheelchair';
    if (metres <= 1.20) return "Child's view";
    if (metres <= 1.40) return 'Short';
    if (metres <= 1.60) return 'Average';
    if (metres <= 1.75) return 'Tall';
    return 'Very tall';
}

const CameraHeightSlider: React.FC = () => {
    const env = useEnvironment();
    const value = env.cameraHeight;
    const onHeightChange = env.handleCameraHeightChange;

    const handleReset = useCallback(() => {
        onHeightChange?.(DEFAULT_HEIGHT);
    }, [onHeightChange]);

    return (
        <>
            <h4 className="controls-subtitle controls-subtitle--camera-height-block">Camera Height</h4>
            <div className="speed-control">
                <div className="speed-slider-container">
                    <input
                        type="range"
                        min={MIN_HEIGHT}
                        max={MAX_HEIGHT}
                        step={STEP}
                        value={value}
                        onChange={(e) => onHeightChange?.(parseFloat(e.target.value))}
                        className="speed-slider"
                    />
                    <div className="speed-display">
                        <span className="speed-value">{Number(value).toFixed(2)} m</span>
                        <span className="speed-label">{heightLabel(value)}</span>
                    </div>
                </div>
                {value !== DEFAULT_HEIGHT && (
                    <button
                        type="button"
                        className="control-mode-btn control-mode-btn--camera-height-reset"
                        onClick={handleReset}
                    >
                        Reset to default ({DEFAULT_HEIGHT.toFixed(2)} m)
                    </button>
                )}
            </div>
        </>
    );
};

export default CameraHeightSlider;
