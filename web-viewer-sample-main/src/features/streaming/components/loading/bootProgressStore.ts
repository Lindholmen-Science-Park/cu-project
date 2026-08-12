/** Monotonic high-water for the full boot sequence (WebRTC + Kit scene load). */
let bootHighWater = 0;

export function monotonicBootProgress(value: number): number {
    bootHighWater = Math.max(bootHighWater, value);
    return bootHighWater;
}

export function resetBootProgress(): void {
    bootHighWater = 0;
}
