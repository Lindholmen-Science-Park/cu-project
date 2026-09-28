/** Distinct section tints. Selection uses size + a live label, not color alone. */
const PALETTE = [
  '#5d8a7a',
  '#a0ffcd',
  '#f4a261',
  '#e76f51',
  '#2a9d8f',
  '#e9c46a',
  '#90e0ef',
  '#ff6b6b',
  '#bdb2ff',
  '#80ed99',
  '#f72585',
  '#4cc9f0',
  '#fee440',
  '#9b5de5',
  '#00bbf9',
  '#f15bb5',
  '#00f5d4',
  '#ffd166',
  '#ef476f',
  '#06d6a0',
] as const;

const cache = new Map<string, string>();

export function colorForSection(section: string): string {
  const key = section.toUpperCase();
  const hit = cache.get(key);
  if (hit) return hit;
  let hash = 0;
  for (let i = 0; i < key.length; i += 1) hash = (hash * 31 + key.charCodeAt(i)) | 0;
  const color = PALETTE[Math.abs(hash) % PALETTE.length];
  cache.set(key, color);
  return color;
}

export const PIN_KIND_COLORS: Record<string, string> = {
  toilet: '#1e1e1e',
  quietArea: '#a0ffcd',
  emergencyExit: '#c0392b',
  kiosk: '#c45c26',
  ticketOffice: '#2f6f5e',
  elevator: '#5d6d7e',
  video360: '#ffffff',
  videobook: '#ffffff',
  spatialSound: '#ffffff',
};
