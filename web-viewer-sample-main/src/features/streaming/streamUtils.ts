/**
 * Safe wrapper for AppStreamer.terminate().
 * The WebRTC library rejects with "There is no stream controller. Please call the setup method."
 * when terminate() is called before connect() has run. This catches and ignores that case.
 */
import { AppStreamer } from '@nvidia/omniverse-webrtc-streaming-library';

export function safeTerminateStream(): void {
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
