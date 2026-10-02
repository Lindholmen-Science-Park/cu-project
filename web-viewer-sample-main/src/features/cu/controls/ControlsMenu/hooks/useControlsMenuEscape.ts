import { useEffect } from 'react';

export function useControlsMenuEscape(
    isSearchOverlayOpen: boolean,
    onCloseMenu: () => void,
    onCloseSearchOverlay: () => void,
    leaveDialogOpen = false,
) {
    // Escape closes search overlay
    useEffect(() => {
        if (!isSearchOverlayOpen) return;
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                e.stopPropagation();
                onCloseSearchOverlay();
            }
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [isSearchOverlayOpen, onCloseSearchOverlay]);

    // Escape closes the whole ControlsMenu when no inner overlay handled it
    // first (WCAG 2.1.1 Keyboard / dialog dismissal pattern).
    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key !== 'Escape') return;
            // The search overlay handler above stops propagation, so by the time
            // we get here we know no inner overlay claimed the key press.
            if (isSearchOverlayOpen || leaveDialogOpen) return;
            onCloseMenu();
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [isSearchOverlayOpen, leaveDialogOpen, onCloseMenu]);
}
