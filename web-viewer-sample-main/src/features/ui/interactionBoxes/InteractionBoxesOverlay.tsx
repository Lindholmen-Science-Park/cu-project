import React, { useEffect, useMemo, useRef, useState } from 'react';
import './InteractionBoxesOverlay.css';
import { sendMessage } from '../../streaming/streamConstants';
import { beginViewTransition } from '../../streaming/viewTransition';

type ScreenPt = { x: number; y: number };
type ViewportSize = { width: number; height: number };

export type InteractionUi = {
  title?: string;
  subtitle?: string;
  body?: string;
  severity?: 'info' | 'warning' | 'critical' | string;
  style?: string;
  spawnPoint?: string;
};

export type UiInteractionBoxesUpdate = {
  timestampMs: number;
  viewport: ViewportSize | null;
  items: Array<{
    id: string;
    path: string;
    world: { x: number; y: number; z: number };
    screen: ScreenPt | null;
    inView: boolean;
    ui?: InteractionUi;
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

  // Matches AppStream.tsx click handling (objectFit: 'cover').
  // The video fills the element and overflows on one axis; the content rect
  // extends beyond the element so that Kit viewport coords map correctly.
  if (elementAspect > videoAspect) {
    contentHeight = rect.width / videoAspect;
    contentTop = rect.top - (contentHeight - rect.height) / 2;
  } else if (elementAspect < videoAspect) {
    contentWidth = rect.height * videoAspect;
    contentLeft = rect.left - (contentWidth - rect.width) / 2;
  }

  return { left: contentLeft, top: contentTop, width: contentWidth, height: contentHeight };
}

const markerImgModules = import.meta.glob(
  '@kit-map-markers/*.{png,jpg,webp}',
  { eager: true, import: 'default' },
) as Record<string, string>;
const markerImages: Record<string, string> = {};
for (const [path, url] of Object.entries(markerImgModules)) {
  const filename = path.split('/').pop();
  if (filename) markerImages[filename] = url;
}

type CardData = {
  key: string;
  x: number;
  y: number;
  id: string;
  title: string;
  subtitle?: string;
  body: string;
  severity: string;
  style: string;
  ui?: Record<string, any>;
  onTeleport?: () => void;
  onAction?: (action: string, payload: Record<string, any>) => void;
};

const STYLE_RENDERERS: Record<string, (c: CardData) => JSX.Element> = {
  infoCard: (c) => (
    <div key={c.key} className="ibox-card" style={{ left: c.x, top: c.y }}>
      <div className="ibox-header">
        <p className="ibox-title">{c.title}</p>
        <span className={`ibox-badge ${c.severity.toLowerCase()}`}>
          {c.severity.toUpperCase()}
        </span>
      </div>
      {c.subtitle ? <p className="ibox-subtitle">{c.subtitle}</p> : null}
      {c.body ? <p className="ibox-body">{c.body}</p> : null}
    </div>
  ),
  speechBubble: (c) => (
    <div key={c.key} className="ibox-speech-bubble" style={{ left: c.x, top: c.y }}>
      <p className="ibox-speech-text">{c.title}</p>
    </div>
  ),
  mapMarker: (c) => {
    const iconSrc = markerImages[c.ui?.icon] || '';
    const spawnPoint = c.ui?.spawnPoint || '';
    return (
      <div
        key={c.key}
        className="ibox-map-marker"
        style={{ left: c.x, top: c.y }}
        onClick={() => {
          if (spawnPoint) {
            beginViewTransition({
              target: 'firstPerson',
              message: `Teleporting to ${c.title}\u2026`,
              onFadeOutComplete: () => {
                sendMessage('teleportToSpawnpoint', {
                  spawnpointName: spawnPoint,
                  viewType: 'firstPerson',
                });
              },
            });
            c.onTeleport?.();
          }
        }}
      >
        {iconSrc && <img className="ibox-map-marker-icon" src={iconSrc} alt={c.title} />}
        <span className="ibox-map-marker-label">{c.title}</span>
      </div>
    );
  },
  videoTrigger: (c) => {
    const action = c.ui?.action || 'video.open';
    const payload = c.ui?.actionPayload || {};
    return (
      <div key={c.key} className="ibox-video-trigger" style={{ left: c.x, top: c.y }}>
        <p className="ibox-video-trigger-title">{c.title}</p>
        <button
          className="ibox-video-trigger-btn"
          onClick={() => c.onAction?.(action, payload)}
        >
          <svg viewBox="0 0 24 24" width="14" height="14"><polygon points="5,3 19,12 5,21" fill="currentColor" /></svg>
          Watch
        </button>
      </div>
    );
  },
};

export const InteractionBoxesOverlay: React.FC<{
  update: UiInteractionBoxesUpdate | null;
  videoElementId?: string;
  hiddenStyles?: string[];
  onMapMarkerTeleport?: (spawnPoint: string) => void;
  onAction?: (action: string, payload: Record<string, any>) => void;
}> = ({ update, videoElementId = 'remote-video', hiddenStyles, onMapMarkerTeleport, onAction }) => {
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

    const hidden = hiddenStyles;
    return update.items
      .filter((it) => {
        if (!it.inView || !it.screen || viewport.width <= 0 || viewport.height <= 0) return false;
        if (hidden && hidden.length > 0) {
          const s = (it.ui as any)?.style || 'infoCard';
          if (hidden.includes(s)) return false;
        }
        return true;
      })
      .map((it) => {
        const scr = it.screen as ScreenPt;
        const xClient = contentRect.left + (scr.x / viewport.width) * contentRect.width;
        const yClient = contentRect.top + (scr.y / viewport.height) * contentRect.height;

        const x = xClient - rootRect.left;
        const y = yClient - rootRect.top;

        const ui = it.ui || {};
        const severity = (ui.severity || 'info') as string;
        const style = (ui.style || 'infoCard') as string;
        return {
          key: it.path || it.id,
          x,
          y,
          id: it.id,
          title: ui.title || it.id,
          subtitle: ui.subtitle,
          body: ui.body || '',
          severity,
          style,
          ui: ui as Record<string, any>,
          onTeleport: style === 'mapMarker' ? () => onMapMarkerTeleport?.(ui.spawnPoint || '') : undefined,
          onAction,
        };
      });
  }, [update, contentRect, hiddenStyles, onMapMarkerTeleport, onAction]);

  if (!update || !update.viewport) return null;

  return (
    <div ref={rootRef} className="ibox-overlay-root">
      {cards.map((c) => {
        const renderer = STYLE_RENDERERS[c.style] || STYLE_RENDERERS.infoCard;
        return renderer(c);
      })}
    </div>
  );
};

