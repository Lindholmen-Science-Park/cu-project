import React, { useEffect } from 'react';
import { useAppUI, useControl } from '../../streaming/contexts';
import './CrowdSimWidget.css';

const CrowdSimWidget: React.FC = () => {
    const appUI = useAppUI();
    const ctrl = useControl();

    useEffect(() => {
        if (!ctrl.peopleAgentsSimulate) return;
        const onKey = (event: KeyboardEvent) => {
            if (event.key !== 'Escape') return;
            event.stopPropagation();
            ctrl.handlePeopleAgentsSimulateClose();
        };
        window.addEventListener('keydown', onKey, true);
        return () => window.removeEventListener('keydown', onKey, true);
    }, [ctrl.peopleAgentsSimulate, ctrl.handlePeopleAgentsSimulateClose]);

    if (appUI.isViewer || appUI.seatArrivalCelebrationVisible || appUI.poiArrivalVisible) {
        return null;
    }
    if (!ctrl.peopleAgentsSimulate) {
        return null;
    }

    return (
        <div className="crowd-sim-widget" role="dialog" aria-label="Crowd simulation">
            <div className="crowd-sim-widget__header">
                <h3 className="crowd-sim-widget__title">Crowd simulation</h3>
                <button
                    type="button"
                    className="crowd-sim-widget__close"
                    onClick={() => ctrl.handlePeopleAgentsSimulateClose()}
                    title="Close"
                    aria-label="Stop crowd simulation"
                >
                    ✕
                </button>
            </div>
            <div className="crowd-sim-widget__content">
                <label className="crowd-sim-widget__label" htmlFor="crowd-sim-count">
                    People around you
                </label>
                <div className="speed-slider-container">
                    <input
                        id="crowd-sim-count"
                        type="range"
                        min={1}
                        max={100}
                        step={1}
                        value={ctrl.peopleAgentsSimulateCount}
                        onChange={(e) => ctrl.handlePeopleAgentsSimulateCountChange(parseInt(e.target.value, 10))}
                        className="speed-slider"
                    />
                    <div className="speed-display">
                        <span className="speed-value">{ctrl.peopleAgentsSimulateCount}</span>
                        <span className="speed-label">people</span>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default CrowdSimWidget;
