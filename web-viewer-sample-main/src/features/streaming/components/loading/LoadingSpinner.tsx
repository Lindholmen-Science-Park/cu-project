import React from 'react';
import logoJumpSwing from '@icons/loading/logo-jump-swing.gif';
import './LoadingSpinner.css';

interface LoadingSpinnerProps {
    size?: number;
}

/**
 * Brand jump-swing logo animation used by every loading screen. Marked with
 * `essential-motion` so it keeps animating under prefers-reduced-motion
 * (WCAG 2.2.2 accepted exception).
 */
const LoadingSpinner: React.FC<LoadingSpinnerProps> = ({
    size = 180,
}) => {
    return (
        <img
            src={logoJumpSwing}
            alt=""
            aria-hidden="true"
            className="loading-brand-logo essential-motion"
            style={{ width: size, height: size }}
            draggable={false}
        />
    );
};

export default LoadingSpinner;
