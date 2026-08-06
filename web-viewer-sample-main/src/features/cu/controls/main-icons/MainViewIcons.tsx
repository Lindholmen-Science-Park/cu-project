import React from 'react';
import { CuSvgFromRaw, SETTINGS_ICON_CONTAINER_PX } from '../settings-icons/SettingsIcons';
import logoIconRaw from '@icons/main/logo.svg?raw';
import navigationIconRaw from '@icons/main/navigation.svg?raw';
import handPointingIconRaw from '@icons/main/hand_pointing.svg?raw';
import playIconRaw from '@icons/main/play.svg?raw';
import overviewIconRaw from '@icons/main/overview.svg?raw';
import quickSettingsIconRaw from '@icons/main/quick_settings.svg?raw';
import narrationOnIconRaw from '@icons/main/narration_on.svg?raw';
import narrationOffIconRaw from '@icons/main/narration_off.svg?raw';
import searchIconRaw from '@icons/main/search.svg?raw';
import microphoneIconRaw from '@icons/main/microphone.svg?raw';

/** Figma main/onboarding glyphs use a 24×24 artboard. */
export const MAIN_VIEW_ICON_CONTAINER_PX = SETTINGS_ICON_CONTAINER_PX;

type MainViewIconProps = {
    width?: number | string;
    height?: number | string;
} & React.HTMLAttributes<HTMLSpanElement>;

function mainViewIcon(
    raw: string,
    defaultClassName: string,
    { className, width = MAIN_VIEW_ICON_CONTAINER_PX, height = MAIN_VIEW_ICON_CONTAINER_PX, ...rest }: MainViewIconProps,
) {
    return (
        <CuSvgFromRaw
            raw={raw}
            className={className ? `${defaultClassName} ${className}` : defaultClassName}
            width={width}
            height={height}
            {...rest}
        />
    );
}

/** Onboarding CTA — stylized AccessCity "A" logo. */
export function MainViewLogoIcon(props: MainViewIconProps) {
    return mainViewIcon(logoIconRaw, 'cu-main-view-logo-icon', props);
}

/** Saga welcome — "How do I navigate?" */
export function MainViewNavigationIcon(props: MainViewIconProps) {
    return mainViewIcon(navigationIconRaw, 'cu-main-view-navigation-icon', props);
}

/** Saga welcome — "Take welcome tour". */
export function MainViewHandPointingIcon(props: MainViewIconProps) {
    return mainViewIcon(handPointingIconRaw, 'cu-main-view-hand-pointing-icon', props);
}

/** Floating chrome — overview / bird-eye view toggle. */
export function MainViewOverviewIcon(props: MainViewIconProps) {
    return mainViewIcon(overviewIconRaw, 'cu-main-view-overview-icon', props);
}

/** Floating chrome — quick settings (people panel) button. */
export function MainViewQuickSettingsIcon(props: MainViewIconProps) {
    return mainViewIcon(quickSettingsIconRaw, 'cu-main-view-quick-settings-icon', props);
}

/** Play glyph from Figma intro set (reserved for future chrome use). */
export function MainViewPlayIcon(props: MainViewIconProps) {
    return mainViewIcon(playIconRaw, 'cu-main-view-play-icon', props);
}

/** NPC / chat TTS — idle listen state. */
export function MainViewNarrationOffIcon(props: MainViewIconProps) {
    return mainViewIcon(narrationOffIconRaw, 'cu-main-view-narration-off-icon', props);
}

/** NPC / chat TTS — active playback state. */
export function MainViewNarrationOnIcon(props: MainViewIconProps) {
    return mainViewIcon(narrationOnIconRaw, 'cu-main-view-narration-on-icon', props);
}

/** Controls menu search dock — magnifying glass (left of filter input). */
export function MainViewSearchIcon(props: MainViewIconProps) {
    return mainViewIcon(searchIconRaw, 'cu-main-view-search-icon', props);
}

/** Voice input — microphone (search dock + avatar chat). */
export function MainViewMicrophoneIcon(props: MainViewIconProps) {
    return mainViewIcon(microphoneIconRaw, 'cu-main-view-microphone-icon', props);
}
