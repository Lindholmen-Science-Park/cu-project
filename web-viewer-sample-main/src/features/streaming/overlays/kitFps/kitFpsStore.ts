export type KitFpsSample = {
    fps: number;
    dtAvgMs: number;
    dtWall: number;
};

let sample: KitFpsSample | null = null;
const listeners = new Set<() => void>();

export function setKitFpsSample(next: KitFpsSample | null): void {
    sample = next;
    listeners.forEach((cb) => cb());
}

export function getKitFpsSample(): KitFpsSample | null {
    return sample;
}

export function subscribeKitFps(onStoreChange: () => void): () => void {
    listeners.add(onStoreChange);
    return () => {
        listeners.delete(onStoreChange);
    };
}
