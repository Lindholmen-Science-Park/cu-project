import {
    VideoBookMenuChaptersIcon,
    VideoBookMenuPlayerIcon,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

type VideoBookChipIconProps = FigmaIconProps;

const ICON_CONTAIN: Pick<FigmaIconProps, 'fit'> = { fit: 'contain' };

/** Floating chip — chapters / video book menu (Figma 24×24). */
export function VideoBookFloatingChipIcon(props: VideoBookChipIconProps) {
    return (
        <VideoBookMenuChaptersIcon
            className="vbook-floating-videobook-icon"
            width={24}
            height={24}
            {...ICON_CONTAIN}
            {...props}
        />
    );
}

/** Floating chip — back to player (film frame + play, Figma 24×24). */
export function VideoBookFloatingBackToVideoIcon(props: VideoBookChipIconProps) {
    return (
        <VideoBookMenuPlayerIcon
            className="vbook-floating-videobook-icon vbook-floating-videobook-icon--player"
            width={24}
            height={24}
            {...ICON_CONTAIN}
            {...props}
        />
    );
}
