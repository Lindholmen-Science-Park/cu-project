/**
 * Safe wrapper for AppStreamer.stop() and AppStreamer.terminate().
 * The WebRTC library rejects with "There is no stream controller. Please call the setup method."
 * when terminate() is called before connect() has run. This catches and ignores that case.
 * 
 * We call both stop() and terminate() to ensure all pending operations are cancelled,
 * including the library's internal retry queue.
 */
import { AppStreamer } from '@nvidia/omniverse-webrtc-streaming-library';

export function safeTerminateStream(): void {
    // First try stop() which may cancel more aggressively
    try {
        const stopResult = AppStreamer.stop();
        if (stopResult && typeof (stopResult as Promise<unknown>).catch === 'function') {
            (stopResult as Promise<unknown>).catch(() => {
                // ignore - stop may fail if no active stream
            });
        }
    } catch {
        // ignore sync errors
    }
    
    // Then terminate() to clean up the controller
    try {
        const result = AppStreamer.terminate();
        if (result && typeof (result as Promise<unknown>).catch === 'function') {
            (result as Promise<unknown>).catch((err: unknown) => {
                const msg = typeof err === 'object' && err !== null && 'info' in err
                    ? String((err as { info?: string }).info)
                    : String(err);
                if (!msg.includes('stream controller') && !msg.includes('setup method')) {
                    console.warn('[stream] terminate rejected:', err);
                }
            });
        }
    } catch {
        // ignore sync errors
    }
}
