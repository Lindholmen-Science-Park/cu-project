/**
 * FOV look-grab: keep a world direction under the live NDC (same idea as
 * Kit first-person world-grab). Used by the 360° sphere and by spatial-sound
 * Omnitone yaw. Kit stream look is `worldGrabGestures.ts`.
 */

export type LookPose = { yawDeg: number; pitchDeg: number };
export type LookProjection = { tanH: number; tanV: number };
export type NdcPoint = { ndcX: number; ndcY: number };
export type Vec3 = { x: number; y: number; z: number };

export const LOOK_PITCH_MIN = -89;
export const LOOK_PITCH_MAX = 89;

/** 360° sphere — grab-and-pull (drag right → look left). */
export const LOOK_GRAB_SPHERE: LockLookOptions = { yawSign: -1, lockPitch: false };
/** Spatial-sound Omnitone — Kit yaw sign, pitch locked (horizontal FOA). */
export const LOOK_GRAB_STREAM_YAW: LockLookOptions = { yawSign: 1, lockPitch: true };

type LockLookOptions = {
    yawSign: number;
    lockPitch: boolean;
};

const LOCK_ITERS = 4;
const ERR_EPS = 1e-4;
/** Authored first-person vfov (`first_person_camera.usda` + USD default apertures). */
const FP_VFOV_DEG = 45.66;
/** Kit `ResolutionService` portrait cap. */
const PORTRAIT_VFOV_CAP_DEG = 55;

function degToRad(d: number): number {
    return (d * Math.PI) / 180;
}

function radToDeg(r: number): number {
    return (r * 180) / Math.PI;
}

function clampPitch(p: number): number {
    return Math.max(LOOK_PITCH_MIN, Math.min(LOOK_PITCH_MAX, p));
}

function lookBasis(yawDeg: number, pitchDeg: number): {
    forward: Vec3;
    right: Vec3;
    up: Vec3;
} {
    const y = degToRad(yawDeg);
    const p = degToRad(pitchDeg);
    const cy = Math.cos(y);
    const sy = Math.sin(y);
    const cp = Math.cos(p);
    const sp = Math.sin(p);
    const forward: Vec3 = { x: sy * cp, y: sp, z: -cy * cp };
    const right: Vec3 = { x: cy, y: 0, z: sy };
    const up: Vec3 = {
        x: right.y * forward.z - right.z * forward.y,
        y: right.z * forward.x - right.x * forward.z,
        z: right.x * forward.y - right.y * forward.x,
    };
    return { forward, right, up };
}

function dot(a: Vec3, b: Vec3): number {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

function ndcToWorldDir(
    ndc: NdcPoint,
    pose: LookPose,
    proj: LookProjection,
): Vec3 {
    const { forward, right, up } = lookBasis(pose.yawDeg, pose.pitchDeg);
    let lx = ndc.ndcX * proj.tanH;
    let ly = ndc.ndcY * proj.tanV;
    let lz = -1;
    const len = Math.hypot(lx, ly, lz) || 1;
    lx /= len;
    ly /= len;
    lz /= len;
    return {
        x: right.x * lx + up.x * ly - forward.x * lz,
        y: right.y * lx + up.y * ly - forward.y * lz,
        z: right.z * lx + up.z * ly - forward.z * lz,
    };
}

function worldDirToNdc(
    dir: Vec3,
    pose: LookPose,
    proj: LookProjection,
): NdcPoint | null {
    const { forward, right, up } = lookBasis(pose.yawDeg, pose.pitchDeg);
    const lx = dot(dir, right);
    const ly = dot(dir, up);
    const lz = -dot(dir, forward);
    if (lz >= -1e-6) return null;
    const depth = -lz;
    if (proj.tanH <= 1e-8 || proj.tanV <= 1e-8) return null;
    return { ndcX: lx / (depth * proj.tanH), ndcY: ly / (depth * proj.tanV) };
}

function lockLookToNdc(
    grabDir: Vec3,
    liveNdc: NdcPoint,
    pose: LookPose,
    proj: LookProjection,
    options: LockLookOptions,
): LookPose {
    let yawDeg = pose.yawDeg;
    let pitchDeg = pose.pitchDeg;
    for (let i = 0; i < LOCK_ITERS; i += 1) {
        const cur = worldDirToNdc(grabDir, { yawDeg, pitchDeg }, proj);
        if (!cur) break;
        const errX = liveNdc.ndcX - cur.ndcX;
        const errY = liveNdc.ndcY - cur.ndcY;
        if (Math.abs(errX) < ERR_EPS && Math.abs(errY) < ERR_EPS) break;
        yawDeg += options.yawSign * radToDeg(Math.atan(errX * proj.tanH));
        if (!options.lockPitch) {
            pitchDeg = clampPitch(pitchDeg - radToDeg(Math.atan(errY * proj.tanV)));
        }
    }
    return { yawDeg, pitchDeg };
}

/** Vertical FOV (degrees) + aspect → tan of half-angles. */
export function tanHalfFov(vfovDeg: number, aspect: number): LookProjection {
    const tanV = Math.tan(degToRad(vfovDeg) * 0.5);
    return { tanH: tanV * Math.max(aspect, 1e-6), tanV };
}

/** Approximate Kit first-person projection from the stream video frame. */
export function streamLookProjection(video: HTMLVideoElement): LookProjection | null {
    const w = video.videoWidth || video.clientWidth;
    const h = video.videoHeight || video.clientHeight;
    if (w <= 0 || h <= 0) return null;
    const aspect = w / h;
    return tanHalfFov(aspect < 1 ? PORTRAIT_VFOV_CAP_DEG : FP_VFOV_DEG, aspect);
}

/** One grab: begin at pointer-down NDC, move keeps that direction under the live NDC. */
export class LookGrabSession {
    private grabDir: Vec3 | null = null;

    constructor(private readonly options: LockLookOptions) {}

    get isActive(): boolean {
        return this.grabDir !== null;
    }

    begin(ndc: NdcPoint, pose: LookPose, proj: LookProjection | null): boolean {
        if (!proj) {
            this.grabDir = null;
            return false;
        }
        this.grabDir = ndcToWorldDir(ndc, pose, proj);
        return true;
    }

    move(ndc: NdcPoint, pose: LookPose, proj: LookProjection | null): LookPose | null {
        if (!this.grabDir || !proj) return null;
        return lockLookToNdc(this.grabDir, ndc, pose, proj, this.options);
    }

    end(): void {
        this.grabDir = null;
    }
}
