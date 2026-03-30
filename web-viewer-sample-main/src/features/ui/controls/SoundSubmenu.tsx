import React from 'react';
import type { UIControlsProps, MenuActions } from './types';

type Props = Pick<UIControlsProps,
    | 'soundAreasVisible' | 'onSoundAreasToggle'
    | 'soundDataCalcActive' | 'soundDataCalcBaking' | 'onSoundDataCalcToggle'
    | 'onOpenSoundCostWidget'
> & MenuActions;

const SoundSubmenu: React.FC<Props> = ({
    soundAreasVisible = false, onSoundAreasToggle,
    soundDataCalcActive = false, soundDataCalcBaking = false, onSoundDataCalcToggle,
    onOpenSoundCostWidget,
    closeMenu,
}) => (
    <div className="controls-submenu">
        <button className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
        <h3 className="controls-menu-title">Sound</h3>

        {onSoundAreasToggle && (<>
            <h4 className="controls-subtitle">Sound Coverage</h4>
            <div className="control-mode-toggle">
                <button className={`control-mode-btn ${!soundAreasVisible ? 'active' : ''}`} onClick={() => { if (soundAreasVisible) onSoundAreasToggle(); closeMenu(); }}>Off</button>
                <button className={`control-mode-btn ${soundAreasVisible ? 'active' : ''}`} onClick={() => { if (!soundAreasVisible) onSoundAreasToggle(); closeMenu(); }}>Show Areas</button>
            </div>
        </>)}

        {onSoundDataCalcToggle && (<>
            <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Sound → Pathfinding</h4>
            <div className="control-mode-toggle">
                <button className={`control-mode-btn ${!soundDataCalcActive ? 'active' : ''}`} disabled={soundDataCalcBaking} onClick={() => { if (soundDataCalcActive) onSoundDataCalcToggle(); }}>Off</button>
                <button className={`control-mode-btn ${soundDataCalcActive ? 'active' : ''}`} disabled={soundDataCalcBaking} onClick={() => { if (!soundDataCalcActive) onSoundDataCalcToggle(); }}>Active</button>
            </div>
            {soundDataCalcBaking && <div className="navmesh-baking-indicator">Rebaking NavMesh with sound areas...</div>}
            {(soundDataCalcActive || soundAreasVisible) && onOpenSoundCostWidget != null && (
                <button className="controls-menu-button" onClick={() => { onOpenSoundCostWidget(); closeMenu(); }} style={{ marginTop: 8 }}>
                    <div className="controls-button-icon">📊</div><span>Pathfinding costs…</span>
                </button>
            )}
        </>)}
    </div>
);

export default SoundSubmenu;
