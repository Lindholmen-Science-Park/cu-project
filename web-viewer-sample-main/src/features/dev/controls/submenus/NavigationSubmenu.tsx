import React, { useState, useCallback } from 'react';
import type { UIControlsProps, MenuActions } from './types';

type Props = Pick<UIControlsProps,
    | 'navmeshMode' | 'navmeshBaking' | 'onNavmeshModeChange'
    | 'routeMeasureEnabled' | 'onRouteMeasureToggle'
    | 'pointClickCostsActive' | 'onPointClickCostsToggle'
    | 'onCalculateRoutesToExits' | 'onOpenRestroomWidget' | 'onOpenQuietZoneWidget'
    | 'onOpenSeatWidget' | 'onOpenOsmNavigateWidget'
    | 'controlMode' | 'onControlModeChange'
    | 'onSpeedChange'
    | 'invertTouchLook' | 'onInvertTouchLookToggle'
> & MenuActions;

const NavigationSubmenu: React.FC<Props> = ({
    navmeshMode, navmeshBaking, onNavmeshModeChange,
    routeMeasureEnabled = true, onRouteMeasureToggle,
    pointClickCostsActive = false, onPointClickCostsToggle,
    onCalculateRoutesToExits, onOpenRestroomWidget, onOpenQuietZoneWidget,
    onOpenSeatWidget, onOpenOsmNavigateWidget,
    controlMode, onControlModeChange,
    onSpeedChange,
    invertTouchLook = false, onInvertTouchLookToggle,
    closeMenu,
}) => {
    const [movementSpeed, setMovementSpeed] = useState(1.0);

    const handleSpeedChange = useCallback((newSpeed: number) => {
        setMovementSpeed(newSpeed);
        onSpeedChange?.(newSpeed);
    }, [onSpeedChange]);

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
                {onCalculateRoutesToExits != null && (
                    <button className="controls-menu-button" onClick={() => { onCalculateRoutesToExits(); closeMenu(); }}>
                        <div className="controls-button-icon">🚪</div><span>Calculate routes to exits</span>
                    </button>
                )}
                {onOpenRestroomWidget != null && (
                    <button className="controls-menu-button" onClick={() => { onOpenRestroomWidget(); closeMenu(); }}>
                        <div className="controls-button-icon">🚻</div><span>Find restrooms</span>
                    </button>
                )}
                {onOpenQuietZoneWidget != null && (
                    <button className="controls-menu-button" onClick={() => { onOpenQuietZoneWidget(); closeMenu(); }}>
                        <div className="controls-button-icon">🧘</div><span>Find quiet zones</span>
                    </button>
                )}
                {onOpenSeatWidget != null && (
                    <button className="controls-menu-button" onClick={() => { onOpenSeatWidget(); closeMenu(); }}>
                        <div className="controls-button-icon">💺</div><span>Navigate to seat</span>
                    </button>
                )}
                {onOpenOsmNavigateWidget != null && (
                    <button className="controls-menu-button" onClick={() => { onOpenOsmNavigateWidget(); closeMenu(); }}>
                        <div className="controls-button-icon">🗺️</div><span>City navigate</span>
                    </button>
                )}
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Control Mode</h4>
            <div className="control-mode-toggle">
                <button className={`control-mode-btn ${controlMode === 'pointClick' ? 'active' : ''}`} onClick={() => { onControlModeChange('pointClick'); closeMenu(); }}>🖱️ Point & Click</button>
                <button className={`control-mode-btn ${controlMode === 'wasd' ? 'active' : ''}`} onClick={() => { onControlModeChange('wasd'); closeMenu(); }}>⌨️ WASD</button>
                <button className={`control-mode-btn ${controlMode === 'joystick' ? 'active' : ''}`} onClick={() => { onControlModeChange('joystick'); closeMenu(); }}>🕹️ Joystick</button>
            </div>

            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Movement Speed</h4>
            <div className="speed-control">
                <div className="speed-slider-container">
                    <input type="range" min="0.1" max="10.0" step="0.1" value={movementSpeed} onChange={(e) => handleSpeedChange(parseFloat(e.target.value))} className="speed-slider" />
                    <div className="speed-display">
                        <span className="speed-value">{movementSpeed.toFixed(1)}x</span>
                        <span className="speed-label">
                            {movementSpeed < 0.5 ? 'Very Slow' : movementSpeed < 1.0 ? 'Slow' : movementSpeed < 2.0 ? 'Normal' : movementSpeed < 3.0 ? 'Fast' : movementSpeed < 5.0 ? 'Very Fast' : movementSpeed < 7.0 ? 'Extreme' : 'Ludicrous'}
                        </span>
                    </div>
                </div>
            </div>

            {onInvertTouchLookToggle && (<>
                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Touch Look Direction</h4>
                <div className="control-mode-toggle">
                    <button className={`control-mode-btn ${!invertTouchLook ? 'active' : ''}`} onClick={() => { if (invertTouchLook) onInvertTouchLookToggle(); }}>Direct</button>
                    <button className={`control-mode-btn ${invertTouchLook ? 'active' : ''}`} onClick={() => { if (!invertTouchLook) onInvertTouchLookToggle(); }}>Inverted (mobile)</button>
                </div>
                <p className="controls-menu-hint">Inverted: swipe right to look left (natural mobile scrolling).</p>
            </>)}
        </div>
    );
};

export default NavigationSubmenu;
