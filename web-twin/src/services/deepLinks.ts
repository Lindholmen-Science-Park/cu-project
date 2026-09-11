export const EXPERIENCE_MODES = ['map', 'venue', 'immersive', 'globe', 'audio'] as const;
export type ExperienceMode = (typeof EXPERIENCE_MODES)[number];

export type WebTwinDeepLink = {
  eventId: string | null;
  shareId: string | null;
  seat: string | null;
  mode: ExperienceMode;
  poiId: string | null;
};

function isExperienceMode(value: string | null): value is ExperienceMode {
  return (EXPERIENCE_MODES as readonly string[]).includes(value ?? '');
}

export function parseDeepLink(search: string = typeof window === 'undefined' ? '' : window.location.search): WebTwinDeepLink {
  const params = new URLSearchParams(search);
  const modeRaw = params.get('mode');
  return {
    eventId: params.get('event'),
    shareId: params.get('share'),
    seat: params.get('seat'),
    mode: isExperienceMode(modeRaw) ? modeRaw : 'map',
    poiId: params.get('poi'),
  };
}
