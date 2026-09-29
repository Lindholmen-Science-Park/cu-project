import React from 'react';
import {
    KioskIcon,
    AccessibleToiletsIcon,
    ChangingTableIcon,
    EmergencyExitsIcon,
    FemaleToiletsIcon,
    LocationPinIcon,
    MaleToiletsIcon,
    CrowdIcon,
    LayersIcon,
    LoudIcon,
    QuietAreaIcon,
    TicketIcon,
    UnisexToiletsIcon,
    venueMapDensityPersonHighUrl,
    venueMapDensityPersonLowUrl,
    venueMapPinAccessibleUrl,
    venueMapPinEmergencyExitUrl,
    venueMapPinKioskUrl,
    venueMapPinQuietUrl,
    venueMapPinTicketOfficeUrl,
    venueMapPinUnisexUrl,
    venueMapPinWomenUrl,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

type VenueMapIconProps = FigmaIconProps;

/** Footer “Find on map” — same glyph as `location_pin.svg`. */
export function VenueMapFindOnMapIcon(props: VenueMapIconProps) {
    return <LocationPinIcon className="vm-panel-action-icon" {...props} />;
}

/** Footer “Sensory data” — `layers.svg`, 24×24. */
export function VenueMapSensoryDataIcon(props: VenueMapIconProps) {
    return <LayersIcon className="vm-panel-action-icon" {...props} />;
}

/** Sensory sheet crowd density — `crowd.svg`, 32×32. */
export function VenueMapCrowdIcon(props: VenueMapIconProps) {
    return <CrowdIcon {...props} />;
}

/** Sensory sheet sound level — `loud.svg`, 32×32. */
export function VenueMapLoudIcon(props: VenueMapIconProps) {
    return <LoudIcon {...props} />;
}

export function VenueMapFilterUnisexIcon(props: VenueMapIconProps) {
    return <UnisexToiletsIcon {...props} />;
}

export function VenueMapFilterMaleIcon(props: VenueMapIconProps) {
    return <MaleToiletsIcon {...props} />;
}

export function VenueMapFilterFemaleIcon(props: VenueMapIconProps) {
    return <FemaleToiletsIcon {...props} />;
}

export function VenueMapFilterAccessibleIcon(props: VenueMapIconProps) {
    return <AccessibleToiletsIcon {...props} />;
}

export function VenueMapFilterChangingTableIcon(props: VenueMapIconProps) {
    return <ChangingTableIcon {...props} />;
}

export function VenueMapFilterQuietAreaIcon(props: VenueMapIconProps) {
    return <QuietAreaIcon {...props} />;
}

export function VenueMapFilterEmergencyExitIcon(props: VenueMapIconProps) {
    return <EmergencyExitsIcon {...props} />;
}

export function VenueMapFilterKioskIcon(props: VenueMapIconProps) {
    return <KioskIcon {...props} />;
}

export function VenueMapFilterTicketOfficeIcon(props: VenueMapIconProps) {
    return <TicketIcon {...props} />;
}

export {
    venueMapPinAccessibleUrl,
    venueMapPinEmergencyExitUrl,
    venueMapPinKioskUrl,
    venueMapPinTicketOfficeUrl,
    venueMapPinQuietUrl,
    venueMapPinUnisexUrl,
    venueMapPinWomenUrl,
    venueMapDensityPersonLowUrl,
    venueMapDensityPersonHighUrl,
};
