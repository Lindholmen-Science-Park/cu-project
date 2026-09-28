export const CCTV_EVENTS_URL = 'https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events';
export const FROLUNDA_CALENDAR_URL = 'https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/calendar';
export const VENUE_FORECAST_URL = 'https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/venue/forecast';

const WINDOW_MS = 90_000;
const CURRENT_OBJECT_MS = 45_000;

type EventRecord = {
  topic?: unknown;
  serial?: unknown;
  receivedAtMs?: unknown;
  payload?: unknown;
};

type EventsEnvelope = { events?: unknown };

export type CameraInsight = {
  serial: string;
  people: number;
  vehicles: number;
  bags: number;
  leq: number | null;
  minSpl: number | null;
  maxSpl: number | null;
  receivedAtMs: number;
  countSource: 'occupancy' | 'tracker';
};

export type CctvSnapshot = {
  cameras: CameraInsight[];
  receivedAtMs: number;
};

export type FrolundaGame = {
  id: string;
  competition: 'SHL' | 'CHL';
  startsAt: string;
  homeTeam: string;
  awayTeam: string;
  venue: string;
  status: string;
};

function record(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function finite(value: unknown): number | null {
  const parsed = typeof value === 'string' && value.trim() ? Number(value) : value;
  return typeof parsed === 'number' && Number.isFinite(parsed) ? parsed : null;
}

function serialFromEvent(event: EventRecord): string | null {
  if (typeof event.serial === 'string' && event.serial) return event.serial;
  if (typeof event.topic !== 'string') return null;
  const parts = event.topic.split('/');
  if (parts[0] === 'axis' && parts[1]) return parts[1];
  if (parts[0] === 'dataq' && parts[2]) return parts[2];
  return null;
}

function scenarioPriority(topic: string): number {
  if (topic.endsWith('ScenarioANY')) return 3;
  if (topic.endsWith('Scenario1')) return 2;
  return 1;
}

export function summarizeCctvEvents(input: unknown): CctvSnapshot {
  const envelope = record(input) as EventsEnvelope | null;
  const events = Array.isArray(envelope?.events) ? (envelope.events as EventRecord[]) : [];
  const receivedAtMs = events.reduce((latest, event) => Math.max(latest, finite(event.receivedAtMs) ?? 0), 0);
  const currentCutoff = receivedAtMs - CURRENT_OBJECT_MS;
  const cameras = new Map<string, CameraInsight>();
  const tracker = new Map<string, EventRecord>();
  const occupancy = new Map<string, { event: EventRecord; priority: number }>();
  const soundReceivedAt = new Map<string, number>();

  const ensureCamera = (serial: string, timestamp: number): CameraInsight => {
    const existing = cameras.get(serial);
    if (existing) {
      existing.receivedAtMs = Math.max(existing.receivedAtMs, timestamp);
      return existing;
    }
    const created: CameraInsight = {
      serial,
      people: 0,
      vehicles: 0,
      bags: 0,
      leq: null,
      minSpl: null,
      maxSpl: null,
      receivedAtMs: timestamp,
      countSource: 'tracker',
    };
    cameras.set(serial, created);
    return created;
  };

  for (const event of events) {
    if (typeof event.topic !== 'string') continue;
    const serial = serialFromEvent(event);
    const timestamp = finite(event.receivedAtMs) ?? 0;
    if (!serial) continue;
    const camera = ensureCamera(serial, timestamp);
    const payload = record(event.payload);
    if (!payload) continue;

    if (event.topic.startsWith('axis/') && event.topic.includes('/SoundPressureLevel/')) {
      const data = record(record(payload.message)?.data);
      if (data && timestamp >= (soundReceivedAt.get(serial) ?? 0)) {
        camera.leq = finite(data.LEQ);
        camera.minSpl = finite(data.MinSPL);
        camera.maxSpl = finite(data.MaxSPL);
        soundReceivedAt.set(serial, timestamp);
      }
      continue;
    }

    if (event.topic.startsWith('dataq/event/') && payload.scenarioType === 'OccupancyInArea') {
      const previous = occupancy.get(serial);
      const priority = scenarioPriority(event.topic);
      const previousTime = finite(previous?.event.receivedAtMs) ?? 0;
      if (!previous || priority > previous.priority || (priority === previous.priority && timestamp > previousTime)) {
        occupancy.set(serial, { event, priority });
      }
      continue;
    }

    if (event.topic.startsWith('dataq/tracker/') && typeof payload.id === 'string') {
      const key = `${serial}:${payload.id}`;
      const previous = tracker.get(key);
      if (!previous || timestamp > (finite(previous.receivedAtMs) ?? 0)) tracker.set(key, event);
    }
  }

  for (const event of tracker.values()) {
    const timestamp = finite(event.receivedAtMs) ?? 0;
    const payload = record(event.payload);
    const serial = serialFromEvent(event);
    if (!serial || !payload || timestamp < currentCutoff || payload.active === false) continue;
    const camera = ensureCamera(serial, timestamp);
    if (payload.class === 'Human') camera.people += 1;
    else if (payload.class === 'Car' || payload.class === 'Bike') camera.vehicles += 1;
    else if (payload.class === 'Bag') camera.bags += 1;
  }

  for (const [serial, selected] of occupancy) {
    const payload = record(selected.event.payload);
    if (!payload) continue;
    const camera = ensureCamera(serial, finite(selected.event.receivedAtMs) ?? 0);
    camera.people = finite(payload.human) ?? 0;
    camera.vehicles =
      (finite(payload.car) ?? 0) +
      (finite(payload.bike) ?? 0) +
      (finite(payload.bus) ?? 0) +
      (finite(payload.truck) ?? 0) +
      (finite(payload.otherVehicle) ?? 0);
    camera.countSource = 'occupancy';
  }

  return {
    receivedAtMs,
    cameras: [...cameras.values()]
      .filter((camera) => camera.receivedAtMs >= receivedAtMs - WINDOW_MS)
      .sort((a, b) => a.serial.localeCompare(b.serial)),
  };
}

export async function fetchCctvSnapshot(
  signal?: AbortSignal,
  ensureSerials: string[] = [],
): Promise<CctvSnapshot> {
  const since = Date.now() - WINDOW_MS;
  const response = await fetch(`${CCTV_EVENTS_URL}?since=${since}&limit=1000`, { signal });
  if (!response.ok) throw new Error(`CCTV events request failed (${response.status})`);
  const snapshot = summarizeCctvEvents(await response.json());
  const present = new Set(snapshot.cameras.map((camera) => camera.serial));
  const missing = [...new Set(ensureSerials)].filter((serial) => !present.has(serial));
  if (missing.length === 0) return snapshot;

  const targeted = await Promise.all(missing.map(async (serial) => {
    const query = new URLSearchParams({ since: String(since), serial, limit: '1000' });
    const cameraResponse = await fetch(`${CCTV_EVENTS_URL}?${query}`, { signal });
    if (!cameraResponse.ok) return null;
    return summarizeCctvEvents(await cameraResponse.json());
  }));
  const cameras = new Map(snapshot.cameras.map((camera) => [camera.serial, camera]));
  let receivedAtMs = snapshot.receivedAtMs;
  for (const cameraSnapshot of targeted) {
    if (!cameraSnapshot) continue;
    receivedAtMs = Math.max(receivedAtMs, cameraSnapshot.receivedAtMs);
    for (const camera of cameraSnapshot.cameras) cameras.set(camera.serial, camera);
  }
  return { cameras: [...cameras.values()].sort((a, b) => a.serial.localeCompare(b.serial)), receivedAtMs };
}

export type FrolundaGameContext = {
  games: FrolundaGame[];
  isToday: boolean;
};

export type VenueForecast = {
  status: 'ready' | 'insufficient_data';
  generatedAt: string;
  scope: 'arena' | 'zone';
  game: FrolundaGame | null;
  forecast: Array<{
    bucketStart: string;
    zoneId: string;
    congestionBand: string;
    occupancyLow: number;
    occupancyHigh: number;
    confidence: string;
  }>;
  reason?: string;
};

export async function fetchFrolundaGameContext(signal?: AbortSignal): Promise<FrolundaGameContext> {
  const now = new Date();
  const from = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const until = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const query = new URLSearchParams({ from: from.toISOString() });
  const response = await fetch(`${FROLUNDA_CALENDAR_URL}?${query}`, { signal });
  if (!response.ok) return { games: [], isToday: false };
  const envelope = record(await response.json());
  const upcoming = Array.isArray(envelope?.games) ? (envelope.games as FrolundaGame[]) : [];
  const todaysGames = upcoming.filter((game) => {
    const startsAt = new Date(game.startsAt).getTime();
    return startsAt >= from.getTime() && startsAt < until.getTime();
  });
  return todaysGames.length > 0
    ? { games: todaysGames, isToday: true }
    : { games: upcoming.slice(0, 1), isToday: false };
}

export async function fetchVenueForecast(signal?: AbortSignal): Promise<VenueForecast> {
  const response = await fetch(VENUE_FORECAST_URL, { signal });
  if (!response.ok) throw new Error(`Venue forecast request failed (${response.status})`);
  return response.json() as Promise<VenueForecast>;
}
