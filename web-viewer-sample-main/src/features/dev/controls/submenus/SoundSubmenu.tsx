import React, { useCallback } from 'react';
import { useEnvironment } from '../../../streaming/contexts';
import './SoundSubmenu.css';

interface Props {
    closeMenu: () => void;
}

/** Matches Kit ``zone_coverage_viz.group_color`` palette for the legend swatches. */
const ENVIRONMENTAL_SOUND_LEGEND: Array<{ id: string; label: string; color: string }> = [
    { id: 'foyer', label: 'Foyer', color: '#1ec7e0' },
    { id: 'arena', label: 'Arena', color: '#f5851a' },
    { id: 'entre', label: 'Entre', color: '#38db6b' },
    { id: 'outside-scandinavium', label: 'Outside', color: '#c751f2' },
];

const SoundSubmenu: React.FC<Props> = ({ closeMenu }) => {
    const env = useEnvironment();

    const soundAreasVisible = env.soundAreasVisible;
    const onSoundAreasToggle = env.handleSoundAreasToggle;
    const environmentalSoundCoverageVisible = env.environmentalSoundCoverageVisible;
    const onEnvironmentalSoundCoverageToggle = env.handleEnvironmentalSoundCoverageToggle;
    const soundDataCalcActive = env.soundDataCalcActive;
    const soundDataCalcBaking = env.soundDataCalcBaking;
    const onSoundDataCalcToggle = env.handleSoundDataCalcToggle;
    const onOpenSoundCostWidget = useCallback(() => env.setSoundCostWidgetOpen(true), [env.setSoundCostWidgetOpen]);

    return (
        <div className="controls-submenu">
            <button className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
            <h3 className="controls-menu-title">Sound</h3>

            {onSoundAreasToggle && (<>
                <h4 className="controls-subtitle">Sound coverage (NavMesh)</h4>
                <div className="control-mode-toggle">
                    <button className={`control-mode-btn ${!soundAreasVisible ? 'active' : ''}`} onClick={() => { if (soundAreasVisible) onSoundAreasToggle(); closeMenu(); }}>Off</button>
                    <button className={`control-mode-btn ${soundAreasVisible ? 'active' : ''}`} onClick={() => { if (!soundAreasVisible) onSoundAreasToggle(); closeMenu(); }}>Show areas</button>
                </div>
            </>)}

            {onEnvironmentalSoundCoverageToggle && (<>
                <h4 className="controls-subtitle" style={{ marginTop: 10 }}>Environmental sounds (LOS)</h4>
                <div className="control-mode-toggle">
                    <button
                        className={`control-mode-btn ${!environmentalSoundCoverageVisible ? 'active' : ''}`}
                        onClick={() => { if (environmentalSoundCoverageVisible) onEnvironmentalSoundCoverageToggle(); closeMenu(); }}
                    >
                        Off
                    </button>
                    <button
                        className={`control-mode-btn ${environmentalSoundCoverageVisible ? 'active' : ''}`}
                        onClick={() => { if (!environmentalSoundCoverageVisible) onEnvironmentalSoundCoverageToggle(); closeMenu(); }}
                    >
                        Show coverage
                    </button>
                </div>
                {environmentalSoundCoverageVisible && (
                    <ul className="environmental-sound-legend" aria-label="Environmental sound group colors">
                        {ENVIRONMENTAL_SOUND_LEGEND.map((item) => (
                            <li key={item.id} className="environmental-sound-legend__item">
                                <span
                                    className="environmental-sound-legend__swatch"
                                    style={{ backgroundColor: item.color }}
                                    aria-hidden="true"
                                />
                                <span>{item.label}</span>
                            </li>
                        ))}
                    </ul>
                )}
                <p className="environmental-sound-hint">
                    Glowing spheres = environmental sound nodes. Dense pen-thin spokes = wall-scan reach (group color). Gaps between fans ≈ no coverage.
                </p>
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
};

export default SoundSubmenu;
