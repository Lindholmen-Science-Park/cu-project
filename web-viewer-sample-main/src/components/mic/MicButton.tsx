import React from 'react';
import micSvg from '@icons/chat/Microphone.svg';
import './MicButton.css';

export type MicButtonProps = Omit<React.ComponentPropsWithoutRef<'button'>, 'type' | 'children' | 'aria-pressed'> & {
    /** Reflects listening / recording for toggles (maps to `aria-pressed`). */
    pressed?: boolean;
    /** Optional active-state glyph for click-to-stop recording controls. */
    activeIcon?: 'stop';
};

/**
 * Shared voice-input control: one SVG, one size, one chrome across the app.
 * Dark-theme overrides live in {@link ../../features/streaming/DarkMode.css}.
 */
export const MicButton = React.forwardRef<HTMLButtonElement, MicButtonProps>(function MicButton(
    { pressed, activeIcon, className, disabled, ...rest },
    ref,
) {
    const showStopIcon = pressed && activeIcon === 'stop';

    return (
        <button
            ref={ref}
            type="button"
            className={['mic-button', className].filter(Boolean).join(' ')}
            disabled={disabled}
            aria-pressed={pressed === undefined ? undefined : pressed}
            {...rest}
        >
            {showStopIcon ? (
                <span className="mic-button__stop-icon" aria-hidden="true" />
            ) : (
                <img
                    className="mic-button__icon"
                    src={micSvg}
                    alt=""
                    width={20}
                    height={20}
                    draggable={false}
                />
            )}
        </button>
    );
});
