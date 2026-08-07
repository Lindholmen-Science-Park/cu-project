import React from 'react';
import {
    isSettingsEndIconComponent,
    type SettingsSliderEndIcon,
} from './settings-icons/SettingsIcons';

interface RangeTrackWithIconsProps {
    railClassName: string;
    startIconClassName: string;
    endIconClassName: string;
    trackWrapClassName: string;
    trackClassName: string;
    trackSrc: string;
    startIcon: SettingsSliderEndIcon;
    endIcon: SettingsSliderEndIcon;
    trackWidth?: number;
    trackHeight?: number;
    /** When set, wraps the track + this node in a column (tick labels use full track width). */
    belowTrack?: React.ReactNode;
    trackColumnClassName?: string;
    children: React.ReactNode;
}

function renderSliderEndIcon(icon: SettingsSliderEndIcon, className: string) {
    if (isSettingsEndIconComponent(icon)) {
        const { Icon, width, height } = icon;
        return <Icon className={className} width={width} height={height} aria-hidden />;
    }
    return (
        <img
            className={className}
            src={icon.src}
            alt=""
            width={icon.width}
            height={icon.height}
            draggable={false}
            aria-hidden
        />
    );
}

const RangeTrackWithIcons: React.FC<RangeTrackWithIconsProps> = ({
    railClassName,
    startIconClassName,
    endIconClassName,
    trackWrapClassName,
    trackClassName,
    trackSrc,
    startIcon,
    endIcon,
    trackWidth = 230,
    trackHeight = 6,
    belowTrack,
    trackColumnClassName,
    children,
}) => {
    const trackBody = (
        <div className={trackWrapClassName}>
            <img
                className={trackClassName}
                src={trackSrc}
                alt=""
                width={trackWidth}
                height={trackHeight}
                draggable={false}
                aria-hidden
            />
            {children}
        </div>
    );

    const middle =
        belowTrack != null ? (
            <div className={trackColumnClassName}>
                {trackBody}
                {belowTrack}
            </div>
        ) : (
            trackBody
        );

    return (
        <div className={railClassName}>
            {renderSliderEndIcon(startIcon, startIconClassName)}
            {middle}
            {renderSliderEndIcon(endIcon, endIconClassName)}
        </div>
    );
};

export default RangeTrackWithIcons;
