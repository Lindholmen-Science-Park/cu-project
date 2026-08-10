import React from 'react';
import {
    CaptionsIcon,
    PauseIcon,
    PlayIcon,
    SettingsIcon,
    VolumeMuteIcon,
    VolumeOnIcon,
} from '@icons/FigmaIcons';
import './MediaPlayerControls.css';
import './PanelCloseButton.css';

/**
 * Shared media-player chrome — used by every overlay that plays time-based media:
 *   - `VideoBookPlayer` (chaptered MP4)
 *   - `Video360Overlay`  (equirectangular 360° MP4 on a Three.js sphere)
 *   - `SpatialSoundOverlay` (FOA / stereo audio with optional captions)
 *
 * Glyphs come from `@icons/figma/` via `FigmaIcons.tsx` so videobook, 360°, and
 * spatial-sound surfaces stay visually locked to the same Figma set.
 */

interface BaseButtonProps {
    onClick?: (e: React.MouseEvent<HTMLButtonElement>) => void;
    /** Extra classes for layout / positioning (e.g. `position: absolute; left: 0`). */
    className?: string;
    ariaLabel: string;
    title?: string;
    disabled?: boolean;
}

function joinClasses(...parts: Array<string | false | null | undefined>): string {
    return parts.filter(Boolean).join(' ');
}

const ICON_CONTAIN = { fit: 'contain' as const };

export const MediaSettingsButton: React.FC<BaseButtonProps> = ({
    onClick,
    className,
    ariaLabel,
    title,
    disabled,
}) => (
    <button
        type="button"
        className={joinClasses('mpc-btn', 'mpc-btn--settings', 'cu-round-icon-btn', className)}
        onClick={onClick}
        aria-label={ariaLabel}
        title={title ?? ariaLabel}
        disabled={disabled}
    >
        <SettingsIcon className="mpc-settings-icon" width={23} height={23} {...ICON_CONTAIN} aria-hidden />
    </button>
);

interface MuteButtonProps extends BaseButtonProps {
    /** True when audio is currently muted (glyph swap only; filled pill when unmuted). */
    muted: boolean;
}

export const MediaMuteButton: React.FC<MuteButtonProps> = ({
    muted,
    onClick,
    className,
    ariaLabel,
    title,
    disabled,
}) => (
    <button
        type="button"
        className={joinClasses(
            'mpc-btn',
            'mpc-btn--mute',
            !muted && 'mpc-btn--active',
            className,
        )}
        onClick={onClick}
        aria-label={ariaLabel}
        aria-pressed={muted}
        title={title ?? ariaLabel}
        disabled={disabled}
    >
        {muted ? (
            <VolumeMuteIcon className="mpc-volume-icon" width={20} height={20} {...ICON_CONTAIN} aria-hidden />
        ) : (
            <VolumeOnIcon className="mpc-volume-icon" width={20} height={20} {...ICON_CONTAIN} aria-hidden />
        )}
    </button>
);

interface CaptionsButtonProps extends BaseButtonProps {
    /** True when captions are currently being rendered. */
    captionsOn: boolean;
    /**
     * False when the current source has no captions track. Defaults to `true`.
     * Buttons in the false state apply `.mpc-btn--disabled` (lower opacity, no
     * pointer-events) so the affordance reads as "not available" rather than "off".
     */
    hasCaptions?: boolean;
}

export const MediaCaptionsButton: React.FC<CaptionsButtonProps> = ({
    captionsOn,
    hasCaptions = true,
    onClick,
    className,
    ariaLabel,
    title,
    disabled,
}) => (
    <button
        type="button"
        className={joinClasses(
            'mpc-btn',
            'mpc-btn--cc',
            captionsOn && hasCaptions && 'mpc-btn--active',
            !hasCaptions && 'mpc-btn--disabled',
            className,
        )}
        onClick={hasCaptions ? onClick : undefined}
        aria-label={ariaLabel}
        aria-pressed={hasCaptions ? captionsOn : undefined}
        title={title ?? ariaLabel}
        disabled={disabled || !hasCaptions}
    >
        <CaptionsIcon className="mpc-cc-icon" width={20} height={20} {...ICON_CONTAIN} aria-hidden />
    </button>
);

interface PlayPauseButtonProps extends BaseButtonProps {
    /** True when the underlying media is currently advancing. */
    isPlaying: boolean;
}

export const MediaPlayPauseButton: React.FC<PlayPauseButtonProps> = ({
    isPlaying,
    onClick,
    className,
    ariaLabel,
    title,
    disabled,
}) => (
    <button
        type="button"
        className={joinClasses('mpc-btn', 'mpc-btn--play', 'cu-round-icon-btn', 'cu-round-icon-btn--64', className)}
        onClick={onClick}
        aria-label={ariaLabel}
        title={title ?? ariaLabel}
        disabled={disabled}
    >
        {isPlaying ? (
            <PauseIcon className="mpc-play-icon" width={22} height={24} {...ICON_CONTAIN} aria-hidden />
        ) : (
            <PlayIcon className="mpc-play-icon" width={30} height={30} {...ICON_CONTAIN} aria-hidden />
        )}
    </button>
);
