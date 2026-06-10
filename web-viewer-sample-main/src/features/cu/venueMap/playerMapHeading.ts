import { USER_LOCATION_ARROW_SVG_OFFSET_DEG } from '../../streaming/mapMarkers/userLocationArrow';
import type { PlayerPoseSnapshot } from '../bookmarks/lastPlayerPose';
import type { VenueMapTransformConfig } from './venueMapTypes';
import { worldForwardToMapPlaneOffset } from './worldToVenueMap';

type Vec3 = { x: number; y: number; z: number };

function rotateX(v: Vec3, deg: number): Vec3 {
    const r = (deg * Math.PI) / 180;
    const c = Math.cos(r);
    const s = Math.sin(r);
    return { x: v.x, y: v.y * c - v.z * s, z: v.y * s + v.z * c };
}

function rotateY(v: Vec3, deg: number): Vec3 {
    const r = (deg * Math.PI) / 180;
    const c = Math.cos(r);
    const s = Math.sin(r);
    return { x: v.x * c + v.z * s, y: v.y, z: -v.x * s + v.z * c };
}

function rotateZ(v: Vec3, deg: number): Vec3 {
    const r = (deg * Math.PI) / 180;
    const c = Math.cos(r);
    const s = Math.sin(r);
    return { x: v.x * c - v.y * s, y: v.x * s + v.y * c, z: v.z };
}

/**
 * Horizontal look direction in world XZ — matches Kit ``projectables_loop``
 * (cam ∘ body) · (0,0,-1), not the body-only ``playerPose.forward`` vector.
 */
export function poseToWorldHorizontalForward(
    pose: Pick<
        PlayerPoseSnapshot,
        | 'forward'
        | 'bodyRotX'
        | 'bodyRotY'
        | 'bodyRotZ'
        | 'camRotX'
        | 'camRotY'
    >,
): { x: number; z: number } | null {
    let dir: Vec3 = { x: 0, y: 0, z: -1 };
    dir = rotateX(dir, pose.bodyRotX);
    dir = rotateY(dir, pose.bodyRotY);
    dir = rotateZ(dir, pose.bodyRotZ);
    dir = rotateX(dir, pose.camRotX);
    dir = rotateY(dir, pose.camRotY);

    let x = dir.x;
    let z = dir.z;
    const len = Math.hypot(x, z);
    if (len < 1e-6) {
        x = pose.forward.x;
        z = pose.forward.z;
        const fallbackLen = Math.hypot(x, z);
        if (fallbackLen < 1e-6) return null;
        return { x: x / fallbackLen, z: z / fallbackLen };
    }
    return { x: x / len, z: z / len };
}

/**
 * World forward (XZ) → map heading in CSS rotate() convention (0° = up, CW+).
 * Uses the same affine + layout rotation as {@link worldXzToMapFraction}.
 */
export function worldForwardToMapHeadingDeg(
    forwardX: number,
    forwardZ: number,
    config: VenueMapTransformConfig,
): number | null {
    const len = Math.hypot(forwardX, forwardZ);
    if (len < 1e-6) return null;
    const { offsetX, offsetY } = worldForwardToMapPlaneOffset(
        forwardX / len,
        forwardZ / len,
        config,
    );
    const headingRad = Math.atan2(offsetX, -offsetY);
    return (headingRad * 180) / Math.PI;
}

export function poseToMapHeadingDeg(
    pose: PlayerPoseSnapshot,
    config: VenueMapTransformConfig,
): number | null {
    const forward = poseToWorldHorizontalForward(pose);
    if (!forward) return null;
    return worldForwardToMapHeadingDeg(forward.x, forward.z, config);
}

export function mapHeadingToCssRotation(headingDeg: number): number {
    return headingDeg + USER_LOCATION_ARROW_SVG_OFFSET_DEG;
}
