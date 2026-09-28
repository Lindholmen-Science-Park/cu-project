export type ContentRect = { left: number; top: number; width: number; height: number };

/** Benign Kit vs stream height skew when widths match (16px encoder steps + reconnect lag). */
const MAX_HEIGHT_SKEW_WHEN_WIDTH_MATCHES_PX = 48;

/** True when Kit projector viewport matches the decoded WebRTC frame size (±tolerance). */
export function kitViewportMatchesStreamPixels(
  kitViewport: { width: number; height: number } | null | undefined,
  streamPixels: { width: number; height: number } | null | undefined,
  tolerancePx = 2,
): boolean {
  if (!kitViewport?.width || !kitViewport?.height || !streamPixels?.width || !streamPixels?.height) {
    return false;
  }
  const widthOk = Math.abs(kitViewport.width - streamPixels.width) <= tolerancePx;
  if (!widthOk) return false;
  // Height is 16-aligned in getAlignedResolution(); Kit carb settings can trail
  // decoded videoHeight by one step after a narrow-width resize reconnect.
  const heightTolerance = Math.max(tolerancePx, MAX_HEIGHT_SKEW_WHEN_WIDTH_MATCHES_PX);
  return Math.abs(kitViewport.height - streamPixels.height) <= heightTolerance;
}

/**
 * Compute the actual content rectangle of a video element using object-fit: cover math.
 * The video fills the element and overflows on one axis; the returned rect extends
 * beyond the element bounds so Kit viewport pixel coords map correctly.
 */
export function computeVideoContentRect(video: HTMLVideoElement): ContentRect | null {
    const rect = video.getBoundingClientRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) return null;

    const videoW = video.videoWidth;
    const videoH = video.videoHeight;
    if (!videoW || !videoH) return null;
    const elementAspect = rect.width / rect.height;
    const videoAspect = videoW / videoH;

    let contentLeft = rect.left;
    let contentTop = rect.top;
    let contentWidth = rect.width;
    let contentHeight = rect.height;

    if (elementAspect > videoAspect) {
        contentHeight = rect.width / videoAspect;
        contentTop = rect.top - (contentHeight - rect.height) / 2;
    } else if (elementAspect < videoAspect) {
        contentWidth = rect.height * videoAspect;
        contentLeft = rect.left - (contentWidth - rect.width) / 2;
    }

    return { left: contentLeft, top: contentTop, width: contentWidth, height: contentHeight };
}

/** Clamp a viewport client point to the video content rect (object-fit: cover). */
export function clampClientPointToContentRect(
    rect: ContentRect,
    clientX: number,
    clientY: number,
): { x: number; y: number } {
    const x = Math.min(Math.max(clientX, rect.left), rect.left + rect.width);
    const y = Math.min(Math.max(clientY, rect.top), rect.top + rect.height);
    return { x, y };
}

/** Map a viewport client point inside the content rect to NDC (−1…1). */
export function clientPointToNdc(
    rect: ContentRect,
    clientX: number,
    clientY: number,
): { ndcX: number; ndcY: number } {
    const { x, y } = clampClientPointToContentRect(rect, clientX, clientY);
    const xInVideo = x - rect.left;
    const yInVideo = y - rect.top;
    return {
        ndcX: (xInVideo / rect.width) * 2 - 1,
        ndcY: 1 - (yInVideo / rect.height) * 2,
    };
}

export function contentRectCenter(rect: ContentRect): { x: number; y: number } {
    return {
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 2,
    };
}

/** Map a client point on `#remote-video` to Kit NDC, or null if the video has no frame. */
export function clientPointToStreamNdc(
    video: HTMLVideoElement,
    clientX: number,
    clientY: number,
): { ndcX: number; ndcY: number } | null {
    const rect = computeVideoContentRect(video);
    if (!rect) return null;
    return clientPointToNdc(rect, clientX, clientY);
}

export function getRemoteVideo(): HTMLVideoElement | null {
    return document.getElementById('remote-video') as HTMLVideoElement | null;
}

/** Map a client point on an overlay host to NDC (−1…1). */
export function clientPointToElementNdc(
    el: HTMLElement,
    clientX: number,
    clientY: number,
): { ndcX: number; ndcY: number } | null {
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return null;
    return clientPointToNdc(
        { left: r.left, top: r.top, width: r.width, height: r.height },
        clientX,
        clientY,
    );
}
