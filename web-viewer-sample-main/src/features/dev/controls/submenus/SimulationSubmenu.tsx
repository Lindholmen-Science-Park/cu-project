import React from 'react';
import { useControl } from '../../../streaming/contexts';

interface Props {
    closeMenu: () => void;
}

const SimulationSubmenu: React.FC<Props> = ({ closeMenu }) => {
    const ctrl = useControl();

    const peopleVisible = ctrl.peopleVisible;
    const onPeopleToggle = ctrl.handlePeopleToggle;
    const lightCullingEnabled = ctrl.lightCullingEnabled;
    const onLightCullingToggle = ctrl.handleLightCullingToggle;
    const stadiumLodLight = ctrl.stadiumLodLight;
    const onStadiumLodToggle = ctrl.handleStadiumLodToggle;
    const npcTestActive = ctrl.npcTestActive;
    const onNpcTestToggle = ctrl.handleNpcTestToggle;
    const maintenanceBotsActive = ctrl.maintenanceBotsActive;
    const onMaintenanceBotsToggle = ctrl.handleMaintenanceBotsToggle;

    return (
        <div className="controls-submenu">
            <button className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
            <h3 className="controls-menu-title">Simulation</h3>

            <div className="controls-menu-buttons">
                <div className="controls-menu-subsection">
                    <h4 className="controls-subtitle">People agents</h4>
                    <label className="controls-menu-field" htmlFor="people-agents-count">
                        <span>Count</span>
                        <input
                            id="people-agents-count"
                            type="number"
                            min={1}
                            max={100}
                            step={1}
                            value={ctrl.peopleAgentsCount}
                            onChange={(e) => {
                                const next = Number(e.target.value);
                                ctrl.setPeopleAgentsCount(Number.isFinite(next) ? next : 1);
                            }}
                        />
                    </label>
                    <button
                        type="button"
                        className={`controls-menu-button ${ctrl.peopleAgentsActive && !ctrl.peopleAgentsSimulate ? 'active' : ''}`}
                        onClick={() => {
                            ctrl.handlePeopleAgentsSpawn();
                            closeMenu();
                        }}
                    >
                        <div className="controls-button-icon">🧑‍🤝‍🧑</div>
                        <span>Spawn near me</span>
                    </button>
                    {ctrl.peopleAgentsActive && !ctrl.peopleAgentsSimulate && (
                        <button
                            type="button"
                            className="controls-menu-button"
                            onClick={() => {
                                ctrl.handlePeopleAgentsDespawn();
                                closeMenu();
                            }}
                        >
                            <div className="controls-button-icon">⏹️</div>
                            <span>Remove people agents</span>
                        </button>
                    )}
                    <p className="controls-menu-hint">Spawn opens an overlay (Walk / Find seat / …). Count here does not affect crowd simulation.</p>
                </div>
                <div className="controls-menu-subsection">
                    <h4 className="controls-subtitle">Crowd simulation</h4>
                    <button
                        type="button"
                        className={`controls-menu-button ${ctrl.peopleAgentsSimulate ? 'active' : ''}`}
                        onClick={() => {
                            if (!ctrl.peopleAgentsSimulate) {
                                ctrl.handlePeopleAgentsSimulateToggle();
                            }
                            closeMenu();
                        }}
                    >
                        <div className="controls-button-icon">🚶</div>
                        <span>Simulate crowd</span>
                    </button>
                    <p className="controls-menu-hint">Opens a slider widget. People walk past you on the NavMesh (same floor). Close the widget to stop.</p>
                </div>
                <button className={`controls-menu-button ${peopleVisible ? 'active' : ''}`} onClick={() => { onPeopleToggle(); closeMenu(); }}>
                    <div className="controls-button-icon">{peopleVisible ? '🚶' : '👥'}</div><span>{peopleVisible ? 'Hide People' : 'Show People'}</span>
                </button>
                <button className={`controls-menu-button ${lightCullingEnabled ? 'active' : ''}`} onClick={() => { onLightCullingToggle(); closeMenu(); }}>
                    <div className="controls-button-icon">{lightCullingEnabled ? '💡' : '🔦'}</div><span>{lightCullingEnabled ? 'Disable Light Culling' : 'Enable Light Culling'}</span>
                </button>
                <button className={`controls-menu-button ${stadiumLodLight ? 'active' : ''}`} onClick={() => { onStadiumLodToggle(); closeMenu(); }}>
                    <div className="controls-button-icon">{stadiumLodLight ? '🏟️' : '🏠'}</div><span>{stadiumLodLight ? 'Stadium: Full Detail' : 'Stadium: Light LOD'}</span>
                </button>
                <button className={`controls-menu-button ${npcTestActive ? 'active' : ''}`} onClick={() => { onNpcTestToggle(); closeMenu(); }}>
                    <div className="controls-button-icon">{npcTestActive ? '⏹️' : '🚶'}</div><span>{npcTestActive ? 'Stop NPC' : 'Start NPC Walk'}</span>
                </button>
                {onMaintenanceBotsToggle && (
                    <button className={`controls-menu-button ${maintenanceBotsActive ? 'active' : ''}`} onClick={() => { onMaintenanceBotsToggle(); closeMenu(); }}>
                        <div className="controls-button-icon">{maintenanceBotsActive ? '⏹️' : '🤖'}</div><span>{maintenanceBotsActive ? 'Remove Bots' : 'Spawn Maintenance Bots'}</span>
                    </button>
                )}
            </div>
        </div>
    );
};

export default SimulationSubmenu;
