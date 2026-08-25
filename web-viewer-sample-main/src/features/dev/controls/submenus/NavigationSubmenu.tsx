import React, { useCallback } from 'react';
import { useEnvironment, useNavigation, useControl, useAppUI } from '../../../streaming/contexts';
import { sendMessage } from '../../../streaming/messaging';

interface Props {
    closeMenu: () => void;
}

const NavigationSubmenu: React.FC<Props> = ({ closeMenu }) => {
    const appUI = useAppUI();
    const env = useEnvironment();
    const nav = useNavigation();
    const ctrl = useControl();

    const navmeshMode = nav.navmeshMode;
    const navmeshBaking = nav.navmeshBaking;
    const onNavmeshModeChange = nav.handleNavmeshModeChange;
    const routeMeasureEnabled = nav.routeMeasureEnabled;
    const onRouteMeasureToggle = nav.handleRouteMeasureToggle;
    const pointClickCostsActive = nav.pointClickCostsActive;
    const onPointClickCostsToggle = nav.handlePointClickCostsToggle;
    const shortcutsActive = nav.shortcutsActive;
    const onShortcutsToggle = nav.handleShortcutsToggle;
    const preferShortcutsActive = nav.preferShortcutsActive;
    const onPreferShortcutsToggle = nav.handlePreferShortcutsToggle;
    const onOpenOsmNavigateWidget = useCallback(() => nav.setOsmNavigateOpen(true), [nav.setOsmNavigateOpen]);
    const onOpenExternalWayfindWidget = useCallback(
        () => nav.setExternalWayfindOpen(true),
        [nav.setExternalWayfindOpen],
    );
    const osmRouteOverlayVisible = nav.osmRouteOverlayVisible;
    const osmRouteOverlayRoadSnap = nav.osmRouteOverlayRoadSnap;
    const onOsmRouteOverlayToggle = nav.handleOsmRouteOverlayToggle;
    const onOsmRouteOverlayRoadSnapToggle = nav.handleOsmRouteOverlayRoadSnapToggle;
    const controlMode = ctrl.controlMode;
    const onControlModeChange = ctrl.handleControlModeChange;
    const movementSpeed = env.movementSpeed;
    const onSpeedChange = env.handleSpeedChange;

    return (
        <div className="controls-submenu">
            <button className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
            <h3 className="controls-menu-title">Navigation</h3>

            <h4 className="controls-subtitle">Accessibility Mode</h4>
            <div className="navmesh-mode-toggle">
                <button className={`navmesh-mode-btn ${navmeshMode === 'wheelchair' ? 'active' : ''}`} disabled={navmeshBaking} onClick={() => onNavmeshModeChange?.('wheelchair')}>♿ Wheelchair</button>
                <button className={`navmesh-mode-btn ${navmeshMode === 'walking' ? 'active' : ''}`} disabled={navmeshBaking} onClick={() => onNavmeshModeChange?.('walking')}>🚶 Walking</button>
            </div>
            {navmeshBaking && <div className="navmesh-baking-indicator">Rebaking NavMesh...</div>}

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Routes</h4>
            <div className="controls-menu-buttons">
                {onRouteMeasureToggle != null && (
                    <button className={`controls-menu-button ${routeMeasureEnabled ? 'active' : ''}`} onClick={() => { onRouteMeasureToggle(); closeMenu(); }}>
                        <div className="controls-button-icon">{routeMeasureEnabled ? '📏' : '📐'}</div><span>{routeMeasureEnabled ? 'Route measure ON' : 'Route measure OFF'}</span>
                    </button>
                )}
                {onPointClickCostsToggle != null && (
                    <button className={`controls-menu-button ${pointClickCostsActive ? 'active' : ''}`} onClick={() => onPointClickCostsToggle()}>
                        <div className="controls-button-icon">{pointClickCostsActive ? '🔀' : '➡️'}</div><span>{pointClickCostsActive ? 'Areas affect player movement ON' : 'Areas affect player movement OFF'}</span>
                    </button>
                )}
                {onShortcutsToggle != null && (
                    <button className={`controls-menu-button ${shortcutsActive ? 'active' : ''}`} onClick={() => onShortcutsToggle()}>
                        <div className="controls-button-icon">{shortcutsActive ? '🛗' : '🚪'}</div>
                        <span>{shortcutsActive ? 'Route shortcuts ON (default)' : 'Route shortcuts OFF (testing)'}</span>
                    </button>
                )}
                {onPreferShortcutsToggle != null && (
                    <button
                        className={`controls-menu-button ${preferShortcutsActive ? 'active' : ''}`}
                        onClick={() => onPreferShortcutsToggle()}
                        disabled={!shortcutsActive}
                        title={shortcutsActive ? '' : 'Turn route shortcuts back on first'}
                    >
                        <div className="controls-button-icon">{preferShortcutsActive ? '⬆️' : '⚖️'}</div>
                        <span>{preferShortcutsActive ? 'Prefer shortcuts ON' : 'Prefer shortcuts OFF'}</span>
                    </button>
                )}
                {onOpenOsmNavigateWidget != null && (
                    <button className="controls-menu-button" onClick={() => { onOpenOsmNavigateWidget(); closeMenu(); }}>
                        <div className="controls-button-icon">🗺️</div><span>City navigate</span>
                    </button>
                )}
                {onOpenExternalWayfindWidget != null && (
                    <button className="controls-menu-button" onClick={() => { onOpenExternalWayfindWidget(); closeMenu(); }}>
                        <div className="controls-button-icon">🧭</div><span>Gate wayfinding (API debug)</span>
                    </button>
                )}
                {onOsmRouteOverlayToggle != null && (
                    <button
                        type="button"
                        className={`controls-menu-button ${osmRouteOverlayVisible ? 'active' : ''}`}
                        onClick={() => { onOsmRouteOverlayToggle(); }}
                    >
                        <div className="controls-button-icon">{osmRouteOverlayVisible ? '🔵' : '⚪'}</div>
                        <span>{osmRouteOverlayVisible ? 'OSM walk routes ON' : 'Show OSM walk routes'}</span>
                    </button>
                )}
                {osmRouteOverlayVisible && onOsmRouteOverlayRoadSnapToggle != null && (
                    <button
                        type="button"
                        className={`controls-menu-button ${osmRouteOverlayRoadSnap ? 'active' : ''}`}
                        onClick={() => { onOsmRouteOverlayRoadSnapToggle(); }}
                    >
                        <div className="controls-button-icon">{osmRouteOverlayRoadSnap ? '🛣️' : '📍'}</div>
                        <span>{osmRouteOverlayRoadSnap ? 'Force OSM snap ON' : 'Force OSM snap (dev)'}</span>
                    </button>
                )}
                {osmRouteOverlayVisible && (
                    <p className="controls-menu-hint" style={{ marginTop: 6 }}>
                        Translucent walk-graph routes (filtered to your current mode) drape over the world. Tap on or near a route to bridge onto OSM and walk to the clicked spot — keep tapping further along to keep going. Tap plain ground (NavMesh) to use the regular NavMesh route — that's the &ldquo;jump off&rdquo; gesture.
                    </p>
                )}
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Keyboard Pointer (dev)</h4>
            <p className="controls-menu-hint">
                WCAG alternative to tap + swipe on the stream. Arrows move the cursor; Enter or Space activates;
                hold Ctrl or press L for look mode, then use arrows to turn the camera.
            </p>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className={`controls-menu-button ${ctrl.accessibleStreamPointerEnabled ? 'active' : ''}`}
                    onClick={() => {
                        ctrl.handleAccessibleStreamPointerToggle();
                        closeMenu();
                    }}
                >
                    <div className="controls-button-icon">{ctrl.accessibleStreamPointerEnabled ? '🎯' : '⌨️'}</div>
                    <span>
                        {ctrl.accessibleStreamPointerEnabled
                            ? 'Keyboard pointer ON'
                            : 'Keyboard pointer OFF'}
                    </span>
                </button>
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>CU bookmarks (dev)</h4>
            <p className="controls-menu-hint">
                When enabled, CU bookmarks panel shows a Create bookmark button that saves the current
                view (location, camera, thumbnail) after confirmation.
            </p>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className={`controls-menu-button ${ctrl.cuCreateBookmarkButtonEnabled ? 'active' : ''}`}
                    onClick={() => {
                        ctrl.handleCuCreateBookmarkButtonToggle();
                        closeMenu();
                    }}
                >
                    <div className="controls-button-icon">{ctrl.cuCreateBookmarkButtonEnabled ? '🔖' : '📑'}</div>
                    <span>
                        {ctrl.cuCreateBookmarkButtonEnabled
                            ? 'Create bookmark button ON'
                            : 'Create bookmark button OFF'}
                    </span>
                </button>
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Point-and-click ping (dev)</h4>
            <p className="controls-menu-hint">
                Lime rings at the walk stop. Always starts OFF (pulse) when Kit connects — not saved.
            </p>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className={`controls-menu-button ${nav.playerClickPingEnabled ? 'active' : ''}`}
                    onClick={() => nav.handlePlayerClickPingToggle()}
                >
                    <div className="controls-button-icon">{nav.playerClickPingEnabled ? '🟢' : '⚪'}</div>
                    <span>
                        {nav.playerClickPingEnabled
                            ? 'Click destination rings ON'
                            : 'Click destination rings OFF'}
                    </span>
                </button>
            </div>
            {nav.playerClickPingEnabled && (
                <div className="control-mode-toggle">
                    <button
                        type="button"
                        className={`control-mode-btn ${nav.playerClickPingStyle === 'pulse' ? 'active' : ''}`}
                        onClick={() => nav.handlePlayerClickPingStyleChange('pulse')}
                    >
                        Pulse (persist)
                    </button>
                    <button
                        type="button"
                        className={`control-mode-btn ${nav.playerClickPingStyle === 'burst' ? 'active' : ''}`}
                        onClick={() => nav.handlePlayerClickPingStyleChange('burst')}
                    >
                        Burst (fade)
                    </button>
                </div>
            )}
            {nav.playerClickPingEnabled && (
                <p className="controls-menu-hint">
                    Pulse keeps breathing until you arrive. Burst grows in XZ, lifts the outer rings, then fades away.
                </p>
            )}

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Control Mode</h4>
            <div className="control-mode-toggle">
                <button className={`control-mode-btn ${controlMode === 'pointClick' ? 'active' : ''}`} onClick={() => { onControlModeChange('pointClick'); closeMenu(); }}>🖱️ Point & Click</button>
                <button className={`control-mode-btn ${controlMode === 'wasd' ? 'active' : ''}`} onClick={() => { onControlModeChange('wasd'); closeMenu(); }}>⌨️ WASD</button>
                <button className={`control-mode-btn ${controlMode === 'joystick' ? 'active' : ''}`} onClick={() => { onControlModeChange('joystick'); closeMenu(); }}>🕹️ Joystick</button>
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Movement Speed</h4>
            <div className="speed-control">
                <div className="speed-slider-container">
                    <input type="range" min="0.1" max="10.0" step="0.1" value={movementSpeed} onChange={(e) => onSpeedChange?.(parseFloat(e.target.value))} className="speed-slider" />
                    <div className="speed-display">
                        <span className="speed-value">{movementSpeed.toFixed(1)}x</span>
                        <span className="speed-label">
                            {movementSpeed < 0.5 ? 'Very Slow' : movementSpeed < 1.0 ? 'Slow' : movementSpeed < 2.0 ? 'Normal' : movementSpeed < 3.0 ? 'Fast' : movementSpeed < 5.0 ? 'Very Fast' : movementSpeed < 7.0 ? 'Extreme' : 'Ludicrous'}
                        </span>
                    </div>
                </div>
            </div>

            {env.currentCamera === 'bird_eye' && (
                <>
                    <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Bird's Eye Routes</h4>
                    <div className="controls-menu-buttons">
                        <button
                            className="controls-menu-button"
                            onClick={() => {
                                sendMessage('birdEyeRouteRequest', {
                                    startPos: null,
                                    endSpawnPoint: 'PlayerSpawnPoint_Foyer',
                                });
                            }}
                        >
                            <div className="controls-button-icon">🗺️</div>
                            <span>Get directions to Foyer</span>
                        </button>
                        <button
                            className="controls-menu-button"
                            onClick={() => {
                                sendMessage('birdEyeRouteRequest', {
                                    startPos: null,
                                    endSeatNumber: 'P-35-5',
                                    useWaypoints: true,
                                    section: 'P',
                                });
                            }}
                        >
                            <div className="controls-button-icon">💺</div>
                            <span>Get directions to seat P-35-5</span>
                        </button>
                        <button
                            className="controls-menu-button"
                            onClick={() => {
                                sendMessage('birdEyeRouteClear', {});
                                ctrl.setBirdEyeRoutePoints(null);
                            }}
                            disabled={!ctrl.birdEyeRoutePoints}
                        >
                            <div className="controls-button-icon">✖️</div>
                            <span>Clear route</span>
                        </button>
                    </div>
                </>
            )}

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Bird&apos;s Eye Map Speed (dev)</h4>
            <p className="controls-menu-hint">
                Drag-pan and map-rotation speed relative to the tuned default (1.0×). Resets on each stream connect.
            </p>
            <div className="speed-control">
                <label className="controls-menu-hint" htmlFor="bird-eye-pan-speed">Drag-pan speed</label>
                <div className="speed-slider-container">
                    <input
                        id="bird-eye-pan-speed"
                        type="range"
                        min="0.1"
                        max="3.0"
                        step="0.05"
                        value={appUI.birdEyePanSpeedMultiplier}
                        onChange={(e) => appUI.handleBirdEyePanSpeedChange(parseFloat(e.target.value))}
                        className="speed-slider"
                    />
                    <div className="speed-display">
                        <span className="speed-value">{appUI.birdEyePanSpeedMultiplier.toFixed(2)}×</span>
                    </div>
                </div>
            </div>
            <div className="speed-control">
                <label className="controls-menu-hint" htmlFor="bird-eye-rotate-speed">Map rotation speed</label>
                <div className="speed-slider-container">
                    <input
                        id="bird-eye-rotate-speed"
                        type="range"
                        min="0.1"
                        max="3.0"
                        step="0.05"
                        value={appUI.birdEyeRotateSpeedMultiplier}
                        onChange={(e) => appUI.handleBirdEyeRotateSpeedChange(parseFloat(e.target.value))}
                        className="speed-slider"
                    />
                    <div className="speed-display">
                        <span className="speed-value">{appUI.birdEyeRotateSpeedMultiplier.toFixed(2)}×</span>
                    </div>
                </div>
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>First-person swipe speed (dev)</h4>
            <p className="controls-menu-hint">
                Three equal bands of the stream. Speed is taken from where the swipe starts.
                Session only — resets on restart.
            </p>
            {([
                { id: 'touch-look-speed-top', band: 'top' as const, label: 'Top band' },
                { id: 'touch-look-speed-mid', band: 'mid' as const, label: 'Middle band' },
                { id: 'touch-look-speed-bottom', band: 'bottom' as const, label: 'Bottom band' },
            ]).map(({ id, band, label }) => (
                <div className="speed-control" key={id}>
                    <label className="controls-menu-hint" htmlFor={id}>{label}</label>
                    <div className="speed-slider-container">
                        <input
                            id={id}
                            type="range"
                            min="0.1"
                            max="3.0"
                            step="0.05"
                            value={appUI.touchLookZoneSpeeds[band]}
                            onChange={(e) => appUI.handleTouchLookZoneSpeedChange(band, parseFloat(e.target.value))}
                            className="speed-slider"
                        />
                        <div className="speed-display">
                            <span className="speed-value">{appUI.touchLookZoneSpeeds[band].toFixed(2)}×</span>
                        </div>
                    </div>
                </div>
            ))}

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Touch Look Direction</h4>
            <div className="control-mode-toggle">
                <button className={`control-mode-btn ${!appUI.invertTouchLook ? 'active' : ''}`} onClick={() => { if (appUI.invertTouchLook) appUI.handleInvertTouchLookToggle(); }}>Direct</button>
                <button className={`control-mode-btn ${appUI.invertTouchLook ? 'active' : ''}`} onClick={() => { if (!appUI.invertTouchLook) appUI.handleInvertTouchLookToggle(); }}>Inverted (mobile)</button>
            </div>
            <p className="controls-menu-hint">Inverted: swipe right to look left (natural mobile scrolling).</p>
        </div>
    );
};

export default NavigationSubmenu;
