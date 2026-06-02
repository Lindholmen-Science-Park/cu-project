import type { Vec3 } from './bookmarkTypes';

let lastPose: Vec3 | null = null;

export function setLastPlayerPose(pos: readonly [number, number, number] | number[]): void {
    if (!Array.isArray(pos) || pos.length < 3) return;
    const x = Number(pos[0]);
    const y = Number(pos[1]);
    const z = Number(pos[2]);
    if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) return;
    lastPose = { x, y, z };
}

export function getLastPlayerPose(): Vec3 | undefined {
    return lastPose ?? undefined;
}
