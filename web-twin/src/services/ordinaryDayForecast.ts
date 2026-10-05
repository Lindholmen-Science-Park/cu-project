import { CCTV_EVENTS_URL, FROLUNDA_CALENDAR_URL, summarizeCctvEvents, type FrolundaGame } from './cctvEvents';

const VENUE_TZ = 'Europe/Stockholm';
const WINDOW_MS = 3 * 60 * 1000;
const WEEK_LENGTH = 7;
const SOURCE_WEEKS = 4;

export const FORECAST_HOUR_COUNT = 24;

export type CameraForecast = {
  peopleLow: number;
  peopleHigh: number;
  peopleMedian: number;
  leqLow: number | null;
  leqHigh: number | null;
  leqMedian: number | null;
  days: number;
};

export type OrdinaryDayForecast =
  | { kind: 'ordinary'; days: number; cameras: Map<string, CameraForecast> }
  | { kind: 'match-unavailable' }
  | { kind: 'empty' };

type StockholmParts = {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
};

export function stockholmParts(date: Date): StockholmParts {
  const formatted = new Intl.DateTimeFormat('en-GB', {
    timeZone: VENUE_TZ,
    hourCycle: 'h23',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).formatToParts(date);
  const value = (type: string) => Number(formatted.find((part) => part.type === type)?.value);
  const hour = value('hour');
  return {
    year: value('year'),
    month: value('month'),
    day: value('day'),
    hour: hour === 24 ? 0 : hour,
    minute: value('minute'),
  };
}

export function stockholmDateKey(date: Date): string {
  const parts = stockholmParts(date);
  return `${parts.year}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')}`;
}

/** Stockholm hour one hour ahead of `now`. */
export function defaultForecastHour(now: Date): number {
  const ahead = new Date(now.getTime() + 60 * 60 * 1000);
  return stockholmParts(ahead).hour;
}

export function formatForecastHour(hour: number): string {
  const clamped = Math.min(FORECAST_HOUR_COUNT - 1, Math.max(0, hour));
  return `${String(clamped).padStart(2, '0')}:00`;
}

export type ForecastBar = {
  people: number | null;
  sound: number | null;
};

export function forecastBarValue(forecast: OrdinaryDayForecast): ForecastBar {
  if (forecast.kind !== 'ordinary') return { people: null, sound: null };
  let people = 0;
  let anyPeople = false;
  const sound: number[] = [];
  for (const camera of forecast.cameras.values()) {
    people += camera.peopleMedian;
    anyPeople = true;
    if (camera.leqMedian !== null) sound.push(camera.leqMedian);
  }
  return {
    people: anyPeople ? people : null,
    sound: median(sound),
  };
}

export function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

function stockholmInstant(year: number, month: number, day: number, hour: number, minute: number): Date {
  let utc = Date.UTC(year, month - 1, day, hour - 2, minute);
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const parts = stockholmParts(new Date(utc));
    const want = Date.UTC(year, month - 1, day, hour, minute);
    const got = Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute);
    if (want === got) break;
    utc += want - got;
  }
  return new Date(utc);
}

function pad(value: number): string {
  return String(value).padStart(2, '0');
}

export function addDateKeyDays(dateKey: string, days: number): string {
  const [year, month, day] = dateKey.split('-').map(Number);
  const shifted = new Date(Date.UTC(year, month - 1, day + days));
  return `${shifted.getUTCFullYear()}-${pad(shifted.getUTCMonth() + 1)}-${pad(shifted.getUTCDate())}`;
}

/** Seven Stockholm dates starting today. */
export function forecastWeekDateKeys(now: Date): string[] {
  const today = stockholmDateKey(now);
  return Array.from({ length: WEEK_LENGTH }, (_, index) => addDateKeyDays(today, index));
}

/** Noon in Stockholm, so a civil date key formats on that calendar day. */
export function forecastDate(dateKey: string): Date {
  const [year, month, day] = dateKey.split('-').map(Number);
  return stockholmInstant(year, month, day, 12, 0);
}

async function fetchGames(from: Date, signal: AbortSignal): Promise<FrolundaGame[]> {
  const query = new URLSearchParams({ from: from.toISOString() });
  const response = await fetch(`${FROLUNDA_CALENDAR_URL}?${query}`, { signal });
  if (!response.ok) return [];
  const envelope = await response.json() as { games?: FrolundaGame[] };
  return Array.isArray(envelope.games) ? envelope.games : [];
}

function gameDateKeys(games: FrolundaGame[]): Set<string> {
  return new Set(games.map((game) => stockholmDateKey(new Date(game.startsAt))));
}

const hourCache = new Map<string, OrdinaryDayForecast>();
const dayCache = new Map<string, OrdinaryDayForecast[]>();
const dayInflight = new Map<string, Promise<OrdinaryDayForecast[]>>();
const dayListeners = new Map<string, Set<(hour: number, forecast: OrdinaryDayForecast) => void>>();
let matchDaysPromise: Promise<Set<string>> | null = null;
let matchDaysKey = '';

function matchDaysFor(now: Date): Promise<Set<string>> {
  const key = stockholmDateKey(now);
  if (matchDaysPromise && matchDaysKey === key) return matchDaysPromise;
  matchDaysKey = key;
  const historyStart = new Date(now.getTime() - 40 * 24 * 60 * 60 * 1000);
  matchDaysPromise = fetchGames(historyStart, new AbortController().signal).then(gameDateKeys);
  return matchDaysPromise;
}

/** Same weekday last week, skipping home games. Falls back to the latest ordinary day. */
function ordinarySourceKey(dateKey: string, matchDays: Set<string>): string {
  for (let week = 1; week <= SOURCE_WEEKS; week += 1) {
    const candidate = addDateKeyDays(dateKey, -7 * week);
    if (!matchDays.has(candidate)) return candidate;
  }
  const today = stockholmDateKey(new Date());
  for (let ago = 1; ago <= 28; ago += 1) {
    const candidate = addDateKeyDays(today, -ago);
    if (!matchDays.has(candidate)) return candidate;
  }
  return addDateKeyDays(dateKey, -7);
}

function slotInstant(dateKey: string, hour: number): Date {
  const [year, month, day] = dateKey.split('-').map(Number);
  return stockholmInstant(year, month, day, hour, 0);
}

async function sampleSourceHour(sourceKey: string, hour: number): Promise<OrdinaryDayForecast> {
  const cacheKey = `${sourceKey}:${hour}`;
  const cached = hourCache.get(cacheKey);
  if (cached) return cached;
  const since = slotInstant(sourceKey, hour).getTime();
  const query = new URLSearchParams({
    since: String(since),
    until: String(since + WINDOW_MS),
    limit: '1000',
  });
  const response = await fetch(`${CCTV_EVENTS_URL}?${query}`);
  if (!response.ok) return { kind: 'empty' };
  const snapshot = summarizeCctvEvents(await response.json());
  const cameras = new Map<string, CameraForecast>();
  for (const camera of snapshot.cameras) {
    cameras.set(camera.serial, {
      peopleLow: camera.people,
      peopleHigh: camera.people,
      peopleMedian: camera.people,
      leqLow: camera.leq,
      leqHigh: camera.leq,
      leqMedian: camera.leq,
      days: 1,
    });
  }
  const result: OrdinaryDayForecast = cameras.size > 0
    ? { kind: 'ordinary', days: 1, cameras }
    : { kind: 'empty' };
  hourCache.set(cacheKey, result);
  return result;
}

function notifyHour(sourceKey: string, hour: number, forecast: OrdinaryDayForecast): void {
  dayListeners.get(sourceKey)?.forEach((listener) => listener(hour, forecast));
}

async function computeSourceDay(sourceKey: string): Promise<OrdinaryDayForecast[]> {
  const hours = Array.from({ length: FORECAST_HOUR_COUNT }, (_, hour) => hour);
  const results: OrdinaryDayForecast[] = Array.from({ length: FORECAST_HOUR_COUNT }, () => ({ kind: 'empty' }));
  let cursor = 0;
  const worker = async () => {
    while (cursor < hours.length) {
      const hour = hours[cursor];
      cursor += 1;
      try {
        const forecast = await sampleSourceHour(sourceKey, hour);
        results[hour] = forecast;
        notifyHour(sourceKey, hour, forecast);
      } catch {
        notifyHour(sourceKey, hour, results[hour]);
      }
    }
  };
  await Promise.all(Array.from({ length: 4 }, () => worker()));
  return results;
}

function raceAbort<T>(promise: Promise<T>, signal: AbortSignal): Promise<T> {
  if (signal.aborted) return Promise.reject(new DOMException('Aborted', 'AbortError'));
  return new Promise((resolve, reject) => {
    const onAbort = () => reject(new DOMException('Aborted', 'AbortError'));
    signal.addEventListener('abort', onAbort, { once: true });
    promise.then(resolve, reject).finally(() => signal.removeEventListener('abort', onAbort));
  });
}

/**
 * All 24 hours for one forecast day, from the matching ordinary weekday.
 * A full calendar day does not fit in one events response (1000-row cap, newest first),
 * so the day is read as one short sample per hour and then cached.
 */
export async function loadForecastDay(
  dateKey: string,
  signal: AbortSignal,
  onHour?: (hour: number, forecast: OrdinaryDayForecast) => void,
): Promise<OrdinaryDayForecast[]> {
  if (signal.aborted) throw new DOMException('Aborted', 'AbortError');
  const matchDays = await matchDaysFor(new Date());
  if (signal.aborted) throw new DOMException('Aborted', 'AbortError');
  const sourceKey = ordinarySourceKey(dateKey, matchDays);
  const cached = dayCache.get(sourceKey);
  if (cached) {
    cached.forEach((forecast, hour) => onHour?.(hour, forecast));
    return cached;
  }
  const listeners = dayListeners.get(sourceKey) ?? new Set<(hour: number, forecast: OrdinaryDayForecast) => void>();
  dayListeners.set(sourceKey, listeners);
  if (onHour) listeners.add(onHour);
  let pending = dayInflight.get(sourceKey);
  if (!pending) {
    pending = computeSourceDay(sourceKey).then((result) => {
      dayCache.set(sourceKey, result);
      return result;
    }).finally(() => {
      dayInflight.delete(sourceKey);
      dayListeners.delete(sourceKey);
    });
    dayInflight.set(sourceKey, pending);
  }
  try {
    return await raceAbort(pending, signal);
  } finally {
    if (onHour) listeners.delete(onHour);
  }
}

export type VenueForecastSummary = {
  visitors: number;
  low: number;
  high: number;
  sound: number | null;
};

export function forecastVenueSummary(forecast: OrdinaryDayForecast | null): VenueForecastSummary | null {
  if (forecast?.kind !== 'ordinary' || forecast.cameras.size === 0) return null;
  let low = 0;
  let high = 0;
  let visitors = 0;
  const sound: number[] = [];
  for (const camera of forecast.cameras.values()) {
    low += camera.peopleLow;
    high += camera.peopleHigh;
    visitors += camera.peopleMedian;
    if (camera.leqMedian !== null) sound.push(camera.leqMedian);
  }
  const soundMedian = median(sound);
  return {
    visitors: Math.round(visitors),
    low: Math.round(low),
    high: Math.round(high),
    sound: soundMedian === null ? null : Math.round(soundMedian),
  };
}

