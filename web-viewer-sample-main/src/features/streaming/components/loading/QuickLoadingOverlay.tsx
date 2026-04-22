import React from 'react';
import LoadingSpinner from './LoadingSpinner';
import './QuickLoadingOverlay.css';

export interface QuickLoadingOverlayProps {
    /** Centered label rendered under the spinner. Optional. */
    message?: string;
    /** When true, the overlay can be dismissed by clicking through (no scrim). */
    nonBlocking?: boolean;
}

/**
 * Translucent in-context loading indicator — Navy Purple at 60% opacity with
 * the dark spinner centered. Shown for short async actions where the world
 * (or settings panel) behind should remain visible.
 */
const QuickLoadingOverlay: React.FC<QuickLoadingOverlayProps> = ({
    message,
    nonBlocking = false,
}) => {
    return (
        <div
            className="quick-loading-overlay"
            role="status"
            aria-live="polite"
            aria-busy="true"
            style={nonBlocking ? { pointerEvents: 'none' } : undefined}
        >
            <LoadingSpinner variant="dark" size={180} label={message} />
            {message && <div className="quick-loading-overlay__label">{message}</div>}
        </div>
    );
};

export default QuickLoadingOverlay;
