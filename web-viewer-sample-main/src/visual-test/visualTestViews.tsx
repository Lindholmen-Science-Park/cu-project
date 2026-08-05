import React from 'react';
import SettingsPanel from '../features/cu/controls/SettingsPanel';
import ControlsMenu from '../features/cu/controls/ControlsMenu/ControlsMenu';
import BookmarksPanel from '../features/cu/bookmarks/BookmarksPanel';
import PeoplePanel from '../features/cu/controls/PeoplePanel';
import VenueMapPanel from '../features/cu/venueMap/VenueMapPanel';

const noop = () => {};

/** Offline harness scenes — extend when adding new capturable CU panels. */
export function renderVisualTestView(view: string): React.ReactNode {
    switch (view) {
        case 'settings':
            return (
                <SettingsPanel onClose={noop} onBackToMenu={noop} onSwitchToDevMode={noop} />
            );
        case 'controls-menu':
            return (
                <ControlsMenu
                    onClose={noop}
                    onOpenBookmarks={noop}
                    onOpenVenueMap={noop}
                    onOpenSettings={noop}
                />
            );
        case 'bookmarks':
            return <BookmarksPanel onClose={noop} />;
        case 'people-panel':
            return <PeoplePanel onClose={noop} />;
        case 'venue-map':
            return <VenueMapPanel onClose={noop} />;
        default:
            return (
                <div className="visual-test-unknown-view" data-visual-test-error="unknown-view">
                    <p>Unknown harness view: {view}</p>
                    <p>Run: visual-ui.bat list-views</p>
                </div>
            );
    }
}

export const VISUAL_TEST_HARNESS_VIEWS = [
    'settings',
    'controls-menu',
    'bookmarks',
    'people-panel',
    'venue-map',
] as const;
