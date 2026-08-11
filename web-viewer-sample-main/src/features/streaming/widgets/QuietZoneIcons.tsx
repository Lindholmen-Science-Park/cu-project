import React from 'react';
import {
    ClockIcon,
    DistanceIcon,
    QuietAreaIcon,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

type QuietZoneIconProps = FigmaIconProps;

const ICON_CONTAIN: Pick<FigmaIconProps, 'fit'> = { fit: 'contain' };

/** List card — quiet area glyph (medium-purple circle, off-white icon). */
export function QuietZoneCardIcon(props: QuietZoneIconProps) {
    return (
        <QuietAreaIcon
            className="cu-quiet-card__glyph-icon"
            width={32}
            height={32}
            {...ICON_CONTAIN}
            {...props}
        />
    );
}

export function QuietZoneMetaDistanceIcon(props: QuietZoneIconProps) {
    return (
        <DistanceIcon className="cu-quiet-card__meta-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}

export function QuietZoneMetaClockIcon(props: QuietZoneIconProps) {
    return (
        <ClockIcon className="cu-quiet-card__meta-icon" width={16} height={16} {...ICON_CONTAIN} {...props} />
    );
}
