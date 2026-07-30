const MAX_WIDTH = 320;
const JPEG_QUALITY = 0.72;

/**
 * Captures a small JPEG from the WebRTC stream (no CU HTML chrome).
 * Returns undefined if the video is not ready or encoding fails.
 */
export function captureStreamThumbnail(): string | undefined {
    if (typeof document === 'undefined') return undefined;
    const video = document.getElementById('remote-video') as HTMLVideoElement | null;
    if (!video || video.readyState < 2 || video.videoWidth <= 0 || video.videoHeight <= 0) {
        return undefined;
    }

    try {
        const srcW = video.videoWidth;
        const srcH = video.videoHeight;
        const scale = Math.min(1, MAX_WIDTH / srcW);
        const w = Math.max(1, Math.round(srcW * scale));
        const h = Math.max(1, Math.round(srcH * scale));

        const canvas = document.createElement('canvas');
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        if (!ctx) return undefined;
        ctx.drawImage(video, 0, 0, w, h);
        return canvas.toDataURL('image/jpeg', JPEG_QUALITY);
    } catch {
        return undefined;
    }
}
