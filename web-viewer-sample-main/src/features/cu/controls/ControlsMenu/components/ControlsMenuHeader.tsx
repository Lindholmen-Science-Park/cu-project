import React from 'react';
import { useTranslation } from 'react-i18next';
import listSvg from '@icons/search-bar/List.svg';
import PanelCloseButton from '../../PanelCloseButton';

interface ControlsMenuHeaderProps {
    isSearchOverlayOpen: boolean;
    onCloseMenu: () => void;
    onCloseSearchOverlay: () => void;
}

const ControlsMenuHeader: React.FC<ControlsMenuHeaderProps> = ({
    isSearchOverlayOpen,
    onCloseMenu,
    onCloseSearchOverlay,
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
                <img src={listSvg} alt="" className="cu-hamburger-icon" />
            </button>
        );
    }

    return (
        <PanelCloseButton
            className="cu-controls-menu-x"
            onClick={(e) => {
                e.stopPropagation();
                onCloseMenu();
            }}
        />
    );
};

export default ControlsMenuHeader;
