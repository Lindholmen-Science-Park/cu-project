/**
 * CU controls chrome events (window CustomEvent / Event bus).
 * Matches existing `cu-controls-toggle-menu` / `cu-controls-reopen-menu`.
 */

/** Close ControlsMenu + search overlay (and sibling CU panels). */
export const CU_CONTROLS_CLOSE_ALL = 'cu-controls-close-all';

export function closeCuControlsMenu(): void {
    if (typeof window === 'undefined') return;
    window.dispatchEvent(new Event(CU_CONTROLS_CLOSE_ALL));
}
