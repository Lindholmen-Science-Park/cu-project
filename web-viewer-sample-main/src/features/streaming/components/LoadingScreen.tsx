import React from 'react';
import './LoadingScreen.css';

export type LoadingScreenVariant = 'overlay' | 'fullscreen' | 'inline';
export type LoadingScreenBackdrop = 'translucent' | 'blur' | 'solid' | 'none';

export interface LoadingScreenProps {
    /** Whether the loader is shown. When false the component renders nothing. */
    visible?: boolean;
    /** Optional message rendered below the spinner. */
    message?: React.ReactNode;
    /**
     * - `overlay` (default): `position: absolute; inset: 0` — fills the closest positioned ancestor.
     * - `fullscreen`: `position: fixed; inset: 0` — covers the whole viewport.
     * - `inline`: no positioning — caller controls layout (useful inside flex/grid cells).
     */
    variant?: LoadingScreenVariant;
    /**
     * Background style:
     * - `translucent` (default): light translucent fill that lets the underlying UI show through.
     * - `blur`: same as translucent but adds a backdrop blur.
     * - `solid`: opaque fill (uses theme background).
     * - `none`: transparent — only the spinner is visible.
     */
    backdrop?: LoadingScreenBackdrop;
    /** Spinner diameter in px. Default 96. */
    size?: number;
    /** Extra class on the root element. */
    className?: string;
    /** Optional extra content rendered below the message (e.g. a Cancel button). */
    children?: React.ReactNode;
    /** ARIA label for the spinner; defaults to the message or "Loading". */
    ariaLabel?: string;
}

/**
 * Reusable busy indicator. Defaults render an `overlay` that covers the
 * nearest positioned ancestor, so a parent only needs `position: relative`.
 */
const LoadingScreen: React.FC<LoadingScreenProps> = ({
    visible = true,
    message,
    variant = 'overlay',
    backdrop = 'translucent',
    size = 96,
    className,
    children,
    ariaLabel,
}) => {
    if (!visible) return null;

    const rootClass = [
        'gv-loading-screen',
        `gv-loading-screen--${variant}`,
        `gv-loading-screen--backdrop-${backdrop}`,
        className,
    ]
        .filter(Boolean)
        .join(' ');

    const label =
        ariaLabel ?? (typeof message === 'string' ? message : 'Loading');

    return (
        <div
            className={rootClass}
            role="status"
            aria-live="polite"
            aria-busy="true"
        >
            <div
                className="gv-loading-screen__spinner"
                style={{ width: size, height: size }}
                aria-label={label}
            >
                <span className="gv-loading-screen__arc gv-loading-screen__arc--outer" />
                <span className="gv-loading-screen__arc gv-loading-screen__arc--inner" />
            </div>
            {message != null && (
                <div className="gv-loading-screen__message">{message}</div>
            )}
            {children}
        </div>
    );
};

export default LoadingScreen;
