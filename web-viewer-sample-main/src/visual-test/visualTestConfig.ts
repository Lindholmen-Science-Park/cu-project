export interface VisualTestQuery {
    view: string;
    anchor: string | null;
    theme: 'light' | 'dark';
    lang: string;
    width: number;
    height: number;
    extra: Record<string, string>;
}

export function parseVisualTestQuery(search = window.location.search): VisualTestQuery {
    const params = new URLSearchParams(search);
    const reserved = new Set(['view', 'anchor', 'theme', 'lang', 'width', 'height']);
    const extra: Record<string, string> = {};
    params.forEach((value, key) => {
        if (!reserved.has(key)) extra[key] = value;
    });

    return {
        view: params.get('view') || 'settings',
        anchor: params.get('anchor'),
        theme: params.get('theme') === 'light' ? 'light' : 'dark',
        lang: (params.get('lang') || 'en').split('-')[0],
        width: Math.max(320, Number(params.get('width') || 390)),
        height: Math.max(480, Number(params.get('height') || 844)),
        extra,
    };
}

/** Post-mount actions keyed by view or view:anchor (e.g. settings:world3d). */
export function runVisualTestAnchorAction(view: string, anchor: string | null): boolean {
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
