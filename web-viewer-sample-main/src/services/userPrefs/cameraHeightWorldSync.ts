/** Block Kit `worldStateSync` from overwriting React until stored height is pushed. */
let deferCameraHeightWorldSync = true;

export function resetCameraHeightWorldSyncDeferral(): void {
    deferCameraHeightWorldSync = true;
}

export function shouldDeferCameraHeightWorldSync(): boolean {
    return deferCameraHeightWorldSync;
}

export function markCameraHeightWorldSyncApplied(): void {
    deferCameraHeightWorldSync = false;
}
