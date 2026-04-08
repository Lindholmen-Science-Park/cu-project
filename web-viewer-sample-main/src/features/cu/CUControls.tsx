import React, { useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppMode } from '../../context/AppModeContext';
import { CUControlsProps, NavmeshMovementMode } from './types';
import SettingsPanel from './controls/SettingsPanel';
import PeoplePanel from './controls/PeoplePanel';
import ControlsMenu from './controls/ControlsMenu';
import listSvg from './List.svg';
import './CUControls.css';
import '../streaming/DarkMode.css';

export type { CUControlsSearchChipIntent } from './types';

const PeopleIcon: React.FC = () => (
    <svg xmlns="http://www.w3.org/2000/svg" width="23" height="23" viewBox="0 0 23 23" fill="none" className="cu-icon-btn-svg" aria-hidden>
        <path d="M2.875 7.18769C2.875 6.99706 2.95073 6.81424 3.08552 6.67944C3.22032 6.54465 3.40314 6.46892 3.59377 6.46892H6.93334C7.08826 5.94995 7.40654 5.49483 7.84085 5.17124C8.27515 4.84764 8.8023 4.67285 9.3439 4.67285C9.8855 4.67285 10.4126 4.84764 10.847 5.17124C11.2813 5.49483 11.5995 5.94995 11.7545 6.46892H19.4066C19.5973 6.46892 19.7801 6.54465 19.9149 6.67944C20.0497 6.81424 20.1254 6.99706 20.1254 7.18769C20.1254 7.37832 20.0497 7.56114 19.9149 7.69593C19.7801 7.83073 19.5973 7.90645 19.4066 7.90645H11.7545C11.5995 8.42543 11.2813 8.88054 10.847 9.20414C10.4126 9.52773 9.8855 9.70252 9.3439 9.70252C8.8023 9.70252 8.27515 9.52773 7.84085 9.20414C7.40654 8.88054 7.08826 8.42543 6.93334 7.90645H3.59377C3.40314 7.90645 3.22032 7.83073 3.08552 7.69593C2.95073 7.56114 2.875 7.37832 2.875 7.18769ZM19.4066 15.0941H17.5046C17.3497 14.5751 17.0314 14.12 16.5971 13.7964C16.1628 13.4728 15.6356 13.2981 15.094 13.2981C14.5524 13.2981 14.0253 13.4728 13.591 13.7964C13.1567 14.12 12.8384 14.5751 12.6835 15.0941H3.59377C3.40314 15.0941 3.22032 15.1698 3.08552 15.3046C2.95073 15.4394 2.875 15.6223 2.875 15.8129C2.875 16.0035 2.95073 16.1863 3.08552 16.3211C3.22032 16.4559 3.40314 16.5317 3.59377 16.5317H12.6835C12.8384 17.0506 13.1567 17.5057 13.591 17.8293C14.0253 18.1529 14.5524 18.3277 15.094 18.3277C15.6356 18.3277 16.1628 18.1529 16.5971 17.8293C17.0314 17.5057 17.3497 17.0506 17.5046 16.5317H19.4066C19.5973 16.5317 19.7801 16.4559 19.9149 16.3211C20.0497 16.1863 20.1254 16.0035 20.1254 15.8129C20.1254 15.6223 20.0497 15.4394 19.9149 15.3046C19.7801 15.1698 19.5973 15.0941 19.4066 15.0941Z" fill="#351A84"/>
    </svg>
);

const WalkingPersonGlyph: React.FC<{ className?: string }> = ({ className }) => (
    <svg className={className} viewBox="0 0 24 24" fill="none" aria-hidden preserveAspectRatio="xMidYMid meet">
        <circle cx="12" cy="5.5" r="2.2" stroke="currentColor" strokeWidth="1.4" />
        <path
            d="M12 8v3.5l-2.5 6M12 11.5l2.2 5.8M9.5 14L8 19.5M14.5 14l1.5 5.5"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
        />
    </svg>
);

const WheelchairGlyph: React.FC<{ className?: string }> = ({ className }) => (
    <svg className={className} viewBox="0 0 24 24" fill="none" aria-hidden preserveAspectRatio="xMidYMid meet">
        <circle cx="9" cy="6.5" r="2" stroke="currentColor" strokeWidth="1.4" />
        <path
            d="M10.5 8.5l2 3.5h4.5M7 19.5a4 4 0 108.2-3.2M17 17.5h-3.5"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
        />
        <circle cx="17" cy="17.5" r="2.5" stroke="currentColor" strokeWidth="1.4" />
    </svg>
);

const CUControls: React.FC<CUControlsProps> = ({
    isVisible,
    isViewer,
    onSearchChipNavigate,
    hasActiveConversation = false,
    onOpenAssistantChat,
    hidePeopleGroupsButton = false,
    hideHamburgerButton = false,
    hideMovementModeButton = false,
    embeddedInSeatRoute = false,
    onSendToAI,
    lastAIResponseText,
    lastAIResponseIsError = false,
    aiTyping = false,
    navmeshMode = 'walking',
    navmeshBaking = false,
    onNavmeshModeChange,
}) => {
    const { t } = useTranslation();
    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const [isPeopleOpen, setIsPeopleOpen] = useState(false);
    const [isSettingsPanelOpen, setIsSettingsPanelOpen] = useState(false);
    const [movementMenuOpen, setMovementMenuOpen] = useState(false);
    const { setMode } = useAppMode();

    const showMovementUi = !hideMovementModeButton && typeof onNavmeshModeChange === 'function';

    useEffect(() => {
        if (typeof window === 'undefined') return;
        const onToggle = () => {
            setIsMenuOpen((prev) => !prev);
            setIsPeopleOpen(false);
            setIsSettingsPanelOpen(false);
            setMovementMenuOpen(false);
        };
        const onReopen = () => {
            setIsMenuOpen(false);
            setIsPeopleOpen(false);
            setIsSettingsPanelOpen(false);
            setMovementMenuOpen(false);
            requestAnimationFrame(() => setIsMenuOpen(true));
        };
        window.addEventListener('cu-controls-toggle-menu', onToggle);
        window.addEventListener('cu-controls-reopen-menu', onReopen);
        const onOpenWorldSettings = () => {
            setIsSettingsPanelOpen(false);
            setIsMenuOpen(false);
            setMovementMenuOpen(false);
            setIsPeopleOpen(true);
        };
        window.addEventListener('cu-open-3d-world-settings', onOpenWorldSettings);
        return () => {
            window.removeEventListener('cu-controls-toggle-menu', onToggle);
            window.removeEventListener('cu-controls-reopen-menu', onReopen);
            window.removeEventListener('cu-open-3d-world-settings', onOpenWorldSettings);
        };
    }, []);

    if (!isVisible || isViewer) return null;

    const toggleMenu = () => {
        setIsMenuOpen((prev) => !prev);
        if (isPeopleOpen) setIsPeopleOpen(false);
        setIsSettingsPanelOpen(false);
        setMovementMenuOpen(false);
    };

    const togglePeople = () => {
        setIsPeopleOpen((prev) => !prev);
        if (isMenuOpen) setIsMenuOpen(false);
        setIsSettingsPanelOpen(false);
        setMovementMenuOpen(false);
    };

    const toggleMovementMenu = () => {
        setMovementMenuOpen((prev) => !prev);
        setIsMenuOpen(false);
        setIsPeopleOpen(false);
        setIsSettingsPanelOpen(false);
    };

    const closeMenu = () => setIsMenuOpen(false);

    const openSettingsPanel = () => {
        setIsPeopleOpen(false);
        setIsSettingsPanelOpen(true);
        setIsMenuOpen(false);
        setMovementMenuOpen(false);
    };

    const closeSettingsPanel = () => setIsSettingsPanelOpen(false);

    const closeSettingsAndOpenControlsMenu = () => {
        setIsSettingsPanelOpen(false);
        setIsPeopleOpen(false);
        setMovementMenuOpen(false);
        setIsMenuOpen(true);
    };

    const switchToDevMode = () => {
        setIsMenuOpen(false);
        setIsPeopleOpen(false);
        setIsSettingsPanelOpen(false);
        setMovementMenuOpen(false);
        setMode('dev');
    };

    const pickMovementMode = (mode: NavmeshMovementMode) => {
        if (navmeshBaking) return;
        onNavmeshModeChange?.(mode);
    };

    return (
        <div className={`cu-controls${embeddedInSeatRoute ? ' cu-controls--seat-route-embed' : ''}`}>
            {!hideHamburgerButton && (
                <button
                    className={`cu-hamburger ${isMenuOpen ? 'open' : ''}`}
                    onClick={toggleMenu}
                    title={t('controls.openControls')}
                    type="button"
                    aria-expanded={isMenuOpen}
                    aria-controls="cu-controls-menu-dialog"
                >
                    <img src={listSvg} alt="" className="cu-hamburger-icon" />
                </button>
            )}

            {!hidePeopleGroupsButton && (
                <button
                    type="button"
                    className={`cu-icon-btn ${isPeopleOpen ? 'active' : ''}`}
                    onClick={togglePeople}
                    title={t('controls.peopleGroups')}
                >
                    <PeopleIcon />
                </button>
            )}

            {showMovementUi && (
                <div className="cu-movement-mode-wrap">
                    {movementMenuOpen && (
                        <div
                            className="cu-movement-mode-pill"
                            role="group"
                            aria-label={t('controls.movementMode')}
                            id="cu-movement-mode-popover"
                        >
                            <button
                                type="button"
                                className={`cu-movement-mode-option${navmeshMode === 'wheelchair' ? ' cu-movement-mode-option--active' : ''}`}
                                onClick={() => pickMovementMode('wheelchair')}
                                disabled={navmeshBaking}
                                aria-pressed={navmeshMode === 'wheelchair'}
                            >
                                <WheelchairGlyph className="cu-movement-mode-option-icon" />
                                <span className="cu-movement-mode-option-label">{t('seat.wheelchair')}</span>
                            </button>
                            <button
                                type="button"
                                className={`cu-movement-mode-option${navmeshMode === 'walking' ? ' cu-movement-mode-option--active' : ''}`}
                                onClick={() => pickMovementMode('walking')}
                                disabled={navmeshBaking}
                                aria-pressed={navmeshMode === 'walking'}
                            >
                                <WalkingPersonGlyph className="cu-movement-mode-option-icon" />
                                <span className="cu-movement-mode-option-label">{t('controls.walkingMode')}</span>
                            </button>
                            <button
                                type="button"
                                className="cu-movement-mode-close"
                                onClick={() => setMovementMenuOpen(false)}
                                aria-label={t('controls.closeMovementMenu')}
                            >
                                <svg
                                    className="cu-movement-mode-close-svg"
                                    width="14"
                                    height="14"
                                    viewBox="0 0 14 14"
                                    fill="none"
                                    aria-hidden
                                >
                                    <path
                                        d="M3 3l8 8M11 3l-8 8"
                                        stroke="currentColor"
                                        strokeWidth="1.35"
                                        strokeLinecap="round"
                                    />
                                </svg>
                            </button>
                        </div>
                    )}
                    <button
                        type="button"
                        className={`cu-movement-mode-trigger ${movementMenuOpen || navmeshMode === 'walking' ? 'cu-movement-mode-trigger--lavender' : ''}`}
                        onClick={toggleMovementMenu}
                        title={t('controls.movementMode')}
                        aria-expanded={movementMenuOpen}
                        aria-controls="cu-movement-mode-popover"
                    >
                        {navmeshMode === 'wheelchair' ? (
                            <WheelchairGlyph className="cu-movement-mode-trigger-icon" />
                        ) : (
                            <WalkingPersonGlyph className="cu-movement-mode-trigger-icon" />
                        )}
                    </button>
                </div>
            )}

            {!hidePeopleGroupsButton && isPeopleOpen && (
                <PeoplePanel onClose={() => setIsPeopleOpen(false)} />
            )}

            {isMenuOpen && (
                <ControlsMenu
                    onClose={closeMenu}
                    onSearchChipNavigate={onSearchChipNavigate}
                    onOpenSettings={openSettingsPanel}
                    onSwitchToDevMode={switchToDevMode}
                    onSendToAI={onSendToAI}
                    hasActiveConversation={hasActiveConversation}
                    onOpenAssistantChat={onOpenAssistantChat}
                    lastAIResponseText={lastAIResponseText}
                    lastAIResponseIsError={lastAIResponseIsError}
                    aiTyping={aiTyping}
                />
            )}

            {isSettingsPanelOpen && (
                <SettingsPanel
                    onClose={closeSettingsPanel}
                    onBackToMenu={closeSettingsAndOpenControlsMenu}
                />
            )}
        </div>
    );
};

export default CUControls;
