import { useEffect } from 'react';
import { useVisualViewportInsets } from '../hooks/useVisualViewportInsets';

/**
 * Publishes visual-viewport chrome insets as CSS custom properties on `:root`.
 * Pair with `--cu-screen-top` / `--cu-screen-bottom` in `index.css`.
 */
export default function VisualViewportCssVars() {
    const { top, bottom } = useVisualViewportInsets();

    useEffect(() => {
        const root = document.documentElement;
        root.style.setProperty('--cu-vv-top-inset', `${top}px`);
        root.style.setProperty('--cu-vv-bottom-inset', `${bottom}px`);
        return () => {
            root.style.removeProperty('--cu-vv-top-inset');
            root.style.removeProperty('--cu-vv-bottom-inset');
        };
    }, [top, bottom]);

    return null;
}
