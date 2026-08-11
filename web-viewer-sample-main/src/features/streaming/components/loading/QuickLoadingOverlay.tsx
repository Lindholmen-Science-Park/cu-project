import React, { useEffect } from 'react';
import { createPortal } from 'react-dom';
import LoadingBrandCenter from './LoadingBrandCenter';
import LoadingFooter from './LoadingFooter';
import { useLoadingProgressCreep } from './useLoadingProgressCreep';
import { useLoaderSession } from './useLoaderSession';
import './QuickLoadingOverlay.css';

export interface QuickLoadingOverlayProps {
    /** When false, progress completes to 100% briefly before the overlay hides. */
    active?: boolean;
    /** Centered label rendered under the logo. Optional. */
    message?: string;
    /** When true, the overlay can be dismissed by clicking through (no scrim). */
    nonBlocking?: boolean;
    /**
     * When true, portals to `document.body` and raises z-index above CU search panels.
     */
    stackAbovePanels?: boolean;
    /** Explicit 0–100 progress; when omitted, creeps while active. */
    progress?: number;
    /** When false, progress stays at `progress` / start without creeping. Default true. */
    animateProgress?: boolean;
    /** Fired when the overlay is shown or fully dismissed (after completion hold). */
    onVisibleChange?: (visible: boolean) => void;
}

/**
 * Translucent in-session loader — Navy Purple scrim at 60% opacity, brand logo,
 * optional label + progress bar, and the EU funding footer.
 */
const QuickLoadingOverlay: React.FC<QuickLoadingOverlayProps> = ({
    active = true,
    message,
    nonBlocking = false,
    stackAbovePanels = false,
    progress: progressProp,
    animateProgress = true,
    onVisibleChange,
}) => {
    const creep = useLoadingProgressCreep(
        active && animateProgress && progressProp === undefined,
        { start: 6, cap: 72, durationMs: 28000 },
    );
    const targetProgress = progressProp ?? creep;
    const { visible, progress, completing } = useLoaderSession(active, targetProgress);

    useEffect(() => {
        onVisibleChange?.(visible);
    }, [visible, onVisibleChange]);

    const cls = [
        'quick-loading-overlay',
        stackAbovePanels ? 'quick-loading-overlay--above-panels' : '',
    ]
        .filter(Boolean)
        .join(' ');

    if (!visible) return null;

    const overlay = (
        <div
            className={cls}
            role="status"
            aria-live="polite"
            aria-busy="true"
            style={nonBlocking ? { pointerEvents: 'none' } : undefined}
        >
            <div className="quick-loading-overlay__main">
                <LoadingBrandCenter
                    message={message}
                    progress={progress}
                    progressSnap={completing}
                />
            </div>
            <LoadingFooter />
        </div>
    );

    if (stackAbovePanels && typeof document !== 'undefined') {
        return createPortal(overlay, document.body);
    }

    return overlay;
};

export default QuickLoadingOverlay;
