import { useLayoutEffect } from 'react';

export function useSettingsThemeSync(settingsLightMode: boolean, textSizePct: number) {
    useLayoutEffect(() => {
        if (typeof document === 'undefined') return;
        document.documentElement.setAttribute('data-theme', settingsLightMode ? 'light' : 'dark');
        document.documentElement.style.setProperty('--cu-app-font-scale', String(textSizePct / 100));
    }, [settingsLightMode, textSizePct]);
}
