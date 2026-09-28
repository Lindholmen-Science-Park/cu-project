/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */

export const CONNECT_TIMEOUT_MS = 15000;
export const IOS_CONNECT_TIMEOUT_MS = 45000;
export const MAX_CONNECT_RETRIES = 3;
export const IOS_MAX_CONNECT_RETRIES = 5;
/** Extra retries when reconnecting after a prior NVST session (Kit often stays BUSY briefly). */
export const POST_DISCONNECT_MAX_CONNECT_RETRIES = 8;
export const ORIENTATION_DEBOUNCE_MS = 500;
export const RESIZE_RECONNECT_COOLDOWN_MS = 8000;
/**
 * Kit livestream is single-client. After stop/disconnect NVST can report NVST_R_BUSY
 * until the previous slot is released — wait before the first reconnect attempt.
 */
export const POST_DISCONNECT_CONNECT_DELAY_MS = 5000;

export function getEffectiveServer(configServer: string): string {
    if (typeof window === 'undefined') return configServer;
    const h = window.location.hostname;
    if (h === 'localhost' || h === '127.0.0.1') return configServer;
    return h;
}

export function getQueryStreamServer(): string {
    if (typeof window === 'undefined') return '';
    return new URLSearchParams(window.location.search).get('server')?.trim() || '';
}

/** AWS workers listen on UDP 47998; office DNAT uses 49101. */
export function getQueryMediaPort(): number | null {
    if (typeof window === 'undefined') return null;
    const raw = new URLSearchParams(window.location.search).get('mediaPort')?.trim();
    if (!raw) return null;
    const n = Number(raw);
    return Number.isFinite(n) && n > 0 ? n : null;
}

export function getQuerySessionLease(): { sessionId: string; generation: string; connectionToken: string } {
    if (typeof window === 'undefined') {
        return { sessionId: '', generation: '', connectionToken: '' };
    }
    const params = new URLSearchParams(window.location.search);
    return {
        sessionId: params.get('sessionId')?.trim() || '',
        generation: params.get('generation')?.trim() || '',
        connectionToken: params.get('connectionToken')?.trim() || '',
    };
}

export function buildSignalingPath(server: string, signalingPort: number): string {
    const lease = getQuerySessionLease();
    const basePath = `/signaling/${encodeURIComponent(server)}/${signalingPort}`;
    if (!lease.sessionId || !lease.generation || !lease.connectionToken) {
        return basePath;
    }
    return `${basePath}/${encodeURIComponent(lease.sessionId)}/${encodeURIComponent(lease.generation)}/${encodeURIComponent(lease.connectionToken)}`;
}

/** True when the page is on public HTTPS — use WSS :443 + /signaling/... via reverse proxy. */
export function shouldProxySignaling(): boolean {
    if (typeof window === 'undefined') return false;
    const h = window.location.hostname;
    return window.location.protocol === 'https:' && h !== 'localhost' && h !== '127.0.0.1';
}

/** iPhone, iPad, iPod, or iPadOS reporting as Mac with touch. */
export function isIosTouchDevice(): boolean {
    if (typeof navigator === 'undefined') return false;
    const ua = navigator.userAgent;
    if (/iPad|iPhone|iPod/.test(ua)) return true;
    return navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1;
}

/** Parse major iOS/iPadOS version from Safari UA (null when unknown). */
export function getIosMajorVersion(): number | null {
    if (typeof navigator === 'undefined') return null;
    const ua = navigator.userAgent;
    const ipadosMatch = ua.match(/iPadOS (\d+)/);
    if (ipadosMatch) return parseInt(ipadosMatch[1], 10);
    const osMatch = ua.match(/(?:iPhone OS|iPad OS|CPU OS|OS) (\d+)[_.]/);
    if (osMatch) return parseInt(osMatch[1], 10);
    if (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1) {
        const ver = ua.match(/Version\/(\d+)/);
        if (ver) return parseInt(ver[1], 10);
    }
    return null;
}

/**
 * iOS 18+ Safari rejects many NVST High-profile streams above H.264 Level 3.1
 * (1280×720 @ 30 fps). Older iOS / desktop / Android tolerate higher connect sizes.
 */
export function isNewerIosSafari(): boolean {
    if (!isIosTouchDevice()) return false;
    const major = getIosMajorVersion();
    return major != null && major >= 18;
}

/** Fixed connect size for iOS 18+ — avoids odd aligned dims that can break NVST on Safari. */
export const IOS_SAFARI_CONNECT_W = 1280;
export const IOS_SAFARI_CONNECT_H = 720;

/** NVST connect fps — 30 on iOS 18+ (24 broke NVST connect; 60 exceeds L3.1 decode budget). */
export function streamConnectFps(): number {
    return isNewerIosSafari() ? 30 : 60;
}

/** Mobile Safari WebRTC over internet often needs longer than 15s. */
export function connectTimeoutMs(): number {
    return isNewerIosSafari() ? IOS_CONNECT_TIMEOUT_MS : CONNECT_TIMEOUT_MS;
}

export function maxConnectRetries(afterDisconnect = false): number {
    if (afterDisconnect) return POST_DISCONNECT_MAX_CONNECT_RETRIES;
    return isNewerIosSafari() ? IOS_MAX_CONNECT_RETRIES : MAX_CONNECT_RETRIES;
}

/**
 * Delay before AppStreamer.connect. After a prior disconnect/reconnectNonce bump,
 * give Kit time to release the single NVST client slot (avoids ICE fail + NVST_R_BUSY).
 */
export function connectBackoffMs(reconnectNonce: number, retryCount: number): number {
    if (reconnectNonce > 0 || retryCount > 0) {
        const base = POST_DISCONNECT_CONNECT_DELAY_MS * Math.pow(1.5, retryCount);
        return Math.min(Math.round(base), 25000);
    }
    return Math.min(1000 * Math.pow(2, retryCount), 5000);
}

export function formatIosStreamConnectStatus(res: { width: number; height: number }): string {
    return `iOS stream ${res.width}x${res.height} @ ${streamConnectFps()}fps`;
}

// Compute an encoder-safe resolution that preserves the viewport's aspect ratio.
// Width is 32-aligned, height is 16-aligned — satisfies NVENC macroblock constraints.
// Clamped to 640×360 – 1920×1440 (see resolution-streaming.mdc).
export function getAlignedResolution(vpWidth: number, vpHeight: number): { width: number; height: number } {
    const MIN_W = 640;
    const MIN_H = 360;
    const MAX_W = 1920;
    const MAX_H = 1440;
    const ar = vpHeight / vpWidth;

    const scale = Math.min(MAX_W / vpWidth, MAX_H / vpHeight, 1.0);
    let w = Math.max(Math.floor((vpWidth * scale) / 32) * 32, MIN_W);
    let h = Math.round((w * ar) / 16) * 16;

    // MIN_W can push height past MAX_H on tall narrow viewports (e.g. 315×1010 → 640×2048
    // without this clamp). Kit caps at MAX_H; a taller connect size leaves projectables
    // viewport ≠ decoded stream and bird-eye map pins stay hidden. object-fit: cover
    // already crops the slight aspect mismatch on the display.
    if (h > MAX_H) {
        h = Math.floor(MAX_H / 16) * 16;
    }
    if (h < MIN_H) {
        h = Math.ceil(MIN_H / 16) * 16;
    }
    w = Math.min(Math.max(w, MIN_W), MAX_W);

    return { width: w, height: h };
}

/** Viewport → encoder connect size; iOS 18+ uses a fixed 1280×720 (H.264 L3.1). */
export function getStreamConnectResolution(vpWidth: number, vpHeight: number): { width: number; height: number } {
    if (!isNewerIosSafari()) return getAlignedResolution(vpWidth, vpHeight);
    const fixed = { width: IOS_SAFARI_CONNECT_W, height: IOS_SAFARI_CONNECT_H };
    const aligned = getAlignedResolution(vpWidth, vpHeight);
    console.info(
        `[stream] iOS Safari compat: ${aligned.width}x${aligned.height} `
        + `-> ${fixed.width}x${fixed.height} @ ${streamConnectFps()}fps (iPadOS/iOS ${getIosMajorVersion() ?? '?'})`,
    );
    return fixed;
}
