import React from 'react';
import {
    KioskIcon,
    AccessibleToiletsIcon,
    ChangingTableIcon,
    EmergencyExitsIcon,
    FemaleToiletsIcon,
    LocationPinIcon,
    MaleToiletsIcon,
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
    venueMapSensoryDataUrl,
    type FigmaIconProps,
} from '@icons/FigmaIcons';

type VenueMapIconProps = FigmaIconProps;

/** Footer “Find on map” — same glyph as `location_pin.svg`. */
export function VenueMapFindOnMapIcon(props: VenueMapIconProps) {
    return <LocationPinIcon className="vm-panel-action-icon" {...props} />;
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
    venueMapSensoryDataUrl,
    venueMapDensityPersonLowUrl,
    venueMapDensityPersonHighUrl,
};
