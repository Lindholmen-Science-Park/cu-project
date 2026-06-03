import type { Vec3 } from './bookmarkTypes';

export interface PlayerPoseSnapshot {
    pos: Vec3;
    forward: Vec3;
    bodyRotX: number;
    bodyRotY: number;
    bodyRotZ: number;
    camRotX: number;
    camRotY: number;
}

let lastSnapshot: PlayerPoseSnapshot | null = null;

function vec3FromArray(arr: readonly number[] | number[]): Vec3 | undefined {
    if (!Array.isArray(arr) || arr.length < 3) return undefined;
    const x = Number(arr[0]);
    const y = Number(arr[1]);
    const z = Number(arr[2]);
    if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) return undefined;
    return { x, y, z };
}

function finiteRot(value: unknown, fallback = 0): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

/** Updated from Kit ``playerPose`` stream (~20 Hz) — same source as ambient audio. */
export function setLastPlayerPoseFromKit(payload: {
    pos: readonly number[] | number[];
    forward: readonly number[] | number[];
    bodyRotX?: unknown;
    bodyRotY?: unknown;
    bodyRotZ?: unknown;
    camRotX?: unknown;
    camRotY?: unknown;
}): void {
    const pos = vec3FromArray(payload.pos);
    const forward = vec3FromArray(payload.forward);
    if (!pos || !forward) return;
    lastSnapshot = {
        pos,
        forward,
        bodyRotX: finiteRot(payload.bodyRotX),
        bodyRotY: finiteRot(payload.bodyRotY),
        bodyRotZ: finiteRot(payload.bodyRotZ),
        camRotX: finiteRot(payload.camRotX),
        camRotY: finiteRot(payload.camRotY),
    };
}

export function getLastPlayerPoseSnapshot(): PlayerPoseSnapshot | undefined {
    return lastSnapshot ?? undefined;
}
