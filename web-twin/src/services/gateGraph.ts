import * as THREE from 'three';

import { applyGateCalibToMeters, type GateCalib } from './gateCalib';
import { activeGateTwinFit, gateLocalToTwinMeters } from './gateLocalToTwin';
import { loadGateNodeTable, type GateNodeModel, type GateNodeTable } from './gateNodes';
import { GATE_SNAP_METERS, gateFloorBand, indoorStartBand, pickIndoorStartNode } from './gateWayfinding';
import type { WalkingRoute } from '../features/navigation/routeTypes';

/** Keep in sync with web-twin/scripts/extract_gate_nodes.py EDGE_TYPES. */
export const GATE_EDGE_TYPES = [
  '',
  'row',
  'stair',
  'elevator',
  'road',
  'zone_fill_link',
  'stair_gap_link',
  'zone_internal',
  'zone_row_centroid_link',
  'seat_stair_link',
  'zone_centroid_wire',
  'seat_zone_centroid_link',
  'component_bridge',
  'stair_centroid_link',
  'stair_zone_centroid_link',
  'entrance_connector',
  'evac_connector',
  'manual_link',
] as const;

const EDGE_COLORS = [
  0xbdbdbd, 0x4fc3f7, 0xff9800, 0xffeb3b, 0x9e9e9e, 0xe040fb, 0xff5722, 0x7c4dff, 0x26a69a, 0xffb74d, 0x81c784,
  0xce93d8, 0x42a5f5, 0xffcc80, 0xffab91, 0x66bb6a, 0xef5350, 0xffffff,
];

export const GATE_GRAPH_LEGEND = [
  { key: 'rows', color: '#4fc3f7' },
  { key: 'stairs', color: '#ff9800' },
  { key: 'roads', color: '#9e9e9e' },
  { key: 'enrichment', color: '#e040fb' },
  { key: 'entrance', color: '#66bb6a' },
] as const;

const scratchColor = new THREE.Color();

export type GateGraphView = {
  model: GateNodeModel;
  visible: boolean;
  calib: GateCalib;
  route: WalkingRoute | null;
  playerWorld?: { x: number; y: number; z: number } | null;
  firstPerson?: boolean;
};

export type GateNearestNode = {
  id: string;
  distanceM: number;
};

type PackedGraph = {
  model: GateNodeModel;
  nodeCount: number;
  edgeCount: number;
  nodeIds: string[];
  indexById: Map<string, number>;
  nodeSrc: Float32Array;
  nodeGateZ: Float32Array;
  nodeLinked: Uint8Array;
  nodeEntrance: Uint8Array;
  edgeIndex: Uint32Array;
  edgeSrc: Float32Array;
  edgeColors: Float32Array;
  table: GateNodeTable;
};

/** First-person overlay keeps nearby nodes so the graph stays readable through the mesh. */
const NEAR_XZ_M = 24;
const NEAR_Y_M = 6;

function edgeColor(type: number): THREE.Color {
  const hex = EDGE_COLORS[type] ?? EDGE_COLORS[0];
  return scratchColor.setHex(hex);
}

function nodeToTwinMeters(table: GateNodeTable, id: string): { x: number; y: number; z: number } | null {
  const local = table.nodes.get(id);
  if (!local) return null;
  return gateLocalToTwinMeters(local, table);
}

function packGraph(table: GateNodeTable): PackedGraph | null {
  const nodeSrc = new Float32Array(table.nodes.size * 3);
  const nodeGateZ = new Float32Array(table.nodes.size);
  const nodeIds: string[] = [];
  const indexById = new Map<string, number>();
  let n = 0;
  for (const [id, local] of table.nodes) {
    const twin = nodeToTwinMeters(table, id);
    if (!twin) continue;
    indexById.set(id, n);
    nodeIds.push(id);
    const at = n * 3;
    nodeSrc[at] = twin.x;
    nodeSrc[at + 1] = twin.y;
    nodeSrc[at + 2] = twin.z;
    nodeGateZ[n] = local.z;
    n += 1;
  }
  if (n < 2) return null;
  const edges: number[] = [];
  const colors: number[] = [];
  const edgeIndex: number[] = [];
  for (const edge of table.edges) {
    const a = indexById.get(edge.from);
    const b = indexById.get(edge.to);
    if (a === undefined || b === undefined) continue;
    const ax = nodeSrc[a * 3];
    const ay = nodeSrc[a * 3 + 1];
    const az = nodeSrc[a * 3 + 2];
    const bx = nodeSrc[b * 3];
    const by = nodeSrc[b * 3 + 1];
    const bz = nodeSrc[b * 3 + 2];
    edges.push(ax, ay, az, bx, by, bz);
    edgeIndex.push(a, b);
    const color = edgeColor(edge.type);
    colors.push(color.r, color.g, color.b, color.r, color.g, color.b);
  }
  if (edges.length < 6) return null;
  const nodeLinked = new Uint8Array(n);
  const nodeEntrance = new Uint8Array(n);
  for (let i = 0; i < edgeIndex.length; i += 1) nodeLinked[edgeIndex[i]] = 1;
  for (const edge of table.edges) {
    if (edge.type !== GATE_EDGE_TYPES.indexOf('entrance_connector')) continue;
    const a = indexById.get(edge.from);
    const b = indexById.get(edge.to);
    if (a !== undefined) nodeEntrance[a] = 1;
    if (b !== undefined) nodeEntrance[b] = 1;
  }
  return {
    model: table.model,
    nodeCount: n,
    edgeCount: edges.length / 6,
    nodeIds,
    indexById,
    nodeSrc: nodeSrc.subarray(0, n * 3).slice(),
    nodeGateZ: nodeGateZ.subarray(0, n).slice(),
    nodeLinked,
    nodeEntrance,
    edgeIndex: Uint32Array.from(edgeIndex),
    edgeSrc: new Float32Array(edges),
    edgeColors: new Float32Array(colors),
    table,
  };
}

export function createGateGraphGroup(): THREE.Group {
  const group = new THREE.Group();
  group.name = 'gate-graph';
  group.visible = false;
  const overlay = { depthTest: false, depthWrite: false, transparent: true } as const;
  const lines = new THREE.LineSegments(
    new THREE.BufferGeometry(),
    new THREE.LineBasicMaterial({
      vertexColors: true,
      opacity: 0.72,
      ...overlay,
    }),
  );
  lines.frustumCulled = false;
  lines.renderOrder = 6;
  lines.raycast = () => undefined;
  lines.name = 'gate-graph-edges';
  const points = new THREE.Points(
    new THREE.BufferGeometry(),
    new THREE.PointsMaterial({
      color: 0xf5f7fa,
      size: 0.22,
      sizeAttenuation: true,
      opacity: 0.7,
      ...overlay,
    }),
  );
  points.frustumCulled = false;
  points.renderOrder = 7;
  points.raycast = () => undefined;
  points.name = 'gate-graph-nodes';
  const path = new THREE.Line(
    new THREE.BufferGeometry(),
    new THREE.LineBasicMaterial({ color: 0xa0ffcd, opacity: 1, ...overlay }),
  );
  path.frustumCulled = false;
  path.renderOrder = 8;
  path.raycast = () => undefined;
  path.name = 'gate-graph-path';
  path.visible = false;
  group.add(lines);
  group.add(points);
  group.add(path);
  group.add(makeMarker('gate-graph-near', 0xa0ffcd, 0.38));
  group.add(makeMarker('gate-graph-start', 0x4fc3f7, 0.32));
  group.add(makeMarker('gate-graph-dest', 0xff9800, 0.32));
  return group;
}

function makeMarker(name: string, color: number, radius: number): THREE.Mesh {
  const mesh = new THREE.Mesh(
    new THREE.SphereGeometry(radius, 16, 12),
    new THREE.MeshBasicMaterial({
      color,
      depthTest: false,
      depthWrite: false,
      transparent: true,
      opacity: 0.95,
    }),
  );
  mesh.name = name;
  mesh.renderOrder = 9;
  mesh.raycast = () => undefined;
  mesh.visible = false;
  const label = new THREE.Sprite(
    new THREE.SpriteMaterial({
      depthTest: false,
      depthWrite: false,
      transparent: true,
    }),
  );
  label.name = `${name}-label`;
  label.position.set(0, radius + 0.45, 0);
  label.scale.set(2.4, 0.6, 1);
  label.renderOrder = 10;
  label.raycast = () => undefined;
  mesh.add(label);
  return mesh;
}

function disposeMaterial(material: THREE.Material | THREE.Material[]): void {
  const list = Array.isArray(material) ? material : [material];
  for (const item of list) {
    const map = (item as THREE.SpriteMaterial).map;
    if (map) map.dispose();
    item.dispose();
  }
}

export function disposeGateGraphGroup(group: THREE.Group): void {
  group.traverse((child) => {
    if (child instanceof THREE.Mesh || child instanceof THREE.Line || child instanceof THREE.LineSegments || child instanceof THREE.Points) {
      child.geometry.dispose();
      disposeMaterial(child.material);
    } else if (child instanceof THREE.Sprite) {
      disposeMaterial(child.material);
    }
  });
  group.clear();
}

function linesOf(group: THREE.Group): THREE.LineSegments | null {
  const child = group.getObjectByName('gate-graph-edges');
  return child instanceof THREE.LineSegments ? child : null;
}

function pointsOf(group: THREE.Group): THREE.Points | null {
  const child = group.getObjectByName('gate-graph-nodes');
  return child instanceof THREE.Points ? child : null;
}

function pathOf(group: THREE.Group): THREE.Line | null {
  const child = group.getObjectByName('gate-graph-path');
  return child instanceof THREE.Line ? child : null;
}

function markerOf(group: THREE.Group, name: string): THREE.Mesh | null {
  const child = group.getObjectByName(name);
  return child instanceof THREE.Mesh ? child : null;
}

function setPositions(geometry: THREE.BufferGeometry, dest: Float32Array): void {
  const attr = geometry.getAttribute('position');
  if (attr && attr.array instanceof Float32Array && attr.array.length === dest.length) {
    attr.array.set(dest);
    attr.needsUpdate = true;
  } else {
    geometry.setAttribute('position', new THREE.BufferAttribute(dest.slice(), 3));
  }
  geometry.computeBoundingSphere();
}

function setLabel(marker: THREE.Mesh, text: string): void {
  const label = marker.getObjectByName(`${marker.name}-label`);
  if (!(label instanceof THREE.Sprite)) return;
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 64;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.fillStyle = 'rgba(12, 16, 28, 0.82)';
  ctx.fillRect(0, 0, 256, 64);
  ctx.fillStyle = '#f5f7fa';
  ctx.font = '600 28px sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, 128, 34);
  const prev = label.material.map;
  label.material.map = new THREE.CanvasTexture(canvas);
  label.material.needsUpdate = true;
  prev?.dispose();
}

function placeMarker(group: THREE.Group, name: string, xyz: { x: number; y: number; z: number } | null, id: string | undefined): void {
  const marker = markerOf(group, name);
  if (!marker) return;
  if (!xyz || !id) {
    marker.visible = false;
    return;
  }
  marker.visible = true;
  marker.position.set(xyz.x, xyz.y, xyz.z);
  setLabel(marker, `#${id}`);
}

function nodeXyz(dest: Float32Array, index: number): { x: number; y: number; z: number } {
  const at = index * 3;
  return { x: dest[at], y: dest[at + 1], z: dest[at + 2] };
}

function scanNearest(packed: PackedGraph, dest: Float32Array, player: { x: number; y: number; z: number }): GateNearestNode & { index: number } | null {
  const fit = activeGateTwinFit();
  const playerGateZ = (player.y - fit.yOffset) / fit.yScale;
  const prefer = indoorStartBand(playerGateZ);
  if (prefer) {
    const chosen = pickIndoorStartNode(packed.table, { x: player.x, z: player.z }, prefer);
    if (chosen) {
      const index = packed.indexById.get(chosen.id);
      if (index !== undefined) return { id: chosen.id, distanceM: chosen.distanceM, index };
    }
  }
  const pick = (sameFloor: boolean): { index: number; distanceM: number } | null => {
    let best = -1;
    let bestD = Infinity;
    for (let i = 0; i < packed.nodeCount; i += 1) {
      if (sameFloor && packed.nodeLinked[i] !== 1) continue;
      if (sameFloor && prefer) {
        const nodeBand = gateFloorBand(packed.nodeGateZ[i]);
        if (prefer === 'foyer' ? nodeBand !== 'foyer' : indoorStartBand(packed.nodeGateZ[i]) !== prefer) continue;
      }
      const at = i * 3;
      const dx = dest[at] - player.x;
      const dz = dest[at + 2] - player.z;
      const d = sameFloor ? Math.hypot(dx, dz) : Math.hypot(dx, dest[at + 1] - player.y, dz);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    return best < 0 ? null : { index: best, distanceM: bestD };
  };
  const floorHit = prefer ? pick(true) : null;
  const hit = floorHit ?? pick(false);
  if (!hit) return null;
  return { id: packed.nodeIds[hit.index], distanceM: hit.distanceM, index: hit.index };
}

type GraphRuntime = {
  packed: PackedGraph;
  edgeDest: Float32Array;
  nodeDest: Float32Array;
};

function applyPacked(group: THREE.Group, packed: PackedGraph, view: GateGraphView): void {
  const lines = linesOf(group);
  const points = pointsOf(group);
  const pathLine = pathOf(group);
  if (!lines || !points || !pathLine) return;
  let runtime = group.userData.runtime as GraphRuntime | undefined;
  if (!runtime || runtime.packed !== packed) {
    runtime = {
      packed,
      edgeDest: new Float32Array(packed.edgeSrc.length),
      nodeDest: new Float32Array(packed.nodeSrc.length),
    };
    group.userData.runtime = runtime;
  }
  applyGateCalibToMeters(packed.edgeSrc, runtime.edgeDest, view.calib, view.route);
  applyGateCalibToMeters(packed.nodeSrc, runtime.nodeDest, view.calib, view.route);

  const debug = view.route?.gateDebug;
  const keep = new Set<number>();
  const addId = (id: string | undefined) => {
    if (!id) return;
    const index = packed.indexById.get(id);
    if (index !== undefined) keep.add(index);
  };
  addId(debug?.startNodeUsed);
  addId(debug?.endNodeUsed);
  addId(debug?.resolveStart?.node);
  addId(debug?.resolveDest?.node);
  for (const id of debug?.pathNodeIds ?? []) addId(id);

  const nearest = view.playerWorld ? scanNearest(packed, runtime.nodeDest, view.playerWorld) : null;
  group.userData.nearest = nearest ? { id: nearest.id, distanceM: nearest.distanceM } : null;
  if (nearest) keep.add(nearest.index);

  const nearby = Boolean(view.firstPerson && view.playerWorld);
  if (nearby && view.playerWorld) {
    const player = view.playerWorld;
    for (let i = 0; i < packed.nodeCount; i += 1) {
      const at = i * 3;
      const xz = Math.hypot(runtime.nodeDest[at] - player.x, runtime.nodeDest[at + 2] - player.z);
      const dy = Math.abs(runtime.nodeDest[at + 1] - player.y);
      if (xz <= NEAR_XZ_M && dy <= NEAR_Y_M) keep.add(i);
      if (packed.nodeEntrance[i] === 1 && xz <= GATE_SNAP_METERS && dy <= NEAR_Y_M) keep.add(i);
    }
  }

  if (nearby) {
    const nodePos: number[] = [];
    for (const index of keep) {
      const at = index * 3;
      nodePos.push(runtime.nodeDest[at], runtime.nodeDest[at + 1], runtime.nodeDest[at + 2]);
    }
    const edgePos: number[] = [];
    const edgeCol: number[] = [];
    for (let e = 0; e < packed.edgeIndex.length; e += 2) {
      const a = packed.edgeIndex[e];
      const b = packed.edgeIndex[e + 1];
      if (!keep.has(a) || !keep.has(b)) continue;
      const aa = a * 3;
      const bb = b * 3;
      edgePos.push(
        runtime.nodeDest[aa],
        runtime.nodeDest[aa + 1],
        runtime.nodeDest[aa + 2],
        runtime.nodeDest[bb],
        runtime.nodeDest[bb + 1],
        runtime.nodeDest[bb + 2],
      );
      const c = e * 3;
      edgeCol.push(
        packed.edgeColors[c],
        packed.edgeColors[c + 1],
        packed.edgeColors[c + 2],
        packed.edgeColors[c + 3],
        packed.edgeColors[c + 4],
        packed.edgeColors[c + 5],
      );
    }
    setPositions(points.geometry, new Float32Array(nodePos));
    setPositions(lines.geometry, new Float32Array(edgePos.length >= 6 ? edgePos : [0, 0, 0, 0, 0, 0]));
    lines.geometry.setAttribute('color', new THREE.BufferAttribute(new Float32Array(edgeCol.length >= 6 ? edgeCol : [1, 1, 1, 1, 1, 1]), 3));
    points.visible = nodePos.length >= 3;
    lines.visible = edgePos.length >= 6;
  } else {
    setPositions(lines.geometry, runtime.edgeDest);
    setPositions(points.geometry, runtime.nodeDest);
    lines.geometry.setAttribute('color', new THREE.BufferAttribute(packed.edgeColors, 3));
    points.visible = true;
    lines.visible = true;
  }

  const pathIds = debug?.pathNodeIds ?? [];
  if (pathIds.length >= 2) {
    const pathPos: number[] = [];
    for (const id of pathIds) {
      const index = packed.indexById.get(id);
      if (index === undefined) continue;
      const xyz = nodeXyz(runtime.nodeDest, index);
      pathPos.push(xyz.x, xyz.y, xyz.z);
    }
    if (pathPos.length >= 6) {
      setPositions(pathLine.geometry, new Float32Array(pathPos));
      pathLine.visible = true;
    } else {
      pathLine.visible = false;
    }
  } else {
    pathLine.visible = false;
  }

  const xyzOf = (id: string | undefined) => {
    if (!id) return null;
    const index = packed.indexById.get(id);
    return index === undefined ? null : nodeXyz(runtime.nodeDest, index);
  };
  placeMarker(group, 'gate-graph-near', nearest ? nodeXyz(runtime.nodeDest, nearest.index) : null, nearest?.id);
  placeMarker(group, 'gate-graph-start', xyzOf(debug?.startNodeUsed ?? debug?.resolveStart?.node), debug?.startNodeUsed ?? debug?.resolveStart?.node);
  placeMarker(group, 'gate-graph-dest', xyzOf(debug?.endNodeUsed ?? debug?.resolveDest?.node), debug?.endNodeUsed ?? debug?.resolveDest?.node);
}

const packedByModel = new Map<GateNodeModel, Promise<PackedGraph | null>>();

function packedGraph(model: GateNodeModel): Promise<PackedGraph | null> {
  let pending = packedByModel.get(model);
  if (!pending) {
    pending = loadGateNodeTable(model).then((table) => (table ? packGraph(table) : null));
    packedByModel.set(model, pending);
  }
  return pending;
}

export async function nearestGateNodeForPose(
  model: GateNodeModel,
  playerWorld: { x: number; y: number; z: number },
  calib: GateCalib,
  route: WalkingRoute | null,
): Promise<GateNearestNode | null> {
  const packed = await packedGraph(model);
  if (!packed) return null;
  const dest = new Float32Array(packed.nodeSrc.length);
  applyGateCalibToMeters(packed.nodeSrc, dest, calib, route);
  const nearest = scanNearest(packed, dest, playerWorld);
  return nearest ? { id: nearest.id, distanceM: nearest.distanceM } : null;
}

export async function syncGateGraph(group: THREE.Group, view: GateGraphView): Promise<void> {
  if (!view.visible) {
    group.visible = false;
    return;
  }
  const packed = await packedGraph(view.model);
  if (!packed) {
    group.visible = false;
    return;
  }
  applyPacked(group, packed, view);
  group.visible = true;
  group.userData.gateModel = view.model;
}
