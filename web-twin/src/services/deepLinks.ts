export const EXPERIENCE_MODES = ['map', 'venue', 'immersive', 'globe', 'audio'] as const;
export type ExperienceMode = (typeof EXPERIENCE_MODES)[number];

export type WebTwinDeepLink = {
  eventId: string | null;
  shareId: string | null;
  seat: string | null;
  mode: ExperienceMode;
  poiId: string | null;
  /**
   * Research probe: use GATE waypoint `z` and skip floor drape.
   * Default on. `?gateZ=0` restores drape.
   */
  gateZ: boolean;
  /**
   * GATE pose overlay + node map. Opt-in: `?gateDebug=1`.
   */
  gateDebug: boolean;
  /**
   * Opt-in research spawn. `?gateNode=455` (or any value other than `0`) starts on GATE FOAJÉ.
   * Default is CMS avatar/npc, else CU `PlayerSpawnPoint_01`.
   */
  gateNode: string | null;
};

function isExperienceMode(value: string | null): value is ExperienceMode {
  return (EXPERIENCE_MODES as readonly string[]).includes(value ?? '');
}

export function parseDeepLink(search: string = typeof window === 'undefined' ? '' : window.location.search): WebTwinDeepLink {
  const params = new URLSearchParams(search);
  const modeRaw = params.get('mode');
  const gateZRaw = (params.get('gateZ') ?? '').trim().toLowerCase();
  const gateDebugRaw = (params.get('gateDebug') ?? '').trim().toLowerCase();
  const gateNode = (params.get('gateNode') ?? '').trim();
  return {
    eventId: params.get('event'),
    shareId: params.get('share'),
    seat: params.get('seat'),
    mode: isExperienceMode(modeRaw) ? modeRaw : 'map',
    poiId: params.get('poi'),
    gateZ: gateZRaw !== '0' && gateZRaw !== 'false',
    gateDebug: gateDebugRaw === '1' || gateDebugRaw === 'true',
    gateNode: gateNode || null,
  };
}
