/** Kit `pinTeleport` — world-coordinate teleport (bookmarks, bird-eye ad-hoc pins). */

export type SceneVec3 = { x: number; y: number; z: number };

export interface PinTeleportPayloadOptions {
    /** Bird-eye ad-hoc pins only — Kit snaps Y to walkable navmesh. Bookmarks omit this. */
    snapToGround?: boolean;
    /** Restore saved body + camera rotation (bookmarks). */
    restoreFpView?: boolean;
    bodyRotX?: number;
    bodyRotY?: number;
    bodyRotZ?: number;
    camRotX?: number;
    camRotY?: number;
    worldBodyYawDeg?: number;
}

export function buildPinTeleportPayload(
    worldPos: SceneVec3,
    options: PinTeleportPayloadOptions = {},
): Record<string, unknown> {
    const payload: Record<string, unknown> = {
        x: worldPos.x,
        y: worldPos.y,
        z: worldPos.z,
        viewType: 'firstPerson',
    };
    if (options.snapToGround) {
        payload.snapToGround = true;
    }
    if (options.restoreFpView) {
        payload.restoreFpView = true;
        payload.bodyRotX = options.bodyRotX ?? 0;
        payload.bodyRotY = options.bodyRotY ?? 0;
        payload.bodyRotZ = options.bodyRotZ ?? 0;
        payload.camRotX = options.camRotX ?? 0;
        payload.camRotY = options.camRotY ?? 0;
    } else if (options.worldBodyYawDeg != null && Number.isFinite(options.worldBodyYawDeg)) {
        payload.worldBodyYawDeg = options.worldBodyYawDeg;
    }
    return payload;
}
