import React from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsMenuListIcon } from '../../settings-icons/SettingsIcons';
import PanelCloseButton from '../../PanelCloseButton';
import { LeaveAccessCityButton } from '../../LeaveAccessCity';

interface ControlsMenuHeaderProps {
    isSearchOverlayOpen: boolean;
    onCloseMenu: () => void;
    onCloseSearchOverlay: () => void;
    onRequestLeave: (event: React.MouseEvent<HTMLButtonElement>) => void;
    showLeaveButton?: boolean;
}

const ControlsMenuHeader: React.FC<ControlsMenuHeaderProps> = ({
    isSearchOverlayOpen,
    onCloseMenu,
    onCloseSearchOverlay,
    onRequestLeave,
    showLeaveButton = true,
}) => {
    const { t } = useTranslation();

    if (isSearchOverlayOpen) {
        return (
            <button
                type="button"
                className="cu-hamburger cu-controls-menu-frost-hamburger"
                title={t('settings.backToQuickActions')}
                aria-label={t('controls.backCloseSearch')}
                onClick={(e) => {
                    e.stopPropagation();
                    onCloseSearchOverlay();
                }}
            >
                <SettingsMenuListIcon />
            </button>
        );
    }

    return (
        <>
            {showLeaveButton && <LeaveAccessCityButton onClick={onRequestLeave} />}
            <PanelCloseButton
                className="cu-controls-menu-x"
                onClick={(e) => {
                    e.stopPropagation();
                    onCloseMenu();
                }}
            />
        </>
    );
};

export default ControlsMenuHeader;
