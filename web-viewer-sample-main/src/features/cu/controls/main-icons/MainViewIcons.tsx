import React from 'react';
import {
    HandPointingIcon,
    LogoIcon,
    MicrophoneIcon,
    NarrationOffIcon,
    NarrationOnIcon,
    NavigationIntroIcon,
    OverviewIcon,
    QuickSettingsIcon,
    SearchIcon,
    FIGMA_ICON_CONTAINER_PX,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

/** Figma main/onboarding glyphs use a 24×24 artboard. */
export const MAIN_VIEW_ICON_CONTAINER_PX = FIGMA_ICON_CONTAINER_PX;

type MainViewIconProps = FigmaIconProps;

/** Onboarding CTA — stylized AccessCity "A" logo. */
export function MainViewLogoIcon(props: MainViewIconProps) {
    return <LogoIcon className="cu-main-view-logo-icon" {...props} />;
}

/** Saga welcome — "How do I navigate?" */
export function MainViewNavigationIcon(props: MainViewIconProps) {
    return <NavigationIntroIcon className="cu-main-view-navigation-icon" {...props} />;
}

/** Saga welcome — "Take welcome tour". */
export function MainViewHandPointingIcon(props: MainViewIconProps) {
    return <HandPointingIcon className="cu-main-view-hand-pointing-icon" {...props} />;
}

/** Floating chrome — overview / bird-eye view toggle. */
export function MainViewOverviewIcon(props: MainViewIconProps) {
    return <OverviewIcon className="cu-main-view-overview-icon" {...props} />;
}

/** Floating chrome — quick settings (people panel) button. */
export function MainViewQuickSettingsIcon(props: MainViewIconProps) {
    return <QuickSettingsIcon className="cu-main-view-quick-settings-icon" {...props} />;
}

/** NPC / chat TTS — idle listen state. */
export function MainViewNarrationOffIcon(props: MainViewIconProps) {
    return <NarrationOffIcon className="cu-main-view-narration-off-icon" {...props} />;
}

/** NPC / chat TTS — active playback state. */
export function MainViewNarrationOnIcon(props: MainViewIconProps) {
    return <NarrationOnIcon className="cu-main-view-narration-on-icon" {...props} />;
}

/** Controls menu search dock — magnifying glass (left of filter input). */
export function MainViewSearchIcon(props: MainViewIconProps) {
    return <SearchIcon className="cu-main-view-search-icon" {...props} />;
}

/** Voice input — microphone (search dock + avatar chat). */
export function MainViewMicrophoneIcon(props: MainViewIconProps) {
    return <MicrophoneIcon className="cu-main-view-microphone-icon" {...props} />;
}
