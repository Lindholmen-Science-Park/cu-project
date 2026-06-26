import { SETTINGS_SHARE_QUERY_PARAM } from '../../features/cu/constants';
import { getShareIdFromUrl } from './shareApi';

/** Defer `localStorage` prefs hydration while `?share=` import is resolving. */
export function shouldDeferCuPrefsHydration(href: string): boolean {
    return getShareIdFromUrl(href) != null;
}

export function stripShareParamFromWindowUrl(): void {
    if (typeof window === 'undefined') return;
    const u = new URL(window.location.href);
    if (!u.searchParams.has(SETTINGS_SHARE_QUERY_PARAM)) return;
    u.searchParams.delete(SETTINGS_SHARE_QUERY_PARAM);
    const next = `${u.pathname}${u.search}${u.hash}`;
    window.history.replaceState(window.history.state, '', next);
}
