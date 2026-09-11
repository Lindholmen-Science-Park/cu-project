export type CmsEventListItem = {
  id: string;
  name: string | Record<string, string>;
  default?: boolean;
  enabled?: boolean;
};

function parseCmsEventName(raw: unknown, fallbackId: string): string | Record<string, string> {
  if (raw && typeof raw === 'object' && !Array.isArray(raw)) {
    const map: Record<string, string> = {};
    for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
      if (typeof value === 'string' && value.trim()) {
        map[key.toLowerCase()] = value.trim();
      }
    }
    if (Object.keys(map).length > 0) return map;
  }
  if (typeof raw === 'string' && raw.trim()) return raw.trim();
  return fallbackId;
}

export function parseCmsEventListItems(raw: unknown): CmsEventListItem[] {
  if (!Array.isArray(raw)) return [];
  const out: CmsEventListItem[] = [];
  for (const row of raw) {
    if (!row || typeof row !== 'object') continue;
    const id = String((row as CmsEventListItem).id || '').trim();
    if (!id) continue;
    out.push({
      id,
      name: parseCmsEventName((row as CmsEventListItem).name, id),
      default: (row as { default?: unknown }).default === true,
      enabled: (row as { enabled?: unknown }).enabled !== false,
    });
  }
  return out;
}

export function filterCmsEventsForCuSelection(events: CmsEventListItem[]): CmsEventListItem[] {
  return events.filter((event) => event.enabled !== false);
}

export function resolveFallbackEnabledCmsEventId(events: CmsEventListItem[]): string | null {
  const enabled = filterCmsEventsForCuSelection(events);
  if (enabled.length === 0) return null;
  return enabled.find((event) => event.default)?.id ?? enabled[0]?.id ?? null;
}

export function resolveEffectiveCmsEventId(
  events: CmsEventListItem[],
  preferredId: string | null,
): string | null {
  const enabled = filterCmsEventsForCuSelection(events);
  if (enabled.length === 0) return null;
  if (preferredId && enabled.some((event) => event.id === preferredId)) {
    return preferredId;
  }
  return resolveFallbackEnabledCmsEventId(events);
}
