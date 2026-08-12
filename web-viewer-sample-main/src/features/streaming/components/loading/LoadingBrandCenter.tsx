import React from 'react';
import LoadingSpinner from './LoadingSpinner';
import './LoadingBrandCenter.css';

export interface LoadingBrandCenterProps {
    message?: string;
    spinnerSize?: number;
    titleId?: string;
    /** 0–100 determinate fill; omit for indeterminate sweep. */
    progress?: number;
    /** When true, bar snaps quickly to the target (completion beat). */
    progressSnap?: boolean;
}

/**
 * Shared logo + label + progress bar for LoadingScreen and QuickLoadingOverlay.
 */
const LoadingBrandCenter: React.FC<LoadingBrandCenterProps> = ({
    message,
    spinnerSize = 180,
    titleId,
    progress,
    progressSnap = false,
}) => {
    const determinate = typeof progress === 'number' && Number.isFinite(progress);
    const clamped = determinate ? Math.max(4, Math.min(100, progress)) : undefined;
    const barStyle = determinate
        ? ({ '--loading-progress': `${clamped}%` } as React.CSSProperties)
        : undefined;

    return (
        <div className="loading-brand-center">
            <LoadingSpinner size={spinnerSize} />
            {message ? (
                <div id={titleId} className="loading-brand-center__label">
                    {message}
                </div>
            ) : null}
            <div
                className="loading-brand-center__bar essential-motion"
                role="progressbar"
                aria-label={message}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={determinate ? Math.round(clamped!) : undefined}
                aria-valuetext={
                    determinate
                        ? `${message ?? 'Loading'} ${Math.round(clamped!)}%`
                        : message
                }
            >
                <div
                    className={
                        determinate
                            ? `loading-brand-center__bar-fill loading-brand-center__bar-fill--determinate${
                                  progressSnap ? ' loading-brand-center__bar-fill--snap' : ''
                              }`
                            : 'loading-brand-center__bar-fill'
                    }
                    style={barStyle}
                />
            </div>
        </div>
    );
};

export default LoadingBrandCenter;
