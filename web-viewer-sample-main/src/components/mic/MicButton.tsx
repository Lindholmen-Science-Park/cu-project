import React from 'react';
import { MainViewMicrophoneIcon } from '../../features/cu/controls/main-icons/MainViewIcons';
import '../../features/cu/controls/PanelCloseButton.css';
import './MicButton.css';

export type MicButtonProps = Omit<React.ComponentPropsWithoutRef<'button'>, 'type' | 'children' | 'aria-pressed'> & {
    /** Reflects listening / recording for toggles (maps to `aria-pressed`). */
    pressed?: boolean;
};

/**
 * Shared voice-input control: one SVG, one size, one chrome across the app.
 * Dark-theme overrides live in {@link ../../features/streaming/DarkMode.css}.
 */
export const MicButton = React.forwardRef<HTMLButtonElement, MicButtonProps>(function MicButton(
    { pressed, className, disabled, ...rest },
    ref,
) {
    return (
        <button
            ref={ref}
            type="button"
            className={['mic-button', 'cu-round-icon-btn', 'cu-round-icon-btn--40', className]
                .filter(Boolean)
                .join(' ')}
            disabled={disabled}
            aria-pressed={pressed === undefined ? undefined : pressed}
            {...rest}
        >
            <MainViewMicrophoneIcon className="mic-button__icon" style={{ color: 'inherit' }} />
        </button>
    );
});
