import bookmarksMenuIconUrl from '@icons/main_menu/Bookmarks.svg';
import venueMapMenuIconUrl from '@icons/main_menu/Venue-map.svg';
import settingsMenuIconUrl from '@icons/main_menu/Settings.svg';

export interface ControlsMenuNavAction {
    id: 'bookmarks' | 'venueMap' | 'settings';
    iconUrl: string;
    titleKey: string;
    subtitleKey: string;
    descriptionKey: string;
}

export const CONTROLS_MENU_NAV_ACTIONS: ControlsMenuNavAction[] = [
    {
        id: 'bookmarks',
        iconUrl: bookmarksMenuIconUrl,
        titleKey: 'controls.bookmarksTitle',
        subtitleKey: 'controls.bookmarksSubtitle',
        descriptionKey: 'controls.bookmarksDescription',
    },
    {
        id: 'venueMap',
        iconUrl: venueMapMenuIconUrl,
        titleKey: 'controls.venueMapTitle',
        subtitleKey: 'controls.venueMapSubtitle',
        descriptionKey: 'controls.venueMapDescription',
    },
    {
        id: 'settings',
        iconUrl: settingsMenuIconUrl,
        titleKey: 'controls.settingsTitle',
        subtitleKey: 'controls.settingsSubtitle',
        descriptionKey: 'controls.settingsDescription',
    },
];
