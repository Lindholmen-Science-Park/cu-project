/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 */

export const STREAM_CONNECTIVITY_TIMEOUT_MS = 65000;
export const CONNECT_TIMEOUT_MS = 75000;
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
export function getAlignedResolution(vpWidth: number, vpHeight: number): { width: number; height: number } {
    const MIN_W = 640;
    const MAX_W = 1920;
    const MAX_H = 1440;
    const ar = vpHeight / vpWidth;

    const scale = Math.min(MAX_W / vpWidth, MAX_H / vpHeight, 1.0);
    const w = Math.max(Math.floor((vpWidth * scale) / 32) * 32, MIN_W);
    const h = Math.round((w * ar) / 16) * 16;
    return { width: w, height: h };
}
