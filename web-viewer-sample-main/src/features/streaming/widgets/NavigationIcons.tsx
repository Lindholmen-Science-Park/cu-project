import React from 'react';
import { CuSvgFromRaw, SETTINGS_ICON_CONTAINER_PX } from '../../cu/controls/settings-icons/SettingsIcons';
import personWalkIconRaw from '@icons/navigation/person-walk.svg?raw';
import wheelchairIconRaw from '@icons/navigation/wheelchair.svg?raw';
import destinationIconRaw from '@icons/navigation/flag-pennant.svg?raw';
import inverseIconRaw from '@icons/navigation/swap-vert.svg?raw';
import getDirectionsIconRaw from '@icons/navigation/directions.svg?raw';
import navigationStartIconRaw from '@icons/navigation/navigation.svg?raw';
import locationPinIconRaw from '@icons/bookmarks/location_pin.svg?raw';

/** Figma navigation panel glyphs — 24×24 artboard (`SETTINGS_ICON_CONTAINER_PX`). */
export const NAVIGATION_ICON_CONTAINER_PX = SETTINGS_ICON_CONTAINER_PX;

type NavigationIconProps = {
    width?: number | string;
    height?: number | string;
    fit?: 'fill' | 'contain';
} & React.HTMLAttributes<HTMLSpanElement>;

function navigationIcon(
    raw: string,
    defaultClassName: string,
    { className, width = NAVIGATION_ICON_CONTAINER_PX, height = NAVIGATION_ICON_CONTAINER_PX, fit, ...rest }: NavigationIconProps,
) {
    return (
        <CuSvgFromRaw
            raw={raw}
            className={className ? `${defaultClassName} ${className}` : defaultClassName}
            width={width}
            height={height}
            fit={fit}
            {...rest}
        />
    );
}

/** Directions panel — By foot tab (also seat / search navmesh tabs). */
export function NavigationPersonWalkIcon(props: NavigationIconProps) {
    return navigationIcon(personWalkIconRaw, 'nav-icon nav-icon--person-walk', props);
}

/** Directions panel — Wheelchair tab. */
export function NavigationWheelchairIcon(props: NavigationIconProps) {
    return navigationIcon(wheelchairIconRaw, 'nav-icon nav-icon--wheelchair', props);
}

/** Route column — destination / checkered flag. */
export function NavigationDestinationIcon(props: NavigationIconProps) {
    return navigationIcon(destinationIconRaw, 'nav-icon nav-icon--destination', props);
}

/** Swap start ↔ end. */
export function NavigationInverseIcon(props: NavigationIconProps) {
    return navigationIcon(inverseIconRaw, 'nav-icon nav-icon--inverse', props);
}

/** Route column — start / current position (shared glyph with bookmarks). */
export function NavigationLocationPinIcon(props: NavigationIconProps) {
    return navigationIcon(locationPinIconRaw, 'nav-icon nav-icon--location-pin', props);
}

/** Start navigation CTA — lemon via parent CSS (`color: var(--Lemon)`). */
export function NavigationStartIcon(props: NavigationIconProps) {
    return navigationIcon(navigationStartIconRaw, 'nav-icon nav-icon--start', props);
}

/** Shared 20×20 glyph for "Get directions" pill buttons (POI sheets, seat panel, etc.). */
export function GetDirectionsButtonIcon({
    className,
    width = 20,
    height = 20,
    ...rest
}: NavigationIconProps) {
    return navigationIcon(
        getDirectionsIconRaw,
        'cu-get-directions-btn__icon nav-icon nav-icon--get-directions',
        { className, width, height, ...rest },
    );
}
