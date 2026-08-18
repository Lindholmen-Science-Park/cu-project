import React from 'react';
import { useAppUI, useControl } from '../../streaming/contexts';
import './MidbrainCommandOverlay.css';

const MidbrainCommandOverlay: React.FC = () => {
    const appUI = useAppUI();
    const ctrl = useControl();

    if (appUI.isViewer || appUI.seatArrivalCelebrationVisible || appUI.poiArrivalVisible) {
        return null;
    }
    if (!ctrl.midbrainPeopleActive) {
        return null;
    }

    return (
        <div className="midbrain-command-overlay" role="region" aria-label="People agent commands">
            <p className="midbrain-command-overlay__title">People agents</p>
            <button
                type="button"
                className="midbrain-command-overlay__btn"
                onClick={() => ctrl.handleMidbrainPeopleCommand('walk')}
            >
                Walk
            </button>
            <button
                type="button"
                className="midbrain-command-overlay__btn"
                onClick={() => ctrl.handleMidbrainPeopleCommand('animate talk')}
            >
                Animate talk
            </button>
            <button
                type="button"
                className="midbrain-command-overlay__btn"
                onClick={() => ctrl.handleMidbrainPeopleCommand('say Hello')}
            >
                Say Hello
            </button>
            <button
                type="button"
                className="midbrain-command-overlay__btn midbrain-command-overlay__btn--remove"
                onClick={() => ctrl.handleMidbrainPeopleDespawn()}
            >
                Remove agents
            </button>
            {ctrl.midbrainPeopleLastReply ? (
                <p className="midbrain-command-overlay__status" role="status">{ctrl.midbrainPeopleLastReply}</p>
            ) : null}
        </div>
    );
};

export default MidbrainCommandOverlay;
