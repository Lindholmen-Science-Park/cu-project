import * as THREE from 'three';

import shellMeta from './data/arena_shell.json';
import { SEAT_BOUNDS } from './seatsLookup';

function arenaShellUrl(): string {
  const base = import.meta.env.BASE_URL.endsWith('/') ? import.meta.env.BASE_URL : `${import.meta.env.BASE_URL}/`;
  return `${base}venue/arena_shell.bin`;
}

type ShellGroupId =
  | 'linoleum'
  | 'railing'
  | 'concrete'
  | 'wall'
  | 'floor'
  | 'mat'
  | 'metal'
  | 'ceiling'
  | 'corridor'
  | 'carpet';

/** Floors / decks the first-person click-to-walk ray may land on. Not walls or ceilings. */
export const WALKABLE_SHELL_GROUPS = new Set<ShellGroupId>([
  'linoleum',
  'carpet',
  'corridor',
  'floor',
  'mat',
  'concrete',
]);

export function isWalkableShellMesh(mesh: THREE.Object3D): boolean {
  const id = mesh.name.startsWith('arena-') ? mesh.name.slice('arena-'.length) : mesh.name;
  return WALKABLE_SHELL_GROUPS.has(id as ShellGroupId);
}

type ShellMaterial = {
  color: number;
  roughness: number;
  metalness: number;
  side?: THREE.Side;
};

const MATERIALS: Record<ShellGroupId, ShellMaterial> = {
  linoleum: { color: 0xb08a5c, roughness: 0.82, metalness: 0.02 },
  carpet: { color: 0x6e5344, roughness: 0.92, metalness: 0 },
  corridor: { color: 0xa8a299, roughness: 0.86, metalness: 0.03 },
  floor: { color: 0x8b9098, roughness: 0.88, metalness: 0.04 },
  mat: { color: 0x6a7582, roughness: 0.7, metalness: 0.08 },
  concrete: { color: 0x9a958c, roughness: 0.9, metalness: 0.02 },
  wall: { color: 0xe4ddd0, roughness: 0.78, metalness: 0.02, side: THREE.DoubleSide },
  railing: { color: 0x2c3036, roughness: 0.38, metalness: 0.72 },
  metal: { color: 0x4a5058, roughness: 0.42, metalness: 0.65 },
  ceiling: { color: 0xd4cfc6, roughness: 0.92, metalness: 0, side: THREE.DoubleSide },
};

const SHELL = shellMeta.bounds as { min: number[]; max: number[] };

export const VENUE_BOUNDS = {
  minX: Math.min(SEAT_BOUNDS.minX, SHELL.min[0]),
  maxX: Math.max(SEAT_BOUNDS.maxX, SHELL.max[0]),
  minY: Math.min(SEAT_BOUNDS.minY, SHELL.min[1]),
  maxY: Math.max(SEAT_BOUNDS.maxY, SHELL.max[1]),
  minZ: Math.min(SEAT_BOUNDS.minZ, SHELL.min[2]),
  maxZ: Math.max(SEAT_BOUNDS.maxZ, SHELL.max[2]),
};

export const VENUE_CENTER = {
  x: (VENUE_BOUNDS.minX + VENUE_BOUNDS.maxX) / 2,
  y: (VENUE_BOUNDS.minY + VENUE_BOUNDS.maxY) / 2,
  z: (VENUE_BOUNDS.minZ + VENUE_BOUNDS.maxZ) / 2,
};

export const VENUE_SPAN = {
  x: VENUE_BOUNDS.maxX - VENUE_BOUNDS.minX,
  y: VENUE_BOUNDS.maxY - VENUE_BOUNDS.minY,
  z: VENUE_BOUNDS.maxZ - VENUE_BOUNDS.minZ,
};

function isGroupId(value: string): value is ShellGroupId {
  return value in MATERIALS;
}

function readName(view: DataView, offset: number): { name: string; next: number } {
  const len = view.getUint8(offset);
  let name = '';
  for (let i = 0; i < len; i++) name += String.fromCharCode(view.getUint8(offset + 1 + i));
  return { name, next: offset + 1 + len };
}

function parseArenaShell(buffer: ArrayBuffer): THREE.Mesh[] {
  const bytes = new Uint8Array(buffer);
  if (bytes[0] !== 0x41 || bytes[1] !== 0x43 || bytes[2] !== 0x53 || bytes[3] !== 0x48) {
    throw new Error('arena_shell.bin: bad magic');
  }
  const view = new DataView(buffer);
  let offset = 4;
  const version = view.getUint16(offset, true);
  offset += 2;
  const groupCount = view.getUint16(offset, true);
  offset += 2;
  if (version !== 1) throw new Error(`arena_shell.bin: unsupported version ${version}`);

  const meshes: THREE.Mesh[] = [];
  for (let g = 0; g < groupCount; g++) {
    const named = readName(view, offset);
    offset = named.next;
    const vertexCount = view.getUint32(offset, true);
    offset += 4;
    const indexCount = view.getUint32(offset, true);
    offset += 4;
    const pos = new Float32Array(vertexCount * 3);
    const nrm = new Float32Array(vertexCount * 3);
    const idx = new Uint32Array(indexCount);
    for (let i = 0; i < pos.length; i++, offset += 4) pos[i] = view.getFloat32(offset, true);
    for (let i = 0; i < nrm.length; i++, offset += 4) nrm[i] = view.getFloat32(offset, true);
    for (let i = 0; i < idx.length; i++, offset += 4) idx[i] = view.getUint32(offset, true);
    if (!isGroupId(named.name) || vertexCount === 0 || indexCount < 3) continue;
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));
    geometry.setIndex(new THREE.BufferAttribute(idx, 1));
    geometry.computeBoundingSphere();
    const spec = MATERIALS[named.name];
    const material = new THREE.MeshStandardMaterial({
      color: spec.color,
      roughness: spec.roughness,
      metalness: spec.metalness,
      side: spec.side ?? THREE.FrontSide,
    });
    const mesh = new THREE.Mesh(geometry, material);
    mesh.name = `arena-${named.name}`;
    mesh.frustumCulled = false;
    meshes.push(mesh);
  }
  return meshes;
}

export async function loadArenaShellMeshes(): Promise<THREE.Mesh[]> {
  const response = await fetch(arenaShellUrl());
  if (!response.ok) throw new Error(`arena_shell.bin HTTP ${response.status}`);
  return parseArenaShell(await response.arrayBuffer());
}

export function disposeArenaShellMeshes(meshes: readonly THREE.Mesh[]): void {
  for (const mesh of meshes) {
    mesh.removeFromParent();
    mesh.geometry.dispose();
    (mesh.material as THREE.Material).dispose();
  }
}
