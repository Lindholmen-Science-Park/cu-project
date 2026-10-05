import { SKANDINAVIUM_WGS84 } from './worldToWgs84';

export type MapBounds = {
  north: number;
  south: number;
  east: number;
  west: number;
};

export type VtVehicleView = {
  id: string;
  lon: number;
  lat: number;
  course: number | null;
  designation: string;
  destination: string;
  color: string;
  textColor: string;
  mode: string;
};

type VtLine = {
  gid: string;
  designation: string;
  backgroundColor: string;
  foregroundColor: string;
  transportMode: string;
};

const LINES_URL = '/vt-labs/lines';
const STREAM_URL = '/vt-labs/stream';
const MAX_SPAN_DEG = 0.35;

const MODE_COLOR: Record<string, string> = {
  tram: '#00A651',
  bus: '#0061EB',
  ferry: '#00A0C8',
  train: '#E04400',
  taxi: '#F0B429',
};

let linesPromise: Promise<Map<string, VtLine>> | null = null;

function cssColor(value: unknown, fallback: string): string {
  return typeof value === 'string' && /^#[0-9A-Fa-f]{6}$/.test(value) ? value : fallback;
}

/** Labs maps a service-journey GID to a line GID: prefix 9015 → 9011, keep 7 digits, pad. */
export function lineGidFromServiceJourney(gid: string): string | null {
  if (!/^\d{16}$/.test(gid) || !gid.startsWith('9015')) return null;
  return `${`9011${gid.slice(4)}`.slice(0, 11)}00000`;
}

export function clampBounds(bounds: MapBounds): MapBounds {
  const latSpan = bounds.north - bounds.south;
  const lonSpan = bounds.east - bounds.west;
  if (latSpan <= MAX_SPAN_DEG && lonSpan <= MAX_SPAN_DEG && latSpan > 0 && lonSpan > 0) return bounds;
  const lat = (bounds.north + bounds.south) / 2;
  const lon = (bounds.east + bounds.west) / 2;
  const halfLat = Math.min(Math.max(latSpan, 0.02), MAX_SPAN_DEG) / 2;
  const halfLon = Math.min(Math.max(lonSpan, 0.02), MAX_SPAN_DEG) / 2;
  return {
    north: lat + halfLat,
    south: lat - halfLat,
    east: lon + halfLon,
    west: lon - halfLon,
  };
}

export function defaultVehicleBounds(): MapBounds {
  const { latitude, longitude } = SKANDINAVIUM_WGS84;
  return {
    north: latitude + 0.04,
    south: latitude - 0.04,
    east: longitude + 0.05,
    west: longitude - 0.05,
  };
}

function parseLines(payload: unknown): Map<string, VtLine> {
  const lines = new Map<string, VtLine>();
  if (!Array.isArray(payload)) return lines;
  for (const row of payload) {
    if (!row || typeof row !== 'object') continue;
    const item = row as Record<string, unknown>;
    const gid = typeof item.gid === 'string' ? item.gid : '';
    if (!gid) continue;
    const designation = typeof item.designation === 'string' ? item.designation : '';
    lines.set(gid, {
      gid,
      designation: designation.slice(0, 6),
      backgroundColor: cssColor(item.backgroundColor, '#1E1E1E'),
      foregroundColor: cssColor(item.foregroundColor, '#FFFFFF'),
      transportMode: typeof item.transportMode === 'string' ? item.transportMode : '',
    });
  }
  return lines;
}

function loadLines(): Promise<Map<string, VtLine>> {
  if (!linesPromise) {
    linesPromise = fetch(LINES_URL)
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.json();
      })
      .then(parseLines)
      .catch((error) => {
        linesPromise = null;
        throw error;
      });
  }
  return linesPromise;
}

function toView(raw: unknown, lines: Map<string, VtLine>): VtVehicleView | null {
  if (!raw || typeof raw !== 'object') return null;
  const row = raw as Record<string, unknown>;
  const id = typeof row.vehicleId === 'string' ? row.vehicleId : '';
  const lat = typeof row.latitude === 'number' ? row.latitude : Number.NaN;
  const lon = typeof row.longitude === 'number' ? row.longitude : Number.NaN;
  if (!id || !Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  const journey = typeof row.serviceJourneyGid === 'string' ? row.serviceJourneyGid : '';
  const lineGid = lineGidFromServiceJourney(journey);
  const line = lineGid ? lines.get(lineGid) : undefined;
  const mode = line?.transportMode || '';
  const course = typeof row.course === 'number' && Number.isFinite(row.course) ? row.course : null;
  const destination = typeof row.destination === 'string' ? row.destination.slice(0, 80) : '';
  return {
    id,
    lon,
    lat,
    course,
    designation: line?.designation || '',
    destination,
    color: line?.backgroundColor || MODE_COLOR[mode] || '#1E1E1E',
    textColor: line?.foregroundColor || '#FFFFFF',
    mode,
  };
}

/** Play behind the live fixes so the next point is already known and speed stays constant. */
const PLAYBACK_LAG_MS = 1400;
const SNAP_M = 400;
const EXTRAPOLATE_MS = 1800;
const MAX_FIXES = 8;
const MAX_TURN_DEG_PER_S = 55;

type Fix = {
  at: number;
  lon: number;
  lat: number;
  course: number | null;
};

type Trail = {
  view: VtVehicleView;
  fixes: Fix[];
  heading: number | null;
};

function moveMeters(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const latRad = (lat1 * Math.PI) / 180;
  const north = (lat2 - lat1) * 111_320;
  const east = (lon2 - lon1) * 111_320 * Math.cos(latRad);
  return Math.hypot(north, east);
}

function bearingDeg(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const lat1r = (lat1 * Math.PI) / 180;
  const lat2r = (lat2 * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const y = Math.sin(dLon) * Math.cos(lat2r);
  const x = Math.cos(lat1r) * Math.sin(lat2r) - Math.sin(lat1r) * Math.cos(lat2r) * Math.cos(dLon);
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

function offsetMeters(lat: number, lon: number, courseDeg: number, meters: number): { lat: number; lon: number } {
  const rad = (courseDeg * Math.PI) / 180;
  const north = Math.cos(rad) * meters;
  const east = Math.sin(rad) * meters;
  const latRad = (lat * Math.PI) / 180;
  return {
    lat: lat + north / 111_320,
    lon: lon + east / (111_320 * Math.cos(latRad)),
  };
}

function steer(current: number, target: number, maxStep: number): number {
  const delta = ((target - current + 540) % 360) - 180;
  if (Math.abs(delta) <= maxStep) return (target + 360) % 360;
  return (current + Math.sign(delta) * maxStep + 360) % 360;
}

function placeOnTrail(trail: Trail, playhead: number): { lon: number; lat: number; course: number | null } {
  const fixes = trail.fixes;
  const last = fixes[fixes.length - 1];
  if (!last) return { lon: trail.view.lon, lat: trail.view.lat, course: trail.view.course };
  if (fixes.length === 1 || playhead <= fixes[0].at) {
    return { lon: fixes[0].lon, lat: fixes[0].lat, course: fixes[0].course };
  }
  for (let i = 0; i < fixes.length - 1; i += 1) {
    const from = fixes[i];
    const to = fixes[i + 1];
    if (playhead > to.at) continue;
    const span = Math.max(1, to.at - from.at);
    const t = (playhead - from.at) / span;
    const distance = moveMeters(from.lat, from.lon, to.lat, to.lon);
    const course = distance >= 2 ? bearingDeg(from.lat, from.lon, to.lat, to.lon) : to.course ?? from.course;
    return {
      lon: from.lon + (to.lon - from.lon) * t,
      lat: from.lat + (to.lat - from.lat) * t,
      course,
    };
  }
  const prev = fixes[fixes.length - 2];
  const spanSec = Math.max(0.2, (last.at - prev.at) / 1000);
  const distance = moveMeters(prev.lat, prev.lon, last.lat, last.lon);
  const speed = distance / spanSec;
  const course = distance >= 2 ? bearingDeg(prev.lat, prev.lon, last.lat, last.lon) : last.course;
  const extraMs = Math.min(EXTRAPOLATE_MS, playhead - last.at);
  if (course == null || speed < 0.8 || extraMs <= 0) {
    return { lon: last.lon, lat: last.lat, course: last.course };
  }
  const moved = offsetMeters(last.lat, last.lon, course, speed * (extraMs / 1000));
  return { lon: moved.lon, lat: moved.lat, course };
}

function trailStillRolling(trail: Trail, playhead: number): boolean {
  const last = trail.fixes[trail.fixes.length - 1];
  if (!last || trail.fixes.length < 2) return false;
  return playhead < last.at + EXTRAPOLATE_MS;
}

type StreamOptions = {
  getBounds: () => MapBounds | null;
  subscribeMoves: (onMove: () => void) => () => void;
  onVehicles: (vehicles: VtVehicleView[]) => void;
};

export function bindVehicleStream(options: StreamOptions): () => void {
  let stopped = false;
  let source: EventSource | null = null;
  let timer = 0;
  let motionFrame = 0;
  let generation = 0;
  const vehicles = new Map<string, VtVehicleView>();
  const trails = new Map<string, Trail>();
  let lines = new Map<string, VtLine>();
  let lastEmit = 0;

  const emitMotion = (now: number): boolean => {
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const playhead = now - (reduceMotion ? 0 : PLAYBACK_LAG_MS);
    const dt = lastEmit > 0 ? Math.min(0.05, (now - lastEmit) / 1000) : 0;
    lastEmit = now;
    let moving = false;
    const shown: VtVehicleView[] = [];
    for (const trail of trails.values()) {
      const place = placeOnTrail(trail, playhead);
      const desired = place.course;
      if (reduceMotion || trail.heading == null || desired == null || dt <= 0) {
        trail.heading = desired;
      } else {
        trail.heading = steer(trail.heading, desired, MAX_TURN_DEG_PER_S * dt);
      }
      if (trailStillRolling(trail, playhead)) moving = true;
      shown.push({ ...trail.view, lon: place.lon, lat: place.lat, course: trail.heading });
    }
    options.onVehicles(shown);
    return moving;
  };

  const startMotion = () => {
    if (motionFrame || stopped) return;
    const tick = () => {
      motionFrame = 0;
      if (stopped) return;
      if (emitMotion(performance.now())) motionFrame = window.requestAnimationFrame(tick);
    };
    motionFrame = window.requestAnimationFrame(tick);
  };

  const publish = () => {
    if (stopped) return;
    const now = performance.now();
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const seen = new Set<string>();
    let moving = false;
    for (const view of vehicles.values()) {
      seen.add(view.id);
      const fix: Fix = { at: now, lon: view.lon, lat: view.lat, course: view.course };
      const prev = trails.get(view.id);
      if (!prev || reduceMotion) {
        trails.set(view.id, { view, fixes: [fix], heading: view.course });
        continue;
      }
      prev.view = view;
      const last = prev.fixes[prev.fixes.length - 1];
      if (last && last.lon === view.lon && last.lat === view.lat) {
        if (trailStillRolling(prev, now - PLAYBACK_LAG_MS)) moving = true;
        continue;
      }
      if (!last || moveMeters(last.lat, last.lon, view.lat, view.lon) > SNAP_M) {
        trails.set(view.id, { view, fixes: [fix], heading: prev.heading ?? view.course });
        continue;
      }
      prev.fixes.push(fix);
      const playhead = now - PLAYBACK_LAG_MS;
      while (prev.fixes.length > 2 && prev.fixes[1].at < playhead - 500) prev.fixes.shift();
      if (prev.fixes.length > MAX_FIXES) prev.fixes.splice(0, prev.fixes.length - MAX_FIXES);
      moving = true;
    }
    for (const id of trails.keys()) {
      if (!seen.has(id)) trails.delete(id);
    }
    emitMotion(now);
    if (moving) startMotion();
  };

  let boundsKey = '';

  const connect = () => {
    if (stopped) return;
    const bounds = clampBounds(options.getBounds() ?? defaultVehicleBounds());
    const nextKey = [bounds.west, bounds.south, bounds.east, bounds.north].map((value) => value.toFixed(3)).join(',');
    if (nextKey === boundsKey && source && source.readyState !== EventSource.CLOSED) return;
    boundsKey = nextKey;
    source?.close();
    vehicles.clear();
    trails.clear();
    publish();
    const gen = ++generation;
    const params = new URLSearchParams({
      north: String(bounds.north),
      south: String(bounds.south),
      east: String(bounds.east),
      west: String(bounds.west),
    });
    const next = new EventSource(`${STREAM_URL}?${params}`);
    source = next;
    next.addEventListener('snapshot', (event) => {
      if (gen !== generation) return;
      vehicles.clear();
      try {
        const rows = JSON.parse((event as MessageEvent).data) as unknown;
        if (Array.isArray(rows)) {
          for (const row of rows) {
            const view = toView(row, lines);
            if (view) vehicles.set(view.id, view);
          }
        }
      } catch {
        vehicles.clear();
      }
      publish();
    });
    next.addEventListener('delta', (event) => {
      if (gen !== generation) return;
      try {
        const payload = JSON.parse((event as MessageEvent).data) as {
          updated?: unknown;
          removed?: unknown;
        };
        if (Array.isArray(payload.updated)) {
          for (const row of payload.updated) {
            const view = toView(row, lines);
            if (view) vehicles.set(view.id, view);
          }
        }
        if (Array.isArray(payload.removed)) {
          for (const id of payload.removed) {
            if (typeof id === 'string') vehicles.delete(id);
          }
        }
      } catch {
        return;
      }
      publish();
    });
  };

  const schedule = () => {
    window.clearTimeout(timer);
    timer = window.setTimeout(connect, 300);
  };

  const stopMoves = options.subscribeMoves(schedule);
  loadLines()
    .then((loaded) => {
      if (stopped) return;
      lines = loaded;
      connect();
    })
    .catch(() => {
      if (!stopped) connect();
    });

  return () => {
    stopped = true;
    window.clearTimeout(timer);
    if (motionFrame) window.cancelAnimationFrame(motionFrame);
    source?.close();
    stopMoves();
  };
}
