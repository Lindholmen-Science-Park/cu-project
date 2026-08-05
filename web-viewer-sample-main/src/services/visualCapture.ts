/** Playwright visual capture — uses the real SPA, not the isolated harness. */

export type VisualCaptureView =
    | 'settings'
    | 'controls-menu'
    | 'bookmarks'
    | 'people-panel'
    | 'venue-map'
    | 'export-share';

export interface VisualCaptureParams {
    enabled: boolean;
    view: VisualCaptureView | null;
    anchor: string | null;
    theme: 'light' | 'dark';
    lang: string;
}

const VIEW_IDS: readonly VisualCaptureView[] = [
    'settings',
    'controls-menu',
    'bookmarks',
    'people-panel',
    'venue-map',
    'export-share',
];

export function parseVisualCaptureParams(search = window.location.search): VisualCaptureParams {
    const params = new URLSearchParams(search);
    const enabled = params.get('visualCapture') === '1';
    const viewRaw = params.get('view');
    const view = VIEW_IDS.includes(viewRaw as VisualCaptureView)
        ? (viewRaw as VisualCaptureView)
        : null;

    return {
        enabled,
        view,
        anchor: params.get('anchor'),
        theme: params.get('theme') === 'light' ? 'light' : 'dark',
        lang: (params.get('lang') || 'en').split('-')[0],
    };
}

/** Read once per page load (URL is fixed for Playwright capture). */
export const visualCaptureParams = parseVisualCaptureParams();

export function isVisualCaptureMode(): boolean {
    return visualCaptureParams.enabled;
}

export function markVisualCaptureReady(): void {
    document.documentElement.setAttribute('data-visual-capture-ready', 'true');
}

export function runVisualCaptureAnchorAction(view: string | null, anchor: string | null): boolean {
    if (view === 'settings' && anchor === 'world3d') {
        document.getElementById('cu-settings-anchor-world3d')?.click();
        return true;
    }
    if (view === 'settings' && anchor === 'general') {
        document.getElementById('cu-settings-anchor-general')?.click();
        return true;
    }
    return false;
}
