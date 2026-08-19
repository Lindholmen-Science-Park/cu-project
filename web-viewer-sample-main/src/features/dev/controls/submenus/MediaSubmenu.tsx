import React from 'react';
import { useShowDisabledCmsEvents } from '../../../../services/devPrefs/showDisabledCmsEvents';

interface Props {
    closeMenu: () => void;
}

const MediaSubmenu: React.FC<Props> = ({ closeMenu }) => {
    const [showDisabledCmsEvents, setShowDisabledCmsEvents] = useShowDisabledCmsEvents();

    return (
        <div className="controls-submenu">
            <button className="controls-submenu-back" onClick={() => closeMenu()}>‹ Back</button>
            <h3 className="controls-menu-title">Media</h3>

            <h4 className="controls-subtitle">CMS Events</h4>
            <div className="controls-menu-buttons">
                <button
                    type="button"
                    className={`controls-menu-button ${showDisabledCmsEvents ? 'active' : ''}`}
                    onClick={() => setShowDisabledCmsEvents(!showDisabledCmsEvents)}
                >
                    <div className="controls-button-icon">{showDisabledCmsEvents ? '👁️' : '🚫'}</div>
                    <span>Show disabled events</span>
                </button>
            </div>
                    <p className="controls-menu-hint">
                        When on, disabled CMS test events and a dev-only empty (no event)
                        option appear in the CU event dropdown. Event picks are session-only
                        and are not saved to user preferences.
                    </p>
        </div>
    );
};

export default MediaSubmenu;
