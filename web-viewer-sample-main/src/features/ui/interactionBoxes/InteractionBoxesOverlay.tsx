import React, { useEffect, useMemo, useRef, useState } from 'react';
import './InteractionBoxesOverlay.css';

type ScreenPt = { x: number; y: number };
type ViewportSize = { width: number; height: number };

export type UiInteractionBoxesUpdate = {
  timestampMs: number;
  viewport: ViewportSize | null;
  items: Array<{
    id: string;
    path: string;
    world: { x: number; y: number; z: number };
    screen: ScreenPt | null;
    inView: boolean;
    ui?: {
      title?: string;
      subtitle?: string;
      body?: string;
      severity?: 'info' | 'warning' | 'critical' | string;
    };
  }>;
};

type ContentRect = { left: number; top: number; width: number; height: number };

function computeVideoContentRect(video: HTMLVideoElement): ContentRect | null {
  const rect = video.getBoundingClientRect();
  if (!rect || rect.width <= 0 || rect.height <= 0) return null;

  const videoW = video.videoWidth || 1920;
  const videoH = video.videoHeight || 1080;
  const elementAspect = rect.width / rect.height;
  const videoAspect = videoW / videoH;

  let contentLeft = rect.left;
  let contentTop = rect.top;
  let contentWidth = rect.width;
  let contentHeight = rect.height;

  // Matches AppStream.tsx click handling (objectFit: 'contain')
  if (elementAspect > videoAspect) {
    // Bars left/right
    contentWidth = rect.height * videoAspect;
    contentLeft = rect.left + (rect.width - contentWidth) / 2;
  } else if (elementAspect < videoAspect) {
    // Bars top/bottom
    contentHeight = rect.width / videoAspect;
    contentTop = rect.top + (rect.height - contentHeight) / 2;
  }

  return { left: contentLeft, top: contentTop, width: contentWidth, height: contentHeight };
}

export const InteractionBoxesOverlay: React.FC<{
  update: UiInteractionBoxesUpdate | null;
  videoElementId?: string;
}> = ({ update, videoElementId = 'remote-video' }) => {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const [contentRect, setContentRect] = useState<ContentRect | null>(null);

  useEffect(() => {
    const video = document.getElementById(videoElementId) as HTMLVideoElement | null;
    if (!video) return;

    let raf = 0;
    const refresh = () => {
      try {
        setContentRect(computeVideoContentRect(video));
      } catch {
        setContentRect(null);
      }
    };

    const onResize = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(refresh);
    };

    // Initial and when metadata changes
    refresh();
    window.addEventListener('resize', onResize);
    video.addEventListener('loadedmetadata', onResize);
    video.addEventListener('resize', onResize as any);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', onResize);
      video.removeEventListener('loadedmetadata', onResize);
      video.removeEventListener('resize', onResize as any);
    };
  }, [videoElementId]);

  // Also refresh when new data arrives (covers layout shifts without resize events)
  useEffect(() => {
    if (!update) return;
    const video = document.getElementById(videoElementId) as HTMLVideoElement | null;
    if (!video) return;
    try {
      setContentRect(computeVideoContentRect(video));
    } catch {
      // ignore
    }
  }, [update?.timestampMs, videoElementId]);

  const cards = useMemo(() => {
    const viewport = update?.viewport;
    if (!update || !viewport || !contentRect) return [];

    const rootRect = rootRef.current?.getBoundingClientRect() ?? { left: 0, top: 0 };

    return update.items
      .filter((it) => it.inView && it.screen && viewport.width > 0 && viewport.height > 0)
      .map((it) => {
        const scr = it.screen as ScreenPt;
        const xClient = contentRect.left + (scr.x / viewport.width) * contentRect.width;
        const yClient = contentRect.top + (scr.y / viewport.height) * contentRect.height;

        const x = xClient - rootRect.left;
        const y = yClient - rootRect.top;

        const ui = it.ui || {};
        const severity = (ui.severity || 'info') as string;
        return {
          key: it.path || it.id,
          x,
          y,
          id: it.id,
          title: ui.title || it.id,
          subtitle: ui.subtitle,
          body: ui.body || '',
          severity,
        };
      });
  }, [update, contentRect]);

  if (!update || !update.viewport) return null;

  return (
    <div ref={rootRef} className="ibox-overlay-root">
      {cards.map((c) => (
        <div key={c.key} className="ibox-card" style={{ left: c.x, top: c.y }}>
          <div className="ibox-header">
            <p className="ibox-title">{c.title}</p>
            <span className={`ibox-badge ${String(c.severity).toLowerCase()}`}>
              {String(c.severity).toUpperCase()}
            </span>
          </div>
          {c.subtitle ? <p className="ibox-subtitle">{c.subtitle}</p> : null}
          {c.body ? <p className="ibox-body">{c.body}</p> : null}
        </div>
      ))}
    </div>
  );
};

