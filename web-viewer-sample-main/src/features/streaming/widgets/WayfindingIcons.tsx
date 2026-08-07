import React from 'react';
import { CuSvgFromRaw, SETTINGS_ICON_CONTAINER_PX } from '../../cu/controls/settings-icons/SettingsIcons';
import { NavigationDestinationIcon } from './NavigationIcons';
import durationIconRaw from '@icons/seat-route/duration.svg?raw';
import distanceIconRaw from '@icons/seat-route/distance.svg?raw';
import arrowTurnLeftIconRaw from '@icons/seat-route/arrow-turn-left.svg?raw';
import arrowTurnRightIconRaw from '@icons/seat-route/arrow-turn-right.svg?raw';
import playIconRaw from '@icons/seat-route/play.svg?raw';
import pauseIconRaw from '@icons/seat-route/pause.svg?raw';

/** Figma wayfinding card glyphs — 24×24 artboard. */
export const WAYFINDING_ICON_CONTAINER_PX = SETTINGS_ICON_CONTAINER_PX;

type WayfindingIconProps = {
    width?: number | string;
    height?: number | string;
} & React.HTMLAttributes<HTMLSpanElement>;

function wayfindingIcon(
    raw: string,
    defaultClassName: string,
    { className, width = WAYFINDING_ICON_CONTAINER_PX, height = WAYFINDING_ICON_CONTAINER_PX, ...rest }: WayfindingIconProps,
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

/** Route header — checkered flag (shared with directions panel). */
export function WayfindingDestinationIcon(props: WayfindingIconProps) {
    return (
        <NavigationDestinationIcon
            {...props}
            className={
                props.className
                    ? `wayfinding-icon wayfinding-icon--destination ${props.className}`
                    : 'wayfinding-icon wayfinding-icon--destination'
            }
        />
    );
}

/** Time remaining row. */
export function WayfindingDurationIcon(props: WayfindingIconProps) {
    return wayfindingIcon(durationIconRaw, 'wayfinding-icon wayfinding-icon--duration', props);
}

/** Distance remaining row. */
export function WayfindingDistanceIcon(props: WayfindingIconProps) {
    return wayfindingIcon(distanceIconRaw, 'wayfinding-icon wayfinding-icon--distance', props);
}

export function WayfindingTurnLeftIcon(props: WayfindingIconProps) {
    return wayfindingIcon(arrowTurnLeftIconRaw, 'wayfinding-icon wayfinding-icon--turn-left', props);
}

export function WayfindingTurnRightIcon(props: WayfindingIconProps) {
    return wayfindingIcon(arrowTurnRightIconRaw, 'wayfinding-icon wayfinding-icon--turn-right', props);
}

/** Floating play/pause FAB during in-world navigation. */
export function WayfindingPlayIcon(props: WayfindingIconProps) {
    return wayfindingIcon(playIconRaw, 'wayfinding-icon wayfinding-icon--play', props);
}

export function WayfindingPauseIcon(props: WayfindingIconProps) {
    return wayfindingIcon(pauseIconRaw, 'wayfinding-icon wayfinding-icon--pause', props);
}

/** Turn-by-turn pill — left/right only; approach uses destination flag. */
export function WayfindingManeuverIcon({
    action,
    ...props
}: WayfindingIconProps & { action?: string | null }) {
    if (action === 'turn_left') {
        return <WayfindingTurnLeftIcon {...props} />;
    }
    if (action === 'turn_right') {
        return <WayfindingTurnRightIcon {...props} />;
    }
    return <WayfindingDestinationIcon {...props} />;
}
