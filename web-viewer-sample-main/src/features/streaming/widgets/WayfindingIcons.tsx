import React from 'react';
import {
    ArrowTurnLeftIcon,
    ArrowTurnRightIcon,
    DestinationIcon,
    DistanceIcon,
    DurationIcon,
    PauseIcon,
    PlayIcon,
    WayfindingManeuverIcon as FigmaWayfindingManeuverIcon,
    FIGMA_ICON_CONTAINER_PX,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

/** Figma wayfinding card glyphs — 24×24 artboard. */
export const WAYFINDING_ICON_CONTAINER_PX = FIGMA_ICON_CONTAINER_PX;

type WayfindingIconProps = FigmaIconProps;

function withWayfindingClass(base: string, className?: string) {
    return className ? `${base} ${className}` : base;
}

/** Route header — checkered flag (shared with directions panel). */
export function WayfindingDestinationIcon({ className, ...props }: WayfindingIconProps) {
    return (
        <DestinationIcon
            className={withWayfindingClass('wayfinding-icon wayfinding-icon--destination', className)}
            {...props}
        />
    );
}

/** Time remaining row. */
export function WayfindingDurationIcon({ className, ...props }: WayfindingIconProps) {
    return <DurationIcon className={withWayfindingClass('wayfinding-icon wayfinding-icon--duration', className)} {...props} />;
}

/** Distance remaining row. */
export function WayfindingDistanceIcon({ className, ...props }: WayfindingIconProps) {
    return <DistanceIcon className={withWayfindingClass('wayfinding-icon wayfinding-icon--distance', className)} {...props} />;
}

export function WayfindingTurnLeftIcon({ className, ...props }: WayfindingIconProps) {
    return (
        <ArrowTurnLeftIcon className={withWayfindingClass('wayfinding-icon wayfinding-icon--turn-left', className)} {...props} />
    );
}

export function WayfindingTurnRightIcon({ className, ...props }: WayfindingIconProps) {
    return (
        <ArrowTurnRightIcon className={withWayfindingClass('wayfinding-icon wayfinding-icon--turn-right', className)} {...props} />
    );
}

/** Floating play/pause FAB during in-world navigation. */
export function WayfindingPlayIcon({ className, ...props }: WayfindingIconProps) {
    return <PlayIcon className={withWayfindingClass('wayfinding-icon wayfinding-icon--play', className)} {...props} />;
}

export function WayfindingPauseIcon({ className, ...props }: WayfindingIconProps) {
    return <PauseIcon className={withWayfindingClass('wayfinding-icon wayfinding-icon--pause', className)} {...props} />;
}

/** Turn-by-turn pill — left/right only; approach uses destination flag. */
export function WayfindingManeuverIcon({
    action,
    className,
    ...props
}: WayfindingIconProps & { action?: string | null }) {
    return (
        <FigmaWayfindingManeuverIcon
            action={action}
            className={withWayfindingClass('wayfinding-icon wayfinding-icon--maneuver', className)}
            {...props}
        />
    );
}
