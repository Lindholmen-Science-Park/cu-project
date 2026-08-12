import React from 'react';
import {
    BoxUncheckedIcon,
    BinIcon,
    CaretDownIcon,
    CaretUpIcon,
    ChatIcon,
    CheckedBoxIcon,
    ClockIcon,
    CopyIcon,
    CrossIcon,
    CuSvgFromRaw,
    EventCalendarIcon,
    ExportIcon,
    FIGMA_CHECKED_BOX_ICON_CONTAINER_PX,
    FIGMA_FONT_SIZE_ICON_CONTAINER_PX,
    FIGMA_ICON_CONTAINER_PX,
    FontSizeBigIcon,
    FontSizeSmallIcon,
    GlobeLanguageIcon,
    MailIcon,
    MainMenuBarsIcon,
    MessengerFacebookIcon,
    MoonStarsIcon,
    MoonIcon,
    SettingsIcon,
    SunHorizonIcon,
    SunOverHorizonIcon,
    VolumeMuteIcon,
    VolumeOnIcon,
    WhatsappIcon,
    cameraHeightHighUrl,
    cameraHeightLowUrl,
    wheelchairMovingUrl,
    moonStarsUrl,
    sliderTrack254Url,
    sunOverHorizonUrl,
    eventCalendarUrl,
    type FigmaIconProps,
} from '@icons/FigmaIcons';
import type { ExportShareChannelId } from '../exportShareChannels';

/** @deprecated Use FIGMA_ICON_CONTAINER_PX from @icons/FigmaIcons. */
export const SETTINGS_ICON_CONTAINER_PX = FIGMA_ICON_CONTAINER_PX;
/** @deprecated Use FIGMA_ICON_CONTAINER_PX from @icons/FigmaIcons. */
export const EXPORT_ICON_CONTAINER_PX = FIGMA_ICON_CONTAINER_PX;
/** @deprecated Use FIGMA_ICON_CONTAINER_PX from @icons/FigmaIcons. */
export const EXPORT_BUTTON_ICON_CONTAINER_PX = FIGMA_ICON_CONTAINER_PX;
/** Expiry dropdown clock — full 24×24 Figma container. */
export const EXPORT_CLOCK_ICON_CONTAINER_PX = FIGMA_ICON_CONTAINER_PX;
/** @deprecated Use FIGMA_CHECKED_BOX_ICON_CONTAINER_PX from @icons/FigmaIcons. */
export const EXPORT_CHECKBOX_ICON_CONTAINER_PX = FIGMA_CHECKED_BOX_ICON_CONTAINER_PX;
/** @deprecated Use FIGMA_FONT_SIZE_ICON_CONTAINER_PX from @icons/FigmaIcons. */
export const SETTINGS_FONT_SIZE_ICON_CONTAINER_PX = FIGMA_FONT_SIZE_ICON_CONTAINER_PX;

export { CuSvgFromRaw };

export interface SettingsEndIconSpec {
    src: string;
    width: number;
    height: number;
}

/** Slider endpoint rendered via `CuSvgFromRaw` (`currentColor` — not `<img>`). */
export interface SettingsEndIconComponentSpec {
    kind: 'component';
    Icon: React.ComponentType<FigmaIconProps>;
    width: number;
    height: number;
}

export type SettingsSliderEndIcon = SettingsEndIconSpec | SettingsEndIconComponentSpec;

export function isSettingsEndIconComponent(
    icon: SettingsSliderEndIcon,
): icon is SettingsEndIconComponentSpec {
    return 'kind' in icon && icon.kind === 'component';
}

/** Centralized settings image assets used by settings-related panels. */
export const SettingsIconAssets = {
    track254: sliderTrack254Url,
    moonStars: moonStarsUrl,
    sunHorizon: sunOverHorizonUrl,
    wheelchairAccessible: wheelchairMovingUrl,
    eventCalendar: eventCalendarUrl,
} as const;

/** Shared slider endpoint icon specs used across settings and quick-settings panels. */
export const SettingsSliderEndIcons = {
    worldTimeStart: {
        kind: 'component',
        Icon: SunOverHorizonIcon,
        width: FIGMA_ICON_CONTAINER_PX,
        height: FIGMA_ICON_CONTAINER_PX,
    },
    worldTimeEnd: {
        kind: 'component',
        Icon: MoonStarsIcon,
        width: FIGMA_ICON_CONTAINER_PX,
        height: FIGMA_ICON_CONTAINER_PX,
    },
    cameraHeightStart: { src: cameraHeightLowUrl, width: FIGMA_ICON_CONTAINER_PX, height: FIGMA_ICON_CONTAINER_PX },
    cameraHeightEnd: { src: cameraHeightHighUrl, width: FIGMA_ICON_CONTAINER_PX, height: FIGMA_ICON_CONTAINER_PX },
} as const satisfies Record<string, SettingsSliderEndIcon>;

/** Quick settings event selector — calendar with checkmark (Figma ~18×20) */
export function SettingsEventCalendarIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <EventCalendarIcon
            className={className ? `cu-event-dropdown-icon ${className}` : 'cu-event-dropdown-icon'}
            {...rest}
        />
    );
}

export function SettingsGlobeIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    return <GlobeLanguageIcon {...props} />;
}

export function SettingsLangCaretIcon({ open, ...rest }: { open: boolean } & React.HTMLAttributes<HTMLSpanElement>) {
    const Icon = open ? CaretUpIcon : CaretDownIcon;
    return (
        <Icon
            className={`cu-lang-dropdown-caret${open ? ' cu-lang-dropdown-caret--open' : ''}`}
            width={24}
            height={16}
            {...rest}
        />
    );
}

export function SettingsThemeMoonIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    return <MoonIcon {...props} />;
}

export function SettingsThemeCloudSunIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    return <SunHorizonIcon {...props} />;
}

export function SettingsSpeakerLowIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    return <VolumeMuteIcon {...props} />;
}

export function SettingsSpeakerHighIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    return <VolumeOnIcon {...props} />;
}

export function SettingsFontSizeSmallIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    return <FontSizeSmallIcon {...props} />;
}

export function SettingsFontSizeBigIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    return <FontSizeBigIcon {...props} />;
}

/** Figma Tick (2).svg — track endpoint dots under Visual settings (text size) slider */
export function SettingsEnvTrackDotIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg
            className="cu-settings-env-track-dot"
            width={8}
            height={8}
            viewBox="0 0 8 8"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden
            {...props}
        >
            <circle cx="4" cy="4" r="4" fill="currentColor" />
        </svg>
    );
}

export function SettingsSectionGearIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    return <SettingsIcon {...props} />;
}

export function SettingsSectionCubeIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg width={FIGMA_ICON_CONTAINER_PX} height={FIGMA_ICON_CONTAINER_PX} viewBox="0 0 24 24" fill="none" aria-hidden {...props}>
            <path
                d="M12 3 19 7.5V16.5L12 21 5 16.5V7.5L12 3Z"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinejoin="round"
            />
            <path d="M12 3v9M12 12 19 7.5M12 12 5 7.5M12 12v9" stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" />
        </svg>
    );
}

export function SettingsMenuListIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <MainMenuBarsIcon
            className={className ? `cu-hamburger-icon ${className}` : 'cu-hamburger-icon'}
            {...rest}
        />
    );
}

export function SettingsAboutChevronIcon({ expanded, ...rest }: { expanded: boolean } & React.HTMLAttributes<HTMLSpanElement>) {
    return (
        <CaretDownIcon
            className={`cu-settings-about-caret${expanded ? ' cu-settings-about-caret--open' : ''}`}
            width={FIGMA_ICON_CONTAINER_PX}
            height={16}
            {...rest}
        />
    );
}

/** AI chat — delete history button (24×24 container). */
export function SettingsDeleteChatIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <BinIcon
            className={className ? `cu-settings-delete-chat-btn-icon ${className}` : 'cu-settings-delete-chat-btn-icon'}
            {...rest}
        />
    );
}

/** Export share modal title — purple glyph via parent CSS. Footer/bookmarks CTA uses `ExportCtaIcon`. */
export function ExportShareTitleIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <ExportIcon
            className={className ? `cu-export-share-title-icon ${className}` : 'cu-export-share-title-icon'}
            {...rest}
        />
    );
}

/** Lemon export glyph on purple CTA buttons (settings footer + bookmarks export). */
export function ExportCtaIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <ExportIcon
            className={className ? `cu-export-cta-icon ${className}` : 'cu-export-cta-icon'}
            width={FIGMA_ICON_CONTAINER_PX}
            height={FIGMA_ICON_CONTAINER_PX}
            {...rest}
        />
    );
}

/** Shared panel close — Figma cross glyph in circular chrome. */
export function PanelCloseIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <CrossIcon
            className={className ? `cu-panel-close-btn__icon ${className}` : 'cu-panel-close-btn__icon'}
            {...rest}
        />
    );
}

/** @deprecated Use CrossIcon from @icons/FigmaIcons. */
export { CrossIcon };

export function ExportShareUncheckedBoxIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <BoxUncheckedIcon
            className={className ? `cu-export-share-check-box ${className}` : 'cu-export-share-check-box'}
            {...rest}
        />
    );
}

export function ExportShareCheckedBoxIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <CheckedBoxIcon
            className={className ? `cu-export-share-check-box ${className}` : 'cu-export-share-check-box'}
            {...rest}
        />
    );
}

/** @deprecated Use CheckedBoxIcon from @icons/FigmaIcons. */
export { CheckedBoxIcon };

export function ExportShareClockIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <ClockIcon
            className={className ? `cu-export-expiry-dropdown__clock ${className}` : 'cu-export-expiry-dropdown__clock'}
            {...rest}
        />
    );
}

const EXPORT_SHARE_CHANNEL_ICONS: Record<ExportShareChannelId, React.ComponentType<React.HTMLAttributes<HTMLSpanElement>>> = {
    sms: ChatIcon,
    whatsapp: WhatsappIcon,
    email: MailIcon,
    messenger: MessengerFacebookIcon,
    copy: CopyIcon,
};

export function ExportShareChannelIcon({
    channelId,
    className,
}: {
    channelId: ExportShareChannelId;
    className?: string;
}) {
    const Icon = EXPORT_SHARE_CHANNEL_ICONS[channelId];
    return (
        <Icon
            className={className ? `cu-export-share-channel-btn__icon ${className}` : 'cu-export-share-channel-btn__icon'}
        />
    );
}
