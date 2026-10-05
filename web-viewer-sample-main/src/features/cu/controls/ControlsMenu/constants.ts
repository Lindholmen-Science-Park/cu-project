import type { ComponentType } from 'react';
import {
    MenuBookmarkIcon,
    MenuSearchIcon,
    MenuSettingsIcon,
    MenuVenueMapIcon,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

export interface ControlsMenuNavAction {
    id: 'search' | 'venueMap' | 'bookmarks' | 'settings';
    Icon: ComponentType<FigmaIconProps>;
    titleKey: string;
    subtitleKey: string;
    descriptionKey: string;
}

export const CONTROLS_MENU_NAV_ACTIONS: ControlsMenuNavAction[] = [
    {
        id: 'search',
        Icon: MenuSearchIcon,
        titleKey: 'common.search',
        subtitleKey: 'controls.searchMenuSubtitle',
        descriptionKey: 'controls.searchMenuDescription',
    },
    {
        id: 'venueMap',
        Icon: MenuVenueMapIcon,
        titleKey: 'controls.venueMapTitle',
        subtitleKey: 'controls.venueMapSubtitle',
        descriptionKey: 'controls.venueMapDescription',
    },
    {
        id: 'bookmarks',
        Icon: MenuBookmarkIcon,
        titleKey: 'controls.bookmarksTitle',
        subtitleKey: 'controls.bookmarksSubtitle',
        descriptionKey: 'controls.bookmarksDescription',
    },
    {
        id: 'settings',
        Icon: MenuSettingsIcon,
        titleKey: 'controls.settingsTitle',
        subtitleKey: 'controls.settingsSubtitle',
        descriptionKey: 'controls.settingsDescription',
    },
];
