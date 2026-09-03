import React from 'react';
import { MainViewMicrophoneIcon } from '../../features/cu/controls/main-icons/MainViewIcons';
import '../../features/cu/controls/PanelCloseButton.css';
import './MicButton.css';

export type MicButtonProps = Omit<React.ComponentPropsWithoutRef<'button'>, 'type' | 'children' | 'aria-pressed'> & {
    /** Reflects listening / recording for toggles (maps to `aria-pressed`). */
    pressed?: boolean;
    /** Optional active-state glyph for click-to-stop recording controls. */
    activeIcon?: 'stop';
    /** Optional short label shown next to the active-state glyph. */
    activeLabel?: string;
};

/**
 * Shared voice-input control: one SVG, one size, one chrome across the app.
 * Dark-theme overrides live in {@link ../../features/streaming/DarkMode.css}.
 */
export const MicButton = React.forwardRef<HTMLButtonElement, MicButtonProps>(function MicButton(
    { pressed, activeIcon, activeLabel, className, disabled, ...rest },
    ref,
) {
    const showStopIcon = pressed && activeIcon === 'stop';
    const showActiveLabel = showStopIcon && Boolean(activeLabel);

    return (
        <button
            ref={ref}
            type="button"
            className={[
                'mic-button',
                'cu-round-icon-btn',
                'cu-round-icon-btn--40',
                showActiveLabel ? 'mic-button--with-label' : '',
                className,
            ]
                .filter(Boolean)
                .join(' ')}
            disabled={disabled}
            aria-pressed={pressed === undefined ? undefined : pressed}
            {...rest}
        >
            {showStopIcon ? (
                <>
                    <span className="mic-button__stop-icon" aria-hidden="true" />
                    {showActiveLabel ? (
                        <span className="mic-button__active-label">{activeLabel}</span>
                    ) : null}
                </>
            ) : (
                <MainViewMicrophoneIcon className="mic-button__icon" style={{ color: 'inherit' }} />
            )}
        </button>
    );
});
