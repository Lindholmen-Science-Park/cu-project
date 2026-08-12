import React from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsMenuListIcon } from '../../settings-icons/SettingsIcons';
import type { SettingsAnchor } from '../types';

interface SettingsHeaderProps {
    onBackToMenu: () => void;
    activeAnchor: SettingsAnchor;
    generalPillRef: React.RefObject<HTMLButtonElement>;
    world3dPillRef: React.RefObject<HTMLButtonElement>;
    onScrollToAnchor: (anchor: SettingsAnchor) => void;
    onAnchorNavKeyDown: (e: React.KeyboardEvent<HTMLElement>) => void;
}

const SettingsHeader: React.FC<SettingsHeaderProps> = ({
    onBackToMenu,
    activeAnchor,
    generalPillRef,
    world3dPillRef,
    onScrollToAnchor,
    onAnchorNavKeyDown,
}) => {
    const { t } = useTranslation();

    return (
        <header className="cu-settings-header-bar" onClick={(e) => e.stopPropagation()}>
            <div className="cu-settings-header-inner">
                <h1 className="cu-panel-h1-title cu-settings-page-title" id="cu-settings-panel-title">
                    {t('settings.title')}
                </h1>
                <button
                    type="button"
                    className="cu-hamburger cu-settings-header-hamburger"
                    title={t('settings.backToQuickActions')}
                    aria-label={t('settings.backToControlsMenu')}
                    onClick={(e) => {
                        e.stopPropagation();
                        onBackToMenu();
                    }}
                >
                    <SettingsMenuListIcon />
                </button>
            </div>
            <nav
                className="cu-settings-anchor-nav"
                aria-label={t('settings.sectionNav')}
                onKeyDown={onAnchorNavKeyDown}
            >
                <button
                    ref={generalPillRef}
                    type="button"
                    id="cu-settings-anchor-general"
                    className={`cu-settings-anchor-pill${activeAnchor === 'general' ? ' cu-settings-anchor-pill--active' : ''}`}
                    aria-current={activeAnchor === 'general' ? 'true' : undefined}
                    onClick={() => onScrollToAnchor('general')}
                >
                    {t('settings.tabGeneral')}
                </button>
                <button
                    ref={world3dPillRef}
                    type="button"
                    id="cu-settings-anchor-world3d"
                    className={`cu-settings-anchor-pill${activeAnchor === 'world3d' ? ' cu-settings-anchor-pill--active' : ''}`}
                    aria-current={activeAnchor === 'world3d' ? 'true' : undefined}
                    onClick={() => onScrollToAnchor('world3d')}
                >
                    {t('settings.tabWorld3d')}
                </button>
            </nav>
        </header>
    );
};

export default SettingsHeader;
