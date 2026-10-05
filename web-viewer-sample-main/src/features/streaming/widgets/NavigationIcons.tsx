import React from 'react';
import {
    ArrowLeftIcon,
    DirectionsIcon,
    TeleportMeIcon,
    DestinationIcon,
    InverseIcon,
    LocationPinIcon,
    NavigationIcon,
    PersonWalkingIcon,
    WheelchairMovingIcon,
    FIGMA_ICON_CONTAINER_PX,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

/** Figma navigation panel glyphs — 24×24 artboard. */
export const NAVIGATION_ICON_CONTAINER_PX = FIGMA_ICON_CONTAINER_PX;

type NavigationIconProps = FigmaIconProps;

function withNavClass(base: string, className?: string) {
    return className ? `${base} ${className}` : base;
}

/** Directions panel toolbar — back (inherits button `color`). */
export function NavigationArrowLeftIcon({ className, ...props }: NavigationIconProps) {
    return <ArrowLeftIcon className={withNavClass('nav-icon nav-icon--arrow-left', className)} {...props} />;
}

/** Directions panel — By foot tab (also seat / search navmesh tabs). */
export function NavigationPersonWalkIcon({ className, ...props }: NavigationIconProps) {
    return <PersonWalkingIcon className={withNavClass('nav-icon nav-icon--person-walk', className)} {...props} />;
}

/** Directions panel — Wheelchair tab. */
export function NavigationWheelchairIcon({ className, ...props }: NavigationIconProps) {
    return <WheelchairMovingIcon className={withNavClass('nav-icon nav-icon--wheelchair', className)} {...props} />;
}

/** Route column — destination / checkered flag. */
export function NavigationDestinationIcon({ className, ...props }: NavigationIconProps) {
    return <DestinationIcon className={withNavClass('nav-icon nav-icon--destination', className)} {...props} />;
}

/** Swap start ↔ end. */
export function NavigationInverseIcon({ className, ...props }: NavigationIconProps) {
    return <InverseIcon className={withNavClass('nav-icon nav-icon--inverse', className)} {...props} />;
}

/** Route column — start / current position (shared glyph with bookmarks). */
export function NavigationLocationPinIcon({ className, ...props }: NavigationIconProps) {
    return <LocationPinIcon className={withNavClass('nav-icon nav-icon--location-pin', className)} {...props} />;
}

/** Start navigation CTA — lemon via parent CSS (`color: var(--Lemon)`). */
export function NavigationStartIcon({ className, ...props }: NavigationIconProps) {
    return <NavigationIcon className={withNavClass('nav-icon nav-icon--start', className)} {...props} />;
}

/** Shared 20×20 glyph for "Get directions" pill buttons (POI sheets, seat panel, etc.). */
export function GetDirectionsButtonIcon({
    className,
    width = 20,
    height = 20,
    ...rest
}: NavigationIconProps) {
    return (
        <DirectionsIcon
            className={withNavClass('cu-get-directions-btn__icon nav-icon nav-icon--get-directions', className)}
            width={width}
            height={height}
            {...rest}
        />
    );
}

/** Shared 20×20 glyph for the seat-panel “Teleport me” pill (same chrome as Get directions). */
export function TeleportMeButtonIcon({
    className,
    width = 20,
    height = 20,
    ...rest
}: NavigationIconProps) {
    return (
        <TeleportMeIcon
            className={withNavClass('cu-teleport-me-btn__icon nav-icon nav-icon--teleport-me', className)}
            width={width}
            height={height}
            fit="contain"
            {...rest}
        />
    );
}
