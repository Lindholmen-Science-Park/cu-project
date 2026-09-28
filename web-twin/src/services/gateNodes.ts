export type GateLocalNode = {
  x: number;
  y: number;
  z: number;
};

export type GateNodeModel = 'enriched' | 'original';

export type GateGraphEdge = {
  from: string;
  to: string;
  type: number;
};

export type GateNodeTable = {
  model: GateNodeModel;
  nodes: Map<string, GateLocalNode>;
  seats: Map<string, string>;
  edges: GateGraphEdge[];
};

const MAGIC = 0x444e5447; // 'GTND' little-endian
const VERSION_MIN = 1;
const VERSION_MAX = 2;
const MODEL_CODE: Record<number, GateNodeModel> = {
  0: 'original',
  1: 'enriched',
};

/** CBO SWEREF 99 12 00 false origin — same as GATE USDA XY / city_tile_georef.json. */
const FALSE_EASTING = 145_000;
const FALSE_NORTHING = 6_400_000;
/** mellifica / CBO worked example (not pyproj EPSG:3006 E≈320488). */
const REF_LON = 11.987654067238672;
const REF_LAT = 57.699230432136844;
const REF_E = 149263.838;
const REF_N = 6397784.53;
const WGS84_A = 6_378_137;
const WGS84_F = 1 / 298.257223563;
const WGS84_E2 = 2 * WGS84_F - WGS84_F * WGS84_F;

const tables = new Map<GateNodeModel, Promise<GateNodeTable | null>>();

function metersPerDegree(latDeg: number): { mLat: number; mLon: number } {
  const latRad = (latDeg * Math.PI) / 180;
  const sinLat = Math.sin(latRad);
  const n = WGS84_A / Math.sqrt(1 - WGS84_E2 * sinLat * sinLat);
  const mLat = ((Math.PI / 180) * WGS84_A * (1 - WGS84_E2)) / (1 - WGS84_E2 * sinLat * sinLat) ** 1.5;
  const mLon = (Math.PI / 180) * n * Math.cos(latRad);
  return { mLat, mLon };
}

/** EPSG:5845 (SWEREF 99 12 00) easting/northing → GATE USDA local XY metres. */
export function sweref12ToGateLocal(easting: number, northing: number): { x: number; y: number } {
  return { x: easting - FALSE_EASTING, y: northing - FALSE_NORTHING };
}

/** GATE USDA local metres → WGS84. Matches `/to-wgs84` at the FOAJÉ node within ~0.2 m. */
export function gateLocalToWgs84(x: number, y: number): { lon: number; lat: number } {
  const easting = x + FALSE_EASTING;
  const northing = y + FALSE_NORTHING;
  const { mLat, mLon } = metersPerDegree(REF_LAT);
  return {
    lon: REF_LON + (easting - REF_E) / mLon,
    lat: REF_LAT + (northing - REF_N) / mLat,
  };
}

function venueBinUrl(file: string): string {
  const base = import.meta.env.BASE_URL.endsWith('/') ? import.meta.env.BASE_URL : `${import.meta.env.BASE_URL}/`;
  return `${base}venue/${file}`;
}

function decodeTable(buffer: ArrayBuffer, expected: GateNodeModel): GateNodeTable | null {
  if (buffer.byteLength < 12) return null;
  const view = new DataView(buffer);
  if (view.getUint32(0, true) !== MAGIC) return null;
  const version = view.getUint8(4);
  if (version < VERSION_MIN || version > VERSION_MAX) return null;
  const model = MODEL_CODE[view.getUint8(5)];
  if (model !== expected) return null;
  const nodeCount = view.getUint32(8, true);
  const nodes = new Map<string, GateLocalNode>();
  let offset = 12;
  const recSize = 16;
  if (offset + nodeCount * recSize > buffer.byteLength) return null;
  for (let i = 0; i < nodeCount; i += 1) {
    const at = offset + i * recSize;
    const id = String(view.getUint32(at, true));
    nodes.set(id, {
      x: view.getFloat32(at + 4, true),
      y: view.getFloat32(at + 8, true),
      z: view.getFloat32(at + 12, true),
    });
  }
  offset += nodeCount * recSize;
  if (offset + 4 > buffer.byteLength) return { model, nodes, seats: new Map(), edges: [] };
  const seatCount = view.getUint32(offset, true);
  offset += 4;
  const seats = new Map<string, string>();
  const bytes = new Uint8Array(buffer);
  for (let i = 0; i < seatCount; i += 1) {
    if (offset + 1 > buffer.byteLength) break;
    const len = view.getUint8(offset);
    offset += 1;
    if (offset + len + 4 > buffer.byteLength) break;
    const id = new TextDecoder().decode(bytes.subarray(offset, offset + len));
    offset += len;
    seats.set(id, String(view.getUint32(offset, true)));
    offset += 4;
  }
  const edges: GateGraphEdge[] = [];
  if (version >= 2 && offset + 4 <= buffer.byteLength) {
    const edgeCount = view.getUint32(offset, true);
    offset += 4;
    for (let i = 0; i < edgeCount; i += 1) {
      if (offset + 12 > buffer.byteLength) break;
      edges.push({
        from: String(view.getUint32(offset, true)),
        to: String(view.getUint32(offset + 4, true)),
        type: view.getUint8(offset + 8),
      });
      offset += 12;
    }
  }
  return { model, nodes, seats, edges };
}

async function fetchTable(model: GateNodeModel): Promise<GateNodeTable | null> {
  try {
    const response = await fetch(venueBinUrl(`gate_nodes_${model}.bin`));
    if (!response.ok) return null;
    return decodeTable(await response.arrayBuffer(), model);
  } catch {
    return null;
  }
}

export function loadGateNodeTable(model: GateNodeModel): Promise<GateNodeTable | null> {
  let pending = tables.get(model);
  if (!pending) {
    pending = fetchTable(model);
    tables.set(model, pending);
  }
  return pending;
}

export function lookupGateNode(table: GateNodeTable | null, node: string | number | undefined): GateLocalNode | null {
  if (!table || node === undefined || node === '') return null;
  return table.nodes.get(String(node)) ?? null;
}

export function lookupGateSeatNode(table: GateNodeTable | null, seatId: string | undefined): string | null {
  if (!table || !seatId) return null;
  return table.seats.get(seatId.trim().toUpperCase()) ?? null;
}
