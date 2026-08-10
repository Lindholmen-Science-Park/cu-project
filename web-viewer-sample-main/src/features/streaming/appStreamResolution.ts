/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */

export const CONNECT_TIMEOUT_MS = 15000;
export const MAX_CONNECT_RETRIES = 3;
export const ORIENTATION_DEBOUNCE_MS = 500;
export const RESIZE_RECONNECT_COOLDOWN_MS = 8000;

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

export function shouldProxySignaling(): boolean {
    if (typeof window === 'undefined') return false;
    const h = window.location.hostname;
    return window.location.protocol === 'https:' && h !== 'localhost' && h !== '127.0.0.1';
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
