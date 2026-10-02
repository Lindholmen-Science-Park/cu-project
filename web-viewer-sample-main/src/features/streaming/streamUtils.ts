/**
 * Safe wrapper for AppStreamer.stop() and AppStreamer.terminate().
 *
 * The library's stop() sets _disconnectStatus=1 and returns immediately with
 * status 'inProgress'. terminate() then checks _disconnectStatus !== 0 and
 * throws "Stream is already stopping", so _terminateStream() never runs and
 * _ragnarokApp stays alive. The next connect() finds _ragnarokApp and returns
 * "Stream already connected" without establishing a real WebRTC connection.
 *
 * After the fire-and-forget stop/terminate, we force-clear the library's
 * internal state so the next connect() always starts clean.
 */
import { AppStreamer } from '@nvidia/omniverse-webrtc-streaming-library';

/** Dispatched when the user confirms leaving AccessCity. */
export const CU_LEAVE_ACCESSCITY_EVENT = 'cu-leave-accesscity';

/** Intentional leave — AppStream must not treat the stop as an unexpected drop. */
let userLeaveRequested = false;

export function isUserLeaveRequested(): boolean {
    return userLeaveRequested;
}

/** Tear down the WebRTC client and keep it down. Remote session destroy stays in App. */
export function requestUserLeaveStream(): void {
    userLeaveRequested = true;
    safeTerminateStream();
}

type BrokerConfig = {
    brokerApiEndpoint?: string;
    landingUrl?: string;
};

/** Hand an AWS viewer session back to the warm pool, then leave the viewer page. */
export async function releaseAwsSessionToWarmPool(): Promise<void> {
    if (typeof window === 'undefined') return;
    const params = new URLSearchParams(window.location.search);
    const sessionId = params.get('sessionId')?.trim() || '';
    const connectionToken = params.get('connectionToken')?.trim() || '';
    if (!sessionId || !connectionToken) return;

    let broker = params.get('broker')?.trim() || '';
    let landingUrl = '';
    if (!broker) {
        try {
            const response = await fetch('/broker.json', { cache: 'no-store' });
            if (response.ok) {
                const config = await response.json() as BrokerConfig;
                broker = String(config.brokerApiEndpoint || '').trim();
                landingUrl = String(config.landingUrl || '').trim();
            }
        } catch {
            broker = '';
        }
    }
    if (!broker) return;

    const url = new URL(`${broker.replace(/\/+$/, '')}/sessions/${encodeURIComponent(sessionId)}/release`);
    url.searchParams.set('connectionToken', connectionToken);
    try {
        await fetch(url.toString(), { method: 'POST' });
    } catch (error) {
        console.warn('Failed to return the stream worker to the warm pool:', error);
    }

    if (!landingUrl) {
        try {
            const response = await fetch('/broker.json', { cache: 'no-store' });
            if (response.ok) {
                const config = await response.json() as BrokerConfig;
                landingUrl = String(config.landingUrl || '').trim();
            }
        } catch {
            landingUrl = '';
        }
    }
    if (landingUrl) {
        window.location.replace(landingUrl);
    }
}

export function safeTerminateStream(): void {
    try {
        const r = AppStreamer.stop();
        if (r && typeof (r as Promise<unknown>).catch === 'function') {
            (r as Promise<unknown>).catch(() => {});
        }
    } catch {}

    try {
        const r = AppStreamer.terminate();
        if (r && typeof (r as Promise<unknown>).catch === 'function') {
            (r as Promise<unknown>).catch(() => {});
        }
    } catch {}

    // Force-clear internal state so the next connect() creates a fresh instance.
    try {
        const stream = (AppStreamer as any)._stream;
        if (stream && stream._ragnarokApp) {
            try { stream._ragnarokApp.destroy(); } catch {}
            stream._ragnarokApp = null;
        }
    } catch {}
    try { (AppStreamer as any)._stream = null; } catch {}
    try { (AppStreamer as any)._disconnectStatus = 0; } catch {}
    try { (AppStreamer as any)._streamStatus = 0; } catch {}
}
