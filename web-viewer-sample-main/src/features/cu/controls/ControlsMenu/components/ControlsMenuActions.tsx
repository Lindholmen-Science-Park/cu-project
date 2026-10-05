import React from 'react';
import { useTranslation } from 'react-i18next';
import ControlsMenuActionCard from './ControlsMenuActionCard';
import { CONTROLS_MENU_NAV_ACTIONS, type ControlsMenuNavAction } from '../constants';

interface ControlsMenuActionsProps {
    onOpenSearch: () => void;
    onOpenBookmarks: () => void;
    onOpenVenueMap: () => void;
    onOpenSettings: () => void;
}

const ControlsMenuActions: React.FC<ControlsMenuActionsProps> = ({
    onOpenSearch,
    onOpenBookmarks,
    onOpenVenueMap,
    onOpenSettings,
}) => {
    const { t } = useTranslation();

    const navHandlers: Record<ControlsMenuNavAction['id'], () => void> = {
        search: onOpenSearch,
        venueMap: onOpenVenueMap,
        bookmarks: onOpenBookmarks,
        settings: onOpenSettings,
    };

    return (
        <div
            className="cu-controls-menu-body"
            onClick={(e) => e.stopPropagation()}
        >
            <div
                className="cu-controls-menu-actions"
                role="group"
                aria-label={t('controls.quickActions')}
            >
                {CONTROLS_MENU_NAV_ACTIONS.map((action) => {
                    const Icon = action.Icon;
                    return (
                        <ControlsMenuActionCard
                            key={action.id}
                            icon={<Icon />}
                            title={t(action.titleKey)}
                            subtitle={t(action.subtitleKey)}
                            titleAttr={t(action.titleKey)}
                            ariaLabel={t(action.descriptionKey)}
                            onClick={(e) => {
                                e.stopPropagation();
                                navHandlers[action.id]();
                            }}
                        />
                    );
                })}
            </div>
        </div>
    );
};

export default ControlsMenuActions;
