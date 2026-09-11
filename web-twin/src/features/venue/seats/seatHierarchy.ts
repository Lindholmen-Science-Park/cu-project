import seatHierarchy from '../data/seat_hierarchy.json';

export type SeatMobility = 'walking' | 'wheelchair';

export type SeatQuery = {
  section: string;
  row: string;
  seat: string;
};

export type SeatHierarchy = {
  walking: Record<string, Record<string, string[]>>;
  wheelchair: Record<string, Record<string, string[]>>;
};

export const SEAT_HIERARCHY = seatHierarchy as SeatHierarchy;

export const WALKING_SECTION_LETTERS: readonly string[] = Object.freeze(Object.keys(SEAT_HIERARCHY.walking).sort());

export const WHEELCHAIR_SECTION_LETTERS: readonly string[] = Object.freeze(
  Object.keys(SEAT_HIERARCHY.wheelchair).sort(),
);

export function seatIdFromQuery(query: SeatQuery): string {
  return `${query.section.trim().toUpperCase()}-${query.row.trim().toUpperCase()}-${query.seat.trim()}`;
}

export function parseSeatId(raw: string | null | undefined): SeatQuery | null {
  const trimmed = String(raw || '').trim().toUpperCase();
  if (!trimmed) return null;
  const parts = trimmed.split('-');
  if (parts.length !== 3 || parts.some((part) => !part)) return null;
  return { section: parts[0], row: parts[1], seat: parts[2] };
}

function treeFor(mobility: SeatMobility): Record<string, Record<string, string[]>> {
  return mobility === 'wheelchair' ? SEAT_HIERARCHY.wheelchair : SEAT_HIERARCHY.walking;
}

export function sectionsFor(mobility: SeatMobility): readonly string[] {
  return mobility === 'wheelchair' ? WHEELCHAIR_SECTION_LETTERS : WALKING_SECTION_LETTERS;
}

export function rowsForSection(mobility: SeatMobility, section: string): readonly string[] {
  const rows = treeFor(mobility)[section.toUpperCase()];
  return rows ? Object.keys(rows) : [];
}

export function seatsForRow(mobility: SeatMobility, section: string, row: string): readonly string[] {
  return treeFor(mobility)[section.toUpperCase()]?.[row] ?? [];
}

export function hierarchyHasSeat(mobility: SeatMobility, query: SeatQuery): boolean {
  return seatsForRow(mobility, query.section, query.row).includes(query.seat);
}

export function mobilityForSeat(query: SeatQuery): SeatMobility {
  if (hierarchyHasSeat('wheelchair', query)) return 'wheelchair';
  return 'walking';
}
