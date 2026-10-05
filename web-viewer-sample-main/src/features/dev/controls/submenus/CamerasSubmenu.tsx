import React, { useCallback } from 'react';
import { FIXED_CAMERAS } from '../../../streaming/messaging';
import { useEnvironment, useControl } from '../../../streaming/contexts';
import CameraHeightSlider from './CameraHeightSlider';

interface Props {
    onCameraChange?: (cameraType: string) => void;
    closeMenu: () => void;
}

const CamerasSubmenu: React.FC<Props> = ({ onCameraChange: onCameraChangeProp, closeMenu }) => {
    const env = useEnvironment();
    const ctrl = useControl();

    const currentCamera = env.currentCamera;
    const onCameraChange = onCameraChangeProp ?? env.handleCameraChange;
    const activeFixedCamera = env.activeFixedCamera;
    const placedCameras = env.placedCameras ?? [];
    const onRemovePlacedCamera = env.handleRemovePlacedCamera;
    const cameraPlacementEnabled = ctrl.cameraPlacementEnabled;
    const onCameraPlacementToggle = ctrl.handleCameraPlacementToggle;
    const crowdDensityActive = env.crowdDensityActive;
    const heatmapVizActive = env.heatmapVizActive;
    const cameraDataPlayback = env.cameraDataPlayback;
    const onCrowdDensityToggle = env.handleCrowdDensityToggle;
    const onCameraDataHeatmapToggle = env.handleCameraDataHeatmapToggle;
    const onCameraDataPlaybackChange = env.handleCameraDataPlaybackChange;
    const cameraDataTrackerActive = env.cameraDataTrackerActive;
    const onCameraDataTrackerToggle = env.handleCameraDataTrackerToggle;
    const cameraAreaCubesVisible = env.cameraAreaCubesVisible;
    const onCameraAreaCubesToggle = env.handleCameraAreaCubesToggle;
    const cameraDataCalcActive = env.cameraDataCalcActive;
    const cameraDataCalcBaking = env.cameraDataCalcBaking;
    const onCameraDataCalcToggle = env.handleCameraDataCalcToggle;
    const onOpenCameraPathfindingWidget = useCallback(() => env.setCameraPathfindingWidgetOpen(true), [env.setCameraPathfindingWidgetOpen]);

    const onFixedCameraChange = useCallback(
        (cameraId: string | null) => env.handleFixedCameraChange(cameraId, ctrl.controlMode),
        [env.handleFixedCameraChange, ctrl.controlMode],
    );

    return (
        <div className="controls-submenu">
            <button className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
            <h3 className="controls-menu-title">Cameras</h3>

            <h4 className="controls-subtitle">Camera View</h4>
            <div className="controls-menu-buttons">
                <button className={`controls-menu-button ${currentCamera === 'first_person' ? 'active' : ''}`} onClick={() => onCameraChange('first_person')}>
                    <div className="controls-button-icon">👤</div><span>First Person</span>
                </button>
                <button className={`controls-menu-button ${currentCamera === 'bird_eye' ? 'active' : ''}`} onClick={() => onCameraChange('bird_eye')}>
                    <div className="controls-button-icon">🦅</div><span>Bird's Eye</span>
                </button>
                <button className={`controls-menu-button ${currentCamera === 'space' ? 'active' : ''}`} onClick={() => onCameraChange('space')}>
                    <div className="controls-button-icon">🌍</div><span>Space</span>
                </button>
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Cesium Ion</h4>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className={`controls-menu-button ${ctrl.cesiumIonEnabled ? 'active' : ''}`}
                    disabled={!ctrl.cesiumIonTokenAvailable && !ctrl.cesiumIonEnabled}
                    onClick={() => { ctrl.handleCesiumIonToggle(); closeMenu(); }}
                >
                    <div className="controls-button-icon">{ctrl.cesiumIonEnabled ? '🛰️' : '🚫'}</div>
                    <span>{ctrl.cesiumIonEnabled ? 'Disable satellite tiles' : 'Enable satellite tiles'}</span>
                </button>
            </div>
            <p className="controls-menu-hint">
                {ctrl.cesiumIonTokenAvailable
                    ? 'Kit bird\u2019s-eye backdrop + Space globe Ion imagery. Turn off to save quota.'
                    : 'CESIUM_ION_TOKEN is not set in .env — satellite tiles unavailable.'}
            </p>

            {currentCamera === 'first_person' && (
                <CameraHeightSlider />
            )}

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Scene Cameras</h4>
            <div className="control-mode-toggle" style={{ flexWrap: 'wrap' }}>
                <button className={`control-mode-btn ${!activeFixedCamera || activeFixedCamera === '' ? 'active' : ''}`} onClick={() => { onFixedCameraChange(null); closeMenu(); }}>Off</button>
                {FIXED_CAMERAS.map((cam) => (
                    <button
                        key={cam.id}
                        className={`control-mode-btn ${activeFixedCamera === cam.id ? 'active' : ''}`}
                        onClick={() => { onFixedCameraChange(cam.id); closeMenu(); }}
                    >
                        {cam.label}
                    </button>
                ))}
            </div>
            <p className="controls-menu-hint">Watch from a fixed camera. Use Prev / Next bar to cycle.</p>

            {placedCameras.length > 0 && (<>
                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Placed Cameras</h4>
                <div className="control-mode-toggle" style={{ flexDirection: 'column', gap: 4 }}>
                    {placedCameras.map((cam) => (
                        <div key={cam.id} style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                            <button
                                className={`control-mode-btn ${activeFixedCamera === cam.id ? 'active' : ''}`}
                                style={{ flex: 1 }}
                                onClick={() => { onFixedCameraChange(activeFixedCamera === cam.id ? null : cam.id); closeMenu(); }}
                            >
                                {cam.label}
                            </button>
                            {onRemovePlacedCamera && (
                                <button
                                    className="control-mode-btn"
                                    style={{ flex: 'none', padding: '4px 8px', fontSize: 12, color: '#ff5555' }}
                                    onClick={() => onRemovePlacedCamera(cam.id)}
                                    title="Remove camera"
                                >
                                    X
                                </button>
                            )}
                        </div>
                    ))}
                </div>
                <p className="controls-menu-hint">Drag to rotate when viewing a placed camera.</p>
            </>)}

            {onCameraPlacementToggle && (
                <div style={{ marginTop: 10 }}>
                    <button
                        className={`controls-menu-button ${cameraPlacementEnabled ? 'active' : ''}`}
                        onClick={() => { onCameraPlacementToggle(); closeMenu(); }}
                    >
                        <div className="controls-button-icon">{cameraPlacementEnabled ? '📹' : '📷'}</div>
                        <span>{cameraPlacementEnabled ? 'Disable Camera Placement' : 'Enable Camera Placement'}</span>
                    </button>
                </div>
            )}

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>CU venue map (dev)</h4>
            <p className="controls-menu-hint">
                When enabled, the venue map Sensory data sheet can pick a time period.
                Off leaves Live only, which is what the citizen UI shows.
            </p>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className={`controls-menu-button ${ctrl.cuSensoryTimePeriodEnabled ? 'active' : ''}`}
                    onClick={() => {
                        ctrl.handleCuSensoryTimePeriodToggle();
                        closeMenu();
                    }}
                >
                    <div className="controls-button-icon">{ctrl.cuSensoryTimePeriodEnabled ? '📅' : '⏱️'}</div>
                    <span>
                        {ctrl.cuSensoryTimePeriodEnabled
                            ? 'Sensory time period ON'
                            : 'Sensory time period OFF'}
                    </span>
                </button>
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Camera Data Visualization</h4>
            <div className="control-mode-toggle">
                <button
                    className={`control-mode-btn ${crowdDensityActive ? 'active' : ''}`}
                    onClick={() => onCrowdDensityToggle()}
                >
                    Crowd density
                </button>
                <button className={`control-mode-btn ${heatmapVizActive ? 'active' : ''}`} onClick={() => onCameraDataHeatmapToggle()}>Heatmap</button>
                <button className={`control-mode-btn ${cameraDataTrackerActive ? 'active' : ''}`} onClick={() => onCameraDataTrackerToggle()}>Sphere Tracker</button>
            </div>
            <p className="controls-menu-hint">In-world overlay from Main Exit sensor data. Works in first-person or bird&apos;s-eye — Scene Camera can stay Off.</p>
            {crowdDensityActive && (
                <>
                    <p className="controls-menu-hint" style={{ marginTop: 6 }}>Timeline scrubber — use Show all for the full clip.</p>
                    <p className="controls-menu-hint" style={{ marginTop: 6 }}>Playback</p>
                    <div className="control-mode-toggle">
                        <button
                            className={`control-mode-btn ${cameraDataPlayback === 'loop' ? 'active' : ''}`}
                            onClick={() => onCameraDataPlaybackChange('loop')}
                        >
                            Live loop
                        </button>
                        <button
                            className={`control-mode-btn ${cameraDataPlayback === 'timeline' ? 'active' : ''}`}
                            onClick={() => onCameraDataPlaybackChange('timeline')}
                        >
                            Timeline
                        </button>
                    </div>
                </>
            )}
            {heatmapVizActive && (
                <>
                    <p className="controls-menu-hint" style={{ marginTop: 6 }}>Playback</p>
                    <div className="control-mode-toggle">
                        <button
                            className={`control-mode-btn ${cameraDataPlayback === 'loop' ? 'active' : ''}`}
                            onClick={() => onCameraDataPlaybackChange('loop')}
                        >
                            Live loop
                        </button>
                        <button
                            className={`control-mode-btn ${cameraDataPlayback === 'timeline' ? 'active' : ''}`}
                            onClick={() => onCameraDataPlaybackChange('timeline')}
                        >
                            Timeline
                        </button>
                    </div>
                </>
            )}

            {onCameraAreaCubesToggle && (<>
                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Camera Coverage</h4>
                <div className="control-mode-toggle">
                    <button className={`control-mode-btn ${!cameraAreaCubesVisible ? 'active' : ''}`} onClick={() => { if (cameraAreaCubesVisible) onCameraAreaCubesToggle(); closeMenu(); }}>Off</button>
                    <button className={`control-mode-btn ${cameraAreaCubesVisible ? 'active' : ''}`} onClick={() => { if (!cameraAreaCubesVisible) onCameraAreaCubesToggle(); closeMenu(); }}>Show Areas</button>
                </div>
            </>)}

            {onCameraDataCalcToggle && (<>
                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Camera Data → Pathfinding</h4>
                <div className="control-mode-toggle">
                    <button className={`control-mode-btn ${!cameraDataCalcActive ? 'active' : ''}`} disabled={cameraDataCalcBaking} onClick={() => { if (cameraDataCalcActive) onCameraDataCalcToggle(); }}>Off</button>
                    <button className={`control-mode-btn ${cameraDataCalcActive ? 'active' : ''}`} disabled={cameraDataCalcBaking} onClick={() => { if (!cameraDataCalcActive) onCameraDataCalcToggle(); }}>Active</button>
                </div>
                {cameraDataCalcBaking && <div className="navmesh-baking-indicator">Rebaking NavMesh with camera areas...</div>}
                {cameraDataCalcActive && onOpenCameraPathfindingWidget != null && (
                    <button className="controls-menu-button" onClick={() => { onOpenCameraPathfindingWidget(); closeMenu(); }} style={{ marginTop: 8 }}>
                        <div className="controls-button-icon">📊</div><span>Pathfinding costs…</span>
                    </button>
                )}
            </>)}
        </div>
    );
};

export default CamerasSubmenu;
