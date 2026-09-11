import { useEffect, useRef } from 'react';

export interface UseFocusRestoreOptions {
    /**
     * When false, cleanup does not restore focus. Use when a dialog is only
     * backgrounded (child sheet / `inert`) rather than closed — restoring to a
     * search `<input>` on iOS summons the keyboard and the panel flashes away.
     */
    restoreFocus?: boolean;
}

/**
 * WCAG 2.4.3 — restore focus to the element that opened a modal/overlay on unmount.
 * Capture runs once on mount; restore runs on cleanup.
 */
export function useFocusRestore(enabled = true, options?: UseFocusRestoreOptions): void {
    const openerRef = useRef<HTMLElement | null>(null);
    const restoreFocusRef = useRef(options?.restoreFocus !== false);
    restoreFocusRef.current = options?.restoreFocus !== false;

    useEffect(() => {
        if (!enabled) return;
        openerRef.current = (document.activeElement as HTMLElement | null) ?? null;
        return () => {
            if (!restoreFocusRef.current) return;
            const opener = openerRef.current;
            if (opener && document.body.contains(opener)) {
                try {
                    opener.focus({ preventScroll: true });
                } catch {
                    opener.focus();
                }
            }
        };
    }, [enabled]);
}
