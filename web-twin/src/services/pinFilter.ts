import type { CmsPin, ToiletFlags } from './cmsRows';

export const TOILET_FILTER_KEYS = ['unisex', 'men', 'accessible', 'women', 'baby'] as const;
export type ToiletFilterKey = (typeof TOILET_FILTER_KEYS)[number];

export type PinFilterState = {
  toilets: boolean;
  toiletTypes: ToiletFilterKey[];
  quietAreas: boolean;
  emergencyExits: boolean;
  kiosks: boolean;
  ticketOffice: boolean;
  elevators: boolean;
  video360: boolean;
  videobook: boolean;
  spatialSound: boolean;
};

export const EMPTY_PIN_FILTER: PinFilterState = {
  toilets: false,
  toiletTypes: [],
  quietAreas: false,
  emergencyExits: false,
  kiosks: false,
  ticketOffice: false,
  elevators: false,
  video360: false,
  videobook: false,
  spatialSound: false,
};

/** Initial filter — every category and toilet subtype checked. Uncheck to hide; none checked → nothing. */
export const DEFAULT_PIN_FILTER: PinFilterState = {
  toilets: true,
  toiletTypes: [...TOILET_FILTER_KEYS],
  quietAreas: true,
  emergencyExits: true,
  kiosks: true,
  ticketOffice: true,
  elevators: true,
  video360: true,
  videobook: true,
  spatialSound: true,
};

export function toiletMatchesFilter(flags: ToiletFlags | null, key: ToiletFilterKey): boolean {
  if (!flags) return false;
  switch (key) {
    case 'men':
      return flags.forMen && !flags.forWomen && !flags.isUnisex;
    case 'women':
      return flags.forWomen && !flags.forMen && !flags.isUnisex;
    case 'unisex':
      return flags.isUnisex;
    case 'accessible':
      return flags.isAccessible;
    case 'baby':
      return flags.hasChangingTable;
    default:
      return false;
  }
}

/** Checked categories are a union. Nothing checked → hide all pins. */
export function pinMatchesFilter(pin: CmsPin, filter: PinFilterState): boolean {
  if (pin.kind === 'quietArea' && filter.quietAreas) return true;
  if (pin.kind === 'ticketOffice' && filter.ticketOffice) return true;
  if (pin.kind === 'elevator' && filter.elevators) return true;
  if (pin.kind === 'video360' && filter.video360) return true;
  if (pin.kind === 'videobook' && filter.videobook) return true;
  if (pin.kind === 'spatialSound' && filter.spatialSound) return true;
  if (pin.kind === 'emergencyExit' && filter.emergencyExits) return true;
  if (pin.kind === 'kiosk' && filter.kiosks) return true;

  if (pin.kind === 'toilet') {
    if (!filter.toilets && filter.toiletTypes.length === 0) return false;
    const narrowed =
      filter.toiletTypes.length > 0 && filter.toiletTypes.length < TOILET_FILTER_KEYS.length;
    if (narrowed) {
      return filter.toiletTypes.some((key) => toiletMatchesFilter(pin.toiletFlags, key));
    }
    return filter.toilets || filter.toiletTypes.length > 0;
  }

  return false;
}

export function filterPins(pins: CmsPin[], filter: PinFilterState): CmsPin[] {
  return pins.filter((pin) => pinMatchesFilter(pin, filter));
}
