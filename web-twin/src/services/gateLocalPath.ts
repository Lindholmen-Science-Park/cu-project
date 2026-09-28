import { gateLocalToTwinMeters } from './gateLocalToTwin';
import { loadGateNodeTable, type GateNodeModel, type GateNodeTable } from './gateNodes';
import { lonLatToUsdXz, usdXzToLonLat } from './worldToWgs84';

const MAX_EDGE_M = 12;
const SNAP_XZ_M = 5;
const SNAP_Y_M = 2.4;

export type GateLocalWalk = {
  nodeIds: string[];
  coordinates: [number, number][];
  worldYCm: number[];
  distanceMeters: number;
  startNode: string;
  endNode: string;
};

type Twin = { x: number; y: number; z: number };
type Neighbor = { id: string; cost: number; type: number };

export type GateAvoidanceArea = {
  x: number;
  y: number;
  z: number;
  radiusM: number;
  verticalRadiusM: number;
  multiplier: number;
};

export type GateLocalRouteOptions = {
  wheelchair?: boolean;
  destSeatId?: string;
  avoidanceAreas?: GateAvoidanceArea[];
};

const STAIR_EDGE_TYPES = new Set([2, 6, 9, 13, 14]);

const adjByModel = new Map<GateNodeModel, Map<string, Neighbor[]>>();

function hypot3(a: Twin, b: Twin): number {
  return Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);
}

function twinOf(table: GateNodeTable, cache: Map<string, Twin>, id: string): Twin | null {
  const hit = cache.get(id);
  if (hit) return hit;
  const local = table.nodes.get(id);
  if (!local) return null;
  const twin = gateLocalToTwinMeters(local, table);
  cache.set(id, twin);
  return twin;
}

function walkableAdj(table: GateNodeTable): Map<string, Neighbor[]> {
  const cached = adjByModel.get(table.model);
  if (cached) return cached;
  const twinCache = new Map<string, Twin>();
  const adj = new Map<string, Neighbor[]>();
  const link = (from: string, to: string, cost: number, type: number) => {
    const list = adj.get(from);
    if (list) list.push({ id: to, cost, type });
    else adj.set(from, [{ id: to, cost, type }]);
  };
  for (const edge of table.edges) {
    const a = twinOf(table, twinCache, edge.from);
    const b = twinOf(table, twinCache, edge.to);
    if (!a || !b) continue;
    const cost = hypot3(a, b);
    if (cost < 0.05 || cost > MAX_EDGE_M) continue;
    link(edge.from, edge.to, cost, edge.type);
    link(edge.to, edge.from, cost, edge.type);
  }
  adjByModel.set(table.model, adj);
  return adj;
}

function nearestNode(table: GateNodeTable, at: Twin): { id: string; dist: number } | null {
  let bestId = '';
  let best = Infinity;
  for (const [id, local] of table.nodes) {
    const twin = gateLocalToTwinMeters(local, table);
    const xz = Math.hypot(twin.x - at.x, twin.z - at.z);
    const dy = Math.abs(twin.y - at.y);
    if (xz > SNAP_XZ_M || dy > SNAP_Y_M) continue;
    const dist = Math.hypot(xz, dy);
    if (dist < best) {
      best = dist;
      bestId = id;
    }
  }
  return bestId ? { id: bestId, dist: best } : null;
}

function astar(
  adj: Map<string, Neighbor[]>,
  twin: (id: string) => Twin | null,
  start: string,
  dest: string,
  options: GateLocalRouteOptions,
): string[] | null {
  if (start === dest) return [start];
  const destTwin = twin(dest);
  if (!destTwin) return null;
  const heap: { id: string; f: number }[] = [];
  const gScore = new Map<string, number>([[start, 0]]);
  const came = new Map<string, string>();
  const push = (id: string, f: number) => {
    heap.push({ id, f });
    let i = heap.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (heap[p].f <= heap[i].f) break;
      const tmp = heap[p];
      heap[p] = heap[i];
      heap[i] = tmp;
      i = p;
    }
  };
  const pop = (): string | undefined => {
    if (heap.length === 0) return undefined;
    const id = heap[0].id;
    const last = heap.pop();
    if (!last || heap.length === 0) return id;
    heap[0] = last;
    let i = 0;
    for (;;) {
      const l = i * 2 + 1;
      const r = l + 1;
      let smallest = i;
      if (l < heap.length && heap[l].f < heap[smallest].f) smallest = l;
      if (r < heap.length && heap[r].f < heap[smallest].f) smallest = r;
      if (smallest === i) break;
      const tmp = heap[i];
      heap[i] = heap[smallest];
      heap[smallest] = tmp;
      i = smallest;
    }
    return id;
  };
  const startTwin = twin(start);
  push(start, startTwin ? hypot3(startTwin, destTwin) : 0);
  const closed = new Set<string>();
  while (heap.length) {
    const current = pop();
    if (!current || closed.has(current)) continue;
    if (current === dest) {
      const path = [current];
      let step = current;
      while (came.has(step)) {
        step = came.get(step) as string;
        path.push(step);
      }
      path.reverse();
      return path;
    }
    closed.add(current);
    const g = gScore.get(current) ?? Infinity;
    for (const next of adj.get(current) ?? []) {
      if (closed.has(next.id)) continue;
      if (options.wheelchair && STAIR_EDGE_TYPES.has(next.type)) continue;
      const currentTwin = twin(current);
      const nextTwin = twin(next.id);
      let multiplier = 1;
      if (currentTwin && nextTwin) {
        const midpoint = {
          x: (currentTwin.x + nextTwin.x) / 2,
          y: (currentTwin.y + nextTwin.y) / 2,
          z: (currentTwin.z + nextTwin.z) / 2,
        };
        for (const area of options.avoidanceAreas ?? []) {
          if (Math.abs(midpoint.y - area.y) > area.verticalRadiusM) continue;
          const distance = Math.hypot(midpoint.x - area.x, midpoint.z - area.z);
          if (distance >= area.radiusM) continue;
          const influence = 1 - distance / area.radiusM;
          multiplier = Math.max(multiplier, 1 + (area.multiplier - 1) * influence * influence);
        }
      }
      const tentative = g + next.cost * multiplier;
      if (tentative >= (gScore.get(next.id) ?? Infinity)) continue;
      came.set(next.id, current);
      gScore.set(next.id, tentative);
      const nt = twin(next.id);
      push(next.id, tentative + (nt ? hypot3(nt, destTwin) : 0));
    }
  }
  return null;
}

export function poseToTwinMeters(origin: { lon: number; lat: number; worldY?: number }): Twin {
  const xz = lonLatToUsdXz(origin.lon, origin.lat);
  const y = Number.isFinite(origin.worldY) ? Number(origin.worldY) * 0.01 : 0;
  return { x: xz.x * 0.01, y, z: xz.z * 0.01 };
}

/**
 * Snap origin + dest to overlay nodes and A* along walkable edges.
 * Null if either click is off the graph.
 */
export async function planGateNodeWalk(
  originTwin: Twin,
  destTwin: Twin,
  model: GateNodeModel,
  options: GateLocalRouteOptions = {},
): Promise<GateLocalWalk | null> {
  const table = await loadGateNodeTable(model);
  if (!table) return null;
  const start = nearestNode(table, originTwin);
  const seatNode = options.destSeatId
    ? table.seats.get(options.destSeatId.trim().toUpperCase())
    : undefined;
  const end = seatNode && table.nodes.has(seatNode) ? { id: seatNode, dist: 0 } : nearestNode(table, destTwin);
  if (!start || !end || start.id === end.id) return null;
  const adj = walkableAdj(table);
  if (!adj.has(start.id) || !adj.has(end.id)) return null;
  const twinCache = new Map<string, Twin>();
  const nodeIds = astar(adj, (id) => twinOf(table, twinCache, id), start.id, end.id, options);
  if (!nodeIds || nodeIds.length < 2) return null;
  const coordinates: [number, number][] = [];
  const worldYCm: number[] = [];
  let distanceMeters = 0;
  let prev: Twin | null = null;
  for (const id of nodeIds) {
    const twin = twinOf(table, twinCache, id);
    if (!twin) return null;
    const wgs = usdXzToLonLat(twin.x * 100, twin.z * 100);
    coordinates.push([wgs.lon, wgs.lat]);
    worldYCm.push(twin.y * 100);
    if (prev) distanceMeters += hypot3(prev, twin);
    prev = twin;
  }
  return {
    nodeIds,
    coordinates,
    worldYCm,
    distanceMeters,
    startNode: start.id,
    endNode: end.id,
  };
}
