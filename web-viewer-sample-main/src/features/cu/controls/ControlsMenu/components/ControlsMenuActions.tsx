import React from 'react';
import { useTranslation } from 'react-i18next';
import exploreMenuIconUrl from '@icons/main_menu/Explore illu.svg';
import overviewMenuIconUrl from '@icons/main_menu/Overview.svg';
import ControlsMenuActionCard from './ControlsMenuActionCard';
import { CONTROLS_MENU_NAV_ACTIONS } from '../constants';

interface ControlsMenuActionsProps {
    explorePressedFlash: boolean;
    isOverview: boolean;
    onExploreClick: () => void;
    onOverviewClick: () => void;
    onOpenBookmarks: () => void;
    onOpenVenueMap: () => void;
    onOpenSettings: () => void;
}

const ControlsMenuActions: React.FC<ControlsMenuActionsProps> = ({
    explorePressedFlash,
    isOverview,
    onExploreClick,
    onOverviewClick,
    onOpenBookmarks,
    onOpenVenueMap,
    onOpenSettings,
}) => {
    const { t } = useTranslation();

    const navHandlers: Record<string, () => void> = {
        bookmarks: onOpenBookmarks,
        venueMap: onOpenVenueMap,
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
                <ControlsMenuActionCard
                    iconUrl={exploreMenuIconUrl}
                    title={t('controls.explore')}
                    subtitle={t('controls.visitVirtually')}
                    titleAttr={t('controls.explore')}
                    ariaLabel={t('controls.exploreDescription')}
                    pressed={explorePressedFlash}
                    onClick={(e) => {
                        e.stopPropagation();
                        onExploreClick();
                    }}
                />
                <ControlsMenuActionCard
                    iconUrl={overviewMenuIconUrl}
                    title={t('controls.overviewMenuTitle')}
                    subtitle={t('controls.overviewMenuSubtitle')}
                    titleAttr={t('controls.overviewMenuTitle')}
                    ariaLabel={t('controls.overviewMenuDescription')}
                    pressed={isOverview}
                    ariaPressed={isOverview}
                    onClick={(e) => {
                        e.stopPropagation();
                        onOverviewClick();
                    }}
                />
                {CONTROLS_MENU_NAV_ACTIONS.map((action) => (
                    <ControlsMenuActionCard
                        key={action.id}
                        iconUrl={action.iconUrl}
                        title={t(action.titleKey)}
                        subtitle={t(action.subtitleKey)}
                        titleAttr={t(action.titleKey)}
                        ariaLabel={t(action.descriptionKey)}
                        onClick={(e) => {
                            e.stopPropagation();
                            navHandlers[action.id]();
                        }}
                    />
                ))}
            </div>
        </div>
    );
};

export default ControlsMenuActions;
