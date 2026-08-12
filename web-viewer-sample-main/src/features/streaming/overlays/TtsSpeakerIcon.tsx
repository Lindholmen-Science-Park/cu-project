import React from 'react';
import {
    MainViewNarrationOffIcon,
    MainViewNarrationOnIcon,
} from '../../cu/controls/main-icons/MainViewIcons';

/**
 * Shared TTS / "Listen" glyph for NPC bubbles, interaction boxes, and avatar chat.
 * Uses Figma `narration_off` (idle) and `narration_on` (playing) from `icons/main/`.
 * Rendered with `currentColor` so the host button controls colour via its CSS.
 *
 * NOTE: distinct from volume mute/unmute in media-player and app-settings.
 */
export type TtsSpeakerIconProps = {
    className?: string;
    /** Visual size in CSS pixels — defaults to 24 (Figma narration glyph in 30×30 button). */
    size?: number;
    /** When true, shows the active narration glyph. */
    playing?: boolean;
};

const TtsSpeakerIcon: React.FC<TtsSpeakerIconProps> = ({ className, size = 24, playing = false }) => {
    const Icon = playing ? MainViewNarrationOnIcon : MainViewNarrationOffIcon;
    return (
        <Icon
            className={className}
            width={size}
            height={size}
            style={{ color: 'inherit' }}
        />
    );
};

export default TtsSpeakerIcon;
