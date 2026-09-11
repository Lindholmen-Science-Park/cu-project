import type { Object3D } from 'three';

type DropInViewer = Object3D & {
  addSplatScene: (path: string, options?: { showLoadingUI?: boolean }) => Promise<unknown>;
  viewer?: { dispose?: () => void };
  dispose?: () => void;
};

export function foyerSplatUrl(): string {
  return String(import.meta.env.VITE_FOYER_SPLAT_URL ?? '').trim();
}

/** Loads a splat behind the seat bowl. Missing/404 → no-op dispose. */
export async function attachFoyerSplat(parent: Object3D, url: string): Promise<() => void> {
  const { DropInViewer } = await import('@mkkellogg/gaussian-splats-3d');
  const viewer = new DropInViewer({
    gpuAcceleratedSort: true,
    sharedMemoryForWorkers: false,
    showLoadingUI: false,
  }) as DropInViewer;
  parent.add(viewer);
  try {
    await viewer.addSplatScene(url, { showLoadingUI: false });
  } catch {
    parent.remove(viewer);
    viewer.dispose?.();
    viewer.viewer?.dispose?.();
    return () => undefined;
  }
  return () => {
    parent.remove(viewer);
    viewer.dispose?.();
    viewer.viewer?.dispose?.();
  };
}
