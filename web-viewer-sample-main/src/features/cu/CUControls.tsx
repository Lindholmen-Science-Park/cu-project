import React, { useState } from 'react';
import { useAppMode } from '../../context/AppModeContext';
import './CUControls.css';

interface CUControlsProps {
    isVisible: boolean;
    isViewer: boolean;
}

const CUControls: React.FC<CUControlsProps> = ({ isVisible, isViewer }) => {
    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const { setMode } = useAppMode();

    if (!isVisible || isViewer) {
        return null;
    }

    const toggleMenu = () => {
        setIsMenuOpen((prev) => !prev);
    };

    const switchToDevMode = () => {
        setIsMenuOpen(false);
        setMode('dev');
    };

    return (
        <div className="cu-controls">
            <button
                className={`cu-hamburger ${isMenuOpen ? 'open' : ''}`}
                onClick={toggleMenu}
                title="Open Menu"
            >
                <span></span>
                <span></span>
                <span></span>
            </button>

            {isMenuOpen && (
                <div className="cu-menu-overlay" onClick={() => setIsMenuOpen(false)}>
                    <div className="cu-menu" onClick={(e) => e.stopPropagation()}>
                        <div className="cu-menu-empty">
                            <div className="cu-menu-empty-icon">&#9881;</div>
                            <div className="cu-menu-empty-title">Controls</div>
                            <div className="cu-menu-empty-subtitle">
                                Menu items will appear here as features are added.
                            </div>
                        </div>

                        <div className="cu-menu-divider" />

                        <button className="cu-mode-switch-btn" onClick={switchToDevMode}>
                            <span className="cu-mode-switch-icon">&#128736;</span>
                            <span>Dev Mode</span>
                        </button>
                    </div>
                </div>
            )}
        </div>
    );
};

export default CUControls;
