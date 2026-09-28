/**
 * Loading UI for streaming boot, in-session quick loaders, and progress mapping.
 *
 * Entry points:
 * - `BootLoadingOverlay` — initial WebRTC + Kit scene boot (StreamOnlyWindow)
 * - `CuSearchLoadingOverlays` — toilet/quiet POI list + get-directions loaders
 * - `ResolutionAdjustingOverlay` — viewport resize stream reconnect
 * - `loadingProgress` — boot bar + view-transition progress helpers
 */

export { default as BootLoadingOverlay } from './BootLoadingOverlay';
export { default as CuSearchLoadingOverlays } from './overlays/CuSearchLoadingOverlays';
export { default as ResolutionAdjustingOverlay } from './ResolutionAdjustingOverlay';
export { default as LoadingScreen } from './LoadingScreen';
export type { LoadingScreenProps } from './LoadingScreen';
export { default as QuickLoadingOverlay } from './QuickLoadingOverlay';
export type { QuickLoadingOverlayProps } from './QuickLoadingOverlay';
export { default as PanelQuickLoadingOverlay } from './PanelQuickLoadingOverlay';
export type { PanelQuickLoadingOverlayProps } from './PanelQuickLoadingOverlay';
export { LOADER_COMPLETE_HOLD_MS, useLoaderSession } from './useLoaderSession';
export { useProgressDriftToward } from './useProgressDriftToward';
export { default as LoadingSpinner } from './LoadingSpinner';
export { default as LoadingFooter } from './LoadingFooter';
export {
    subscribeDirectionsLoading,
    getDirectionsLoadingSnapshot,
    setDirectionsLoaderVisible,
} from './directionsLoaderVisibility';
export {
    beginDirectionsCover,
    endDirectionsCover,
} from './directionsCoverRequest';
