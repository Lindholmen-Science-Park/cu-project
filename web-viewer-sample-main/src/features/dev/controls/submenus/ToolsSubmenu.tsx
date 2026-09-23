import React, { useCallback, useState } from 'react';
import { sendMessage } from '../../../streaming/messaging';
import { useEnvironment, useControl, useAppUI, useNavigation, useAppMode } from '../../../streaming/contexts';

interface Props {
    closeMenu: () => void;
}

const ToolsSubmenu: React.FC<Props> = ({ closeMenu }) => {
    const [cmsPickCollidersVisible, setCmsPickCollidersVisible] = useState(false);
    const [cmsMarkersVisible, setCmsMarkersVisible] = useState(false);
    const appUI = useAppUI();
    const viewportCaptureStatus = appUI.viewportCaptureStatus;
    const env = useEnvironment();
    const ctrl = useControl();
    const nav = useNavigation();
    const { showKitFpsOverlay, setShowKitFpsOverlay } = useAppMode();

    const markerPlacementEnabled = ctrl.markerPlacementEnabled;
    const onMarkerPlacementToggle = ctrl.handleMarkerPlacementToggle;
    const incidentPlacementEnabled = ctrl.incidentPlacementEnabled;
    const onIncidentPlacementToggle = ctrl.handleIncidentPlacementToggle;
    const usdEditMode = ctrl.usdEditMode;
    const onUsdEditToggle = ctrl.handleUsdEditToggle;
    const copyLocationCoordinatesMode = ctrl.copyLocationCoordinatesMode;
    const onCopyLocationCoordinatesToggle = ctrl.handleCopyLocationCoordinatesToggle;
    const cameraDepthStatus = env.cameraDepthStatus;
    const cameraDepthPointCount = env.cameraDepthPointCount;
    const cameraDepthObstacleCount = env.cameraDepthObstacleCount;
    const cameraDepthPointsVisible = env.cameraDepthPointsVisible;
    const cameraDepthAreasVisible = env.cameraDepthAreasVisible;
    const onCameraDepthCapture = env.handleCameraDepthCapture;
    const onCameraDepthDetectObstacles = env.handleCameraDepthDetectObstacles;
    const onCameraDepthClear = env.handleCameraDepthClear;
    const onCameraDepthTogglePoints = env.handleCameraDepthTogglePoints;
    const onCameraDepthToggleAreas = env.handleCameraDepthToggleAreas;

    const doSnapshotCapture = useCallback((filePrefix = 'snapshot') => {
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video || video.readyState < 2) return;
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        ctx.drawImage(video, 0, 0);
        const link = document.createElement('a');
        link.download = `${filePrefix}_${new Date().toISOString().replace(/[:.]/g, '-')}.png`;
        link.href = canvas.toDataURL('image/png');
        link.click();
    }, []);

    const doRenderedCapture = useCallback(() => {
        sendMessage('viewportCaptureRequest', { format: 'jpeg' });
    }, []);

    const handleCmsPickCollidersToggle = useCallback(() => {
        const next = !cmsPickCollidersVisible;
        setCmsPickCollidersVisible(next);
        sendMessage('devCmsPickCollidersShow', { visible: next });
    }, [cmsPickCollidersVisible]);

    const handleCmsMarkersToggle = useCallback(() => {
        const next = !cmsMarkersVisible;
        setCmsMarkersVisible(next);
        sendMessage('devCmsMarkersShow', { visible: next });
    }, [cmsMarkersVisible]);

    return (
        <div className="controls-submenu">
            <button className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
            <h3 className="controls-menu-title">Tools</h3>

            <div className="controls-menu-buttons">
                <button className={`controls-menu-button ${markerPlacementEnabled ? 'active' : ''}`} onClick={() => { onMarkerPlacementToggle(); closeMenu(); }}>
                    <div className="controls-button-icon">{markerPlacementEnabled ? '📍' : '🚫'}</div><span>{markerPlacementEnabled ? 'Disable Markers' : 'Enable Markers'}</span>
                </button>
                {onIncidentPlacementToggle && (
                    <button className={`controls-menu-button ${incidentPlacementEnabled ? 'active' : ''}`} onClick={() => { onIncidentPlacementToggle(); closeMenu(); }}>
                        <div className="controls-button-icon">{incidentPlacementEnabled ? '⚠️' : '🚧'}</div><span>{incidentPlacementEnabled ? 'Disable incidents' : 'Create incident'}</span>
                    </button>
                )}
                {onUsdEditToggle && (
                    <button className={`controls-menu-button ${usdEditMode ? 'active' : ''}`} onClick={() => { onUsdEditToggle(); closeMenu(); }}>
                        <div className="controls-button-icon">{usdEditMode ? '🔴' : '🔵'}</div><span>{usdEditMode ? 'Exit USD Edit' : 'USD Editing'}</span>
                    </button>
                )}
                {onCopyLocationCoordinatesToggle && (
                    <button className={`controls-menu-button ${copyLocationCoordinatesMode ? 'active' : ''}`} onClick={() => { onCopyLocationCoordinatesToggle(); closeMenu(); }}>
                        <div className="controls-button-icon">{copyLocationCoordinatesMode ? '📌' : '📋'}</div><span>{copyLocationCoordinatesMode ? 'Exit' : 'Copy location coordinates'}</span>
                    </button>
                )}
                <button
                    type="button"
                    className={`controls-menu-button ${showKitFpsOverlay ? 'active' : ''}`}
                    onClick={() => {
                        setShowKitFpsOverlay(!showKitFpsOverlay);
                        closeMenu();
                    }}
                    aria-pressed={showKitFpsOverlay}
                >
                    <div className="controls-button-icon">{showKitFpsOverlay ? '🔢' : '⬜'}</div>
                    <span>{showKitFpsOverlay ? 'Hide FPS overlay' : 'Show FPS overlay'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${cmsPickCollidersVisible ? 'active' : ''}`}
                    onClick={() => {
                        handleCmsPickCollidersToggle();
                        closeMenu();
                    }}
                    aria-pressed={cmsPickCollidersVisible}
                >
                    <div className="controls-button-icon">{cmsPickCollidersVisible ? '🟪' : '⬜'}</div>
                    <span>{cmsPickCollidersVisible ? 'Hide CMS pick boxes' : 'Show CMS pick boxes'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${cmsMarkersVisible ? 'active' : ''}`}
                    onClick={() => {
                        handleCmsMarkersToggle();
                        closeMenu();
                    }}
                    aria-pressed={cmsMarkersVisible}
                >
                    <div className="controls-button-icon">{cmsMarkersVisible ? '🔵' : '⬜'}</div>
                    <span>{cmsMarkersVisible ? 'Hide CMS markers' : 'Show CMS markers'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${nav.nodePlannerOpen ? 'active' : ''}`}
                    onClick={() => {
                        if (nav.nodePlannerOpen) {
                            nav.closeNodePlanner();
                        } else {
                            nav.openNodePlanner();
                        }
                        closeMenu();
                    }}
                    aria-pressed={nav.nodePlannerOpen}
                >
                    <div className="controls-button-icon">{nav.nodePlannerOpen ? '🟢' : '🕸️'}</div>
                    <span>{nav.nodePlannerOpen ? 'Close Node Planner' : 'Node Planner'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${nav.navmeshDebugOverlayVisible ? 'active' : ''}`}
                    onClick={() => {
                        nav.handleNavmeshDebugOverlayToggle();
                        closeMenu();
                    }}
                    aria-pressed={nav.navmeshDebugOverlayVisible}
                >
                    <div className="controls-button-icon">{nav.navmeshDebugOverlayVisible ? '✅' : '🟦'}</div>
                    <span>{nav.navmeshDebugOverlayVisible ? 'Hide NavMesh' : 'Show NavMesh'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${nav.colliderDebugOverlayVisible ? 'active' : ''}`}
                    onClick={() => {
                        nav.handleColliderDebugOverlayToggle();
                        closeMenu();
                    }}
                    aria-pressed={nav.colliderDebugOverlayVisible}
                >
                    <div className="controls-button-icon">{nav.colliderDebugOverlayVisible ? '🟧' : '⬜'}</div>
                    <span>{nav.colliderDebugOverlayVisible ? 'Hide colliders' : 'Show colliders'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${nav.playerFlyMode ? 'active' : ''}`}
                    onClick={() => {
                        nav.handlePlayerFlyModeToggle();
                        closeMenu();
                    }}
                    aria-pressed={nav.playerFlyMode}
                >
                    <div className="controls-button-icon">{nav.playerFlyMode ? '🕊️' : '🚶'}</div>
                    <span>{nav.playerFlyMode ? 'Exit fly mode' : 'Fly mode'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${nav.accessibilityDiffVisible ? 'active' : ''}`}
                    onClick={() => {
                        nav.handleAccessibilityDiffToggle();
                        closeMenu();
                    }}
                    aria-pressed={nav.accessibilityDiffVisible}
                >
                    <div className="controls-button-icon">{nav.accessibilityDiffVisible ? '⛔' : '♿'}</div>
                    <span>{nav.accessibilityDiffVisible ? 'Hide NavMesh difference' : 'NavMesh difference'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${nav.navmeshEdgeGuardianVisible ? 'active' : ''}`}
                    onClick={() => {
                        nav.handleNavmeshEdgeGuardianToggle();
                        closeMenu();
                    }}
                    aria-pressed={nav.navmeshEdgeGuardianVisible}
                >
                    <div className="controls-button-icon">{nav.navmeshEdgeGuardianVisible ? '🔲' : '🧊'}</div>
                    <span>{nav.navmeshEdgeGuardianVisible ? 'Hide edge guardian' : 'NavMesh edge guardian'}</span>
                </button>
                <button
                    type="button"
                    className={`controls-menu-button ${nav.arenaRingsOverlayVisible ? 'active' : ''}`}
                    onClick={() => {
                        nav.handleArenaRingsOverlayToggle();
                        closeMenu();
                    }}
                    aria-pressed={nav.arenaRingsOverlayVisible}
                >
                    <div className="controls-button-icon">{nav.arenaRingsOverlayVisible ? '🟣' : '⚪'}</div>
                    <span>{nav.arenaRingsOverlayVisible ? 'Hide arena rings' : 'Show arena rings'}</span>
                </button>
            </div>
            <p className="controls-menu-hint">Show colliders: PhysX meshes (not NavMesh). Last click is highlighted orange, including invisible ones.</p>
            <p className="controls-menu-hint">Arena rings: 1 m spheres from arena_rings.json. White = building hull, orange = arena eaves, yellow = foyer/restaurant, blue = arena_inner, magenta = highest seats.</p>
            <p className="controls-menu-hint">Fly mode: WASD follows the camera (including up/down look). Space = up, C / Ctrl = down. No NavMesh, no walls. Click the stream so keys reach Kit. Exit to restore walking.</p>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Viewport Capture</h4>
            <div className="controls-menu-buttons">
                <button className="controls-menu-button" onClick={() => { doSnapshotCapture('snapshot'); closeMenu(); }}>
                    <div className="controls-button-icon">📷</div><span>Snapshot</span>
                </button>
                <button
                    className={`controls-menu-button ${viewportCaptureStatus === 'capturing' ? 'active' : ''}`}
                    disabled={viewportCaptureStatus === 'capturing'}
                    onClick={() => { doRenderedCapture(); closeMenu(); }}
                >
                    <div className="controls-button-icon">{viewportCaptureStatus === 'capturing' ? '⏳' : '🎨'}</div>
                    <span>{viewportCaptureStatus === 'capturing' ? 'Rendering...' : 'Rendered'}</span>
                </button>
            </div>
            <p className="controls-menu-hint">Snapshot: instant stream frame. Rendered: full GPU quality from Kit.</p>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Saga animations (dev)</h4>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className="controls-menu-button"
                    onClick={() => {
                        sendMessage('devAvatarAnimationPlay', {
                            avatarId: 'saga',
                            clipId: 'idle',
                            loop: true,
                        });
                    }}
                >
                    <div className="controls-button-icon">🧍</div>
                    <span>Idle (loop)</span>
                </button>
                <button
                    type="button"
                    className="controls-menu-button"
                    onClick={() => {
                        sendMessage('devAvatarAnimationPlay', {
                            avatarId: 'saga',
                            clipId: 'static',
                            loop: false,
                        });
                    }}
                >
                    <div className="controls-button-icon">🛑</div>
                    <span>Static idle</span>
                </button>
            </div>
            <p className="controls-menu-hint">Current USDZ packs have one baked idle each. Proximity bubbles are unchanged.</p>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Fabric animation spike (dev)</h4>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className="controls-menu-button"
                    onClick={() => {
                        sendMessage('devSkelJointSpike', { action: 'probeFabric' });
                    }}
                >
                    <div className="controls-button-icon">🧵</div>
                    <span>Probe Fabric</span>
                </button>
                <button
                    type="button"
                    className="controls-menu-button"
                    onClick={() => {
                        sendMessage('devSkelJointSpike', { action: 'playFabricIdle' });
                    }}
                >
                    <div className="controls-button-icon">💃</div>
                    <span>Play Fabric idle ×10</span>
                </button>
                <button
                    type="button"
                    className="controls-menu-button"
                    onClick={() => {
                        sendMessage('devSkelJointSpike', { action: 'stop' });
                    }}
                >
                    <div className="controls-button-icon">⏹</div>
                    <span>Stop spike</span>
                </button>
            </div>
            <p className="controls-menu-hint">
                Dev Fabric spike (Saga idle pack if present locally). Horse Show stays on the USD event clip player. Test notes: avatar-fabric-spike topic.
            </p>

            {onCameraDepthCapture && (<>
                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Camera Depth Capture</h4>
                <div className="controls-menu-buttons">
                    <button
                        className={`controls-menu-button ${(cameraDepthStatus === 'done' || cameraDepthStatus === 'obstacles_done') ? 'active' : ''}`}
                        disabled={cameraDepthStatus === 'capturing' || cameraDepthStatus === 'detecting'}
                        onClick={() => onCameraDepthCapture()}
                    >
                        <div className="controls-button-icon">{cameraDepthStatus === 'capturing' ? '⏳' : '📡'}</div>
                        <span>{cameraDepthStatus === 'capturing' ? 'Capturing...' : 'Capture Depth'}</span>
                    </button>
                    {(cameraDepthStatus === 'done' || cameraDepthStatus === 'detecting' || cameraDepthStatus === 'obstacles_done') && onCameraDepthDetectObstacles && (
                        <button
                            className={`controls-menu-button ${cameraDepthStatus === 'obstacles_done' ? 'active' : ''}`}
                            disabled={cameraDepthStatus === 'detecting'}
                            onClick={() => onCameraDepthDetectObstacles()}
                        >
                            <div className="controls-button-icon">{cameraDepthStatus === 'detecting' ? '⏳' : '🚧'}</div>
                            <span>{cameraDepthStatus === 'detecting' ? 'Detecting...' : 'Detect Obstacles'}</span>
                        </button>
                    )}
                    {(cameraDepthStatus === 'done' || cameraDepthStatus === 'obstacles_done') && onCameraDepthClear && (
                        <button className="controls-menu-button" onClick={() => onCameraDepthClear()}>
                            <div className="controls-button-icon">🗑️</div><span>Clear All</span>
                        </button>
                    )}
                </div>
                {(cameraDepthStatus === 'done' || cameraDepthStatus === 'obstacles_done') && cameraDepthPointCount > 0 && onCameraDepthTogglePoints && (<>
                    <h4 className="controls-subtitle" style={{ marginTop: 8 }}>Point Cloud ({cameraDepthPointCount.toLocaleString()} pts)</h4>
                    <div className="control-mode-toggle">
                        <button className={`control-mode-btn ${!cameraDepthPointsVisible ? 'active' : ''}`} onClick={() => { if (cameraDepthPointsVisible) onCameraDepthTogglePoints(false); }}>Off</button>
                        <button className={`control-mode-btn ${cameraDepthPointsVisible ? 'active' : ''}`} onClick={() => { if (!cameraDepthPointsVisible) onCameraDepthTogglePoints(true); }}>Show Points</button>
                    </div>
                </>)}
                {cameraDepthStatus === 'obstacles_done' && cameraDepthObstacleCount > 0 && onCameraDepthToggleAreas && (<>
                    <h4 className="controls-subtitle" style={{ marginTop: 8 }}>Obstacle Areas ({cameraDepthObstacleCount})</h4>
                    <div className="control-mode-toggle">
                        <button className={`control-mode-btn ${!cameraDepthAreasVisible ? 'active' : ''}`} onClick={() => { if (cameraDepthAreasVisible) onCameraDepthToggleAreas(false); }}>Off</button>
                        <button className={`control-mode-btn ${cameraDepthAreasVisible ? 'active' : ''}`} onClick={() => { if (!cameraDepthAreasVisible) onCameraDepthToggleAreas(true); }}>Show Areas</button>
                    </div>
                </>)}
                {cameraDepthStatus === 'obstacles_done' && cameraDepthObstacleCount === 0 && (
                    <p className="controls-menu-hint">No obstacles detected</p>
                )}
                {cameraDepthStatus === 'error' && (
                    <p className="controls-menu-hint" style={{ color: '#ff6b6b' }}>Capture failed. Check Kit logs.</p>
                )}
            </>)}
        </div>
    );
};

export default ToolsSubmenu;
