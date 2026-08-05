import React from 'react';
import settingsTrack254 from '@icons/weather-season/track-254.svg';
import settingsMoonStars from '@icons/weather-season/moon-stars.svg';
import settingsSunHorizon from '@icons/weather-season/sun-horizon.svg';
import settingsWheelchairAccessible from '@icons/weather-season/wheelchair-accessible.svg';
import eventCalendarIcon from '@icons/settings/event_calendar_icon.svg';
import cameraHeightLowIcon from '@icons/settings/camera_height_low.svg';
import cameraHeightHighIcon from '@icons/settings/camera_height_high.svg';
import fontSizeSmallIcon from '@icons/settings/font_size_small.svg';
import fontSizeBigIcon from '@icons/settings/font_size_big.svg';
import menuBarsIcon from '@icons/settings/menu_bars.svg';
import gearIconRaw from '@icons/settings/gear_icon.svg?raw';
import themeMoonIconRaw from '@icons/settings/theme_moon.svg?raw';
import themeSunIconRaw from '@icons/settings/theme_sun.svg?raw';
import globeLanguageIconRaw from '@icons/settings/globe_language.svg?raw';
import caretDownIconRaw from '@icons/settings/caret_down.svg?raw';
import caretUpIconRaw from '@icons/settings/caret_up.svg?raw';
import volumeMuteIconRaw from '@icons/settings/volume_mute.svg?raw';
import volumeOnIconRaw from '@icons/settings/volume_on.svg?raw';
import exportGlyphIconRaw from '@icons/settings/export_glyph.svg?raw';

export interface SettingsEndIconSpec {
    src: string;
    width: number;
    height: number;
}

type SettingsSvgFromRawProps = {
    raw: string;
    width?: number | string;
    height?: number | string;
} & React.HTMLAttributes<HTMLSpanElement>;

function SettingsSvgFromRaw({ raw, className, width, height, style, ...rest }: SettingsSvgFromRawProps) {
    let svg = raw;
    if (width != null) svg = svg.replace(/\swidth="[^"]*"/, ` width="${width}"`);
    if (height != null) svg = svg.replace(/\sheight="[^"]*"/, ` height="${height}"`);
    if (/style="/.test(svg)) {
        svg = svg.replace(/<svg([^>]*?)style="/, '<svg$1style="color:inherit;');
    } else {
        svg = svg.replace('<svg ', '<svg style="color:inherit" ');
    }

    return (
        <span
            className={className ? `cu-settings-fa-icon ${className}` : 'cu-settings-fa-icon'}
            aria-hidden
            style={{ display: 'inline-flex', lineHeight: 0, ...style }}
            {...rest}
            dangerouslySetInnerHTML={{ __html: svg }}
        />
    );
}

/** Centralized settings image assets used by settings-related panels. */
export const SettingsIconAssets = {
    track254: settingsTrack254,
    moonStars: settingsMoonStars,
    sunHorizon: settingsSunHorizon,
    wheelchairAccessible: settingsWheelchairAccessible,
    eventCalendar: eventCalendarIcon,
} as const;

/** Shared slider endpoint icon specs used across settings and quick-settings panels. */
export const SettingsSliderEndIcons = {
    worldTimeStart: { src: settingsSunHorizon, width: 24, height: 24 },
    worldTimeEnd: { src: settingsMoonStars, width: 24, height: 24 },
    cameraHeightStart: { src: cameraHeightLowIcon, width: 24, height: 24 },
    cameraHeightEnd: { src: cameraHeightHighIcon, width: 24, height: 24 },
} as const satisfies Record<string, SettingsEndIconSpec>;

/** Quick settings event selector — calendar with checkmark (Figma ~18×20) */
export function SettingsEventCalendarIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg
            className="cu-event-dropdown-icon"
            width={18}
            height={20}
            viewBox="0 0 18 20"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden
            {...props}
        >
            <path
                d="M16.5 1.5H14.25V0.75C14.25 0.551088 14.171 0.360322 14.0303 0.21967C13.8897 0.0790176 13.6989 0 13.5 0C13.3011 0 13.1103 0.0790176 12.9697 0.21967C12.829 0.360322 12.75 0.551088 12.75 0.75V1.5H5.25V0.75C5.25 0.551088 5.17098 0.360322 5.03033 0.21967C4.88968 0.0790176 4.69891 0 4.5 0C4.30109 0 4.11032 0.0790176 3.96967 0.21967C3.82902 0.360322 3.75 0.551088 3.75 0.75V1.5H1.5C1.10218 1.5 0.720644 1.65804 0.43934 1.93934C0.158035 2.22064 0 2.60218 0 3V18C0 18.3978 0.158035 18.7794 0.43934 19.0607C0.720644 19.342 1.10218 19.5 1.5 19.5H16.5C16.8978 19.5 17.2794 19.342 17.5607 19.0607C17.842 18.7794 18 18.3978 18 18V3C18 2.60218 17.842 2.22064 17.5607 1.93934C17.2794 1.65804 16.8978 1.5 16.5 1.5ZM12.9056 11.0306L8.40563 15.5306C8.33597 15.6004 8.25325 15.6557 8.1622 15.6934C8.07116 15.7312 7.97356 15.7506 7.875 15.7506C7.77644 15.7506 7.67884 15.7312 7.58779 15.6934C7.49675 15.6557 7.41403 15.6004 7.34437 15.5306L5.09437 13.2806C4.95364 13.1399 4.87458 12.949 4.87458 12.75C4.87458 12.551 4.95364 12.3601 5.09437 12.2194C5.23511 12.0786 5.42598 11.9996 5.625 11.9996C5.82402 11.9996 6.01489 12.0786 6.15563 12.2194L7.875 13.9397L11.8444 9.96937C11.9141 9.89969 11.9968 9.84442 12.0878 9.8067C12.1789 9.76899 12.2765 9.74958 12.375 9.74958C12.4735 9.74958 12.5711 9.76899 12.6622 9.8067C12.7532 9.84442 12.8359 9.89969 12.9056 9.96937C12.9753 10.0391 13.0306 10.1218 13.0683 10.2128C13.106 10.3039 13.1254 10.4015 13.1254 10.5C13.1254 10.5985 13.106 10.6961 13.0683 10.7872C13.0306 10.8782 12.9753 10.9609 12.9056 11.0306ZM1.5 6V3H3.75V3.75C3.75 3.94891 3.82902 4.13968 3.96967 4.28033C4.11032 4.42098 4.30109 4.5 4.5 4.5C4.69891 4.5 4.88968 4.42098 5.03033 4.28033C5.17098 4.13968 5.25 3.94891 5.25 3.75V3H12.75V3.75C12.75 3.94891 12.829 4.13968 12.9697 4.28033C13.1103 4.42098 13.3011 4.5 13.5 4.5C13.6989 4.5 13.8897 4.42098 14.0303 4.28033C14.171 4.13968 14.25 3.94891 14.25 3.75V3H16.5V6H1.5Z"
                fill="currentColor"
            />
        </svg>
    );
}

export function SettingsGlobeIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return <SettingsSvgFromRaw raw={globeLanguageIconRaw} className={className} width={24} height={24} {...rest} />;
}

export function SettingsLangCaretIcon({ open, ...rest }: { open: boolean } & React.HTMLAttributes<HTMLSpanElement>) {
    return (
        <SettingsSvgFromRaw
            raw={open ? caretUpIconRaw : caretDownIconRaw}
            className={`cu-lang-dropdown-caret${open ? ' cu-lang-dropdown-caret--open' : ''}`}
            width={24}
            height={16}
            {...rest}
        />
    );
}

export function SettingsThemeMoonIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return <SettingsSvgFromRaw raw={themeMoonIconRaw} className={className} width={20} height={20} {...rest} />;
}

export function SettingsThemeCloudSunIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return <SettingsSvgFromRaw raw={themeSunIconRaw} className={className} width={20} height={20} {...rest} />;
}

export function SettingsSpeakerLowIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return <SettingsSvgFromRaw raw={volumeMuteIconRaw} className={className} width={24} height={24} {...rest} />;
}

export function SettingsSpeakerHighIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return <SettingsSvgFromRaw raw={volumeOnIconRaw} className={className} width={24} height={24} {...rest} />;
}

export function SettingsFontSizeSmallIcon(props: React.ImgHTMLAttributes<HTMLImageElement>) {
    const { className, ...rest } = props;
    return (
        <img
            src={fontSizeSmallIcon}
            alt=""
            className={className ? `cu-settings-font-size-icon ${className}` : 'cu-settings-font-size-icon'}
            width={24}
            height={24}
            {...rest}
        />
    );
}

export function SettingsFontSizeBigIcon(props: React.ImgHTMLAttributes<HTMLImageElement>) {
    const { className, ...rest } = props;
    return (
        <img
            src={fontSizeBigIcon}
            alt=""
            className={className ? `cu-settings-font-size-icon ${className}` : 'cu-settings-font-size-icon'}
            width={24}
            height={24}
            {...rest}
        />
    );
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
    const { className, ...rest } = props;
    return <SettingsSvgFromRaw raw={gearIconRaw} className={className} width={24} height={24} {...rest} />;
}

export function SettingsSectionCubeIcon(props: React.SVGProps<SVGSVGElement>) {
    return (
        <svg width={24} height={24} viewBox="0 0 24 24" fill="none" aria-hidden {...props}>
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

export function SettingsMenuListIcon(props: React.ImgHTMLAttributes<HTMLImageElement>) {
    const { className, ...rest } = props;
    return (
        <img
            src={menuBarsIcon}
            alt=""
            className={className ? `cu-hamburger-icon ${className}` : 'cu-hamburger-icon'}
            {...rest}
        />
    );
}

export function SettingsAboutChevronIcon({ expanded, ...rest }: { expanded: boolean } & React.HTMLAttributes<HTMLSpanElement>) {
    return (
        <SettingsSvgFromRaw
            raw={caretDownIconRaw}
            className={`cu-settings-about-caret${expanded ? ' cu-settings-about-caret--open' : ''}`}
            width={20}
            height={20}
            {...rest}
        />
    );
}

/** Export share modal title — purple glyph, no background (footer CTA uses lemon `export_icon.svg`). */
export function ExportShareTitleIcon(props: React.HTMLAttributes<HTMLSpanElement>) {
    const { className, ...rest } = props;
    return (
        <SettingsSvgFromRaw
            raw={exportGlyphIconRaw}
            className={className ? `cu-export-share-title-icon ${className}` : 'cu-export-share-title-icon'}
            width={20}
            height={20}
            {...rest}
        />
    );
}
