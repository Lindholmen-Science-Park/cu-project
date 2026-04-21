import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import './InteractionBoxesOverlay.css';
import '../../DarkMode.css';
import { useAppUI, useChat, useControl, useEnvironment, useNavigation, useStream } from '../../contexts';
import type { MapMarkerSheetData } from '../../hooks/navigationHandlers/useMapMarkerPoiNavigation';
import interactivePointerSvg from './interactive-pointer.svg';
import imageAvatarSvg from './image-avatar.svg';
import userLocationSvg from '../../../cu/figma-export-icons/location_arrow.svg';

/**
 * The location-arrow SVG (Figma export) points ~39.2° counter-clockwise of
 * straight-up in its natural orientation — that's the screen angle between
 * its base→tip axis and the SVG y-axis. Kit emits ``headingDeg`` in CSS
 * rotate() convention (0° = screen-up, CW positive); adding this offset
 * makes the arrow tip align with the published heading.
 */
const USER_LOCATION_ARROW_SVG_OFFSET_DEG = 39.2;
import {
  speakText,
  parseVoiceProfile,
  type AvatarVoiceProfile,
  type SpeechController,
} from '../../../../services/speechSynthesis';

/**
 * Map raw severity strings (from Kit/interactions.json) to a display label and
 * (separately) to an accessible long-form for the badge so screen readers don't
 * just announce "INFO" / "DANGER" without context.
 */
type SeverityKey = 'info' | 'warning' | 'danger' | 'success';
function normalizeSeverity(raw: string | undefined): SeverityKey {
  const v = String(raw ?? '').toLowerCase();
  if (v === 'warning' || v === 'warn') return 'warning';
  if (v === 'critical' || v === 'danger' || v === 'error') return 'danger';
  if (v === 'success' || v === 'ok') return 'success';
  return 'info';
}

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

import { computeVideoContentRect, type ContentRect } from '../overlayUtils';

const markerImgModules = import.meta.glob(
  '../../../../../../kit-app-template-main/source/data/map_markers/*.{png,jpg,webp}',
  { eager: true, import: 'default' },
) as Record<string, string>;
const markerImgLocal = import.meta.glob('./map-markers/*.{png,jpg,webp}', {
  eager: true,
  import: 'default',
}) as Record<string, string>;
const markerImages: Record<string, string> = {};
for (const [path, url] of Object.entries(markerImgModules)) {
  const filename = path.split('/').pop();
  if (filename) markerImages[filename] = url;
}
/* Local overrides (e.g. find_my_seat.png) — drop-in replacements without touching Kit data. */
for (const [path, url] of Object.entries(markerImgLocal)) {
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
  onSpeak?: () => void;
  ttsPlaying?: boolean;
  mapMarkerPayload?: MapMarkerSheetData;
};

function InteractionBubbleSpeakerIcon() {
  return (
    <svg className="ibox-speech-bottom-speaker-icon" viewBox="0 0 14 14" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden>
      <path
        d="M9.1875 1.74992V12.2499C9.18744 12.3318 9.16441 12.412 9.12103 12.4814C9.07765 12.5508 9.01567 12.6067 8.94212 12.6426C8.86857 12.6786 8.78641 12.6932 8.70498 12.6848C8.62355 12.6763 8.54612 12.6452 8.48148 12.595L4.66211 9.62492H2.1875C1.95544 9.62492 1.73288 9.53273 1.56878 9.36863C1.40469 9.20454 1.3125 8.98198 1.3125 8.74992V5.24992C1.3125 5.01785 1.40469 4.79529 1.56878 4.6312C1.73288 4.4671 1.95544 4.37492 2.1875 4.37492H4.66211L8.48148 1.40484C8.54612 1.35459 8.62355 1.32349 8.70498 1.31507C8.78641 1.30664 8.86857 1.32123 8.94212 1.35718C9.01567 1.39313 9.07765 1.44899 9.12103 1.51842C9.16441 1.58785 9.18744 1.66805 9.1875 1.74992ZM10.9375 5.24992C10.8215 5.24992 10.7102 5.29601 10.6281 5.37806C10.5461 5.4601 10.5 5.57138 10.5 5.68742V8.31242C10.5 8.42845 10.5461 8.53973 10.6281 8.62178C10.7102 8.70382 10.8215 8.74992 10.9375 8.74992C11.0535 8.74992 11.1648 8.70382 11.2469 8.62178C11.3289 8.53973 11.375 8.42845 11.375 8.31242V5.68742C11.375 5.57138 11.3289 5.4601 11.2469 5.37806C11.1648 5.29601 11.0535 5.24992 10.9375 5.24992ZM12.6875 4.37492C12.5715 4.37492 12.4602 4.42101 12.3781 4.50306C12.2961 4.5851 12.25 4.69638 12.25 4.81242V9.18742C12.25 9.30345 12.2961 9.41473 12.3781 9.49678C12.4602 9.57882 12.5715 9.62492 12.6875 9.62492C12.8035 9.62492 12.9148 9.57882 12.9969 9.49678C13.0789 9.41473 13.125 9.30345 13.125 9.18742V4.81242C13.125 4.69638 13.0789 4.5851 12.9969 4.50306C12.9148 4.42101 12.8035 4.37492 12.6875 4.37492Z"
        fill="currentColor"
      />
    </svg>
  );
}

type RendererStrings = {
  listen: string;
  stopListening: string;
  watch: string;
  severityLabel: (key: SeverityKey) => string;
  severityBadge: (key: SeverityKey) => string;
};

function buildStyleRenderers(
  strings: RendererStrings,
): Record<string, (c: CardData) => JSX.Element> {
  return {
    infoCard: (c) => {
      const sev = normalizeSeverity(c.severity);
      return (
        <div key={c.key} className="ibox-card" style={{ left: c.x, top: c.y }}>
          <div className="ibox-header">
            <p className="ibox-title">{c.title}</p>
            <span
              className={`ibox-badge ${sev}`}
              role="status"
              aria-label={strings.severityBadge(sev)}
            >
              {strings.severityLabel(sev).toUpperCase()}
            </span>
          </div>
          {c.subtitle ? <p className="ibox-subtitle">{c.subtitle}</p> : null}
          {c.body ? <p className="ibox-body">{c.body}</p> : null}
        </div>
      );
    },
    speechBubble: (c) => (
      <div
        key={c.key}
        className={`ibox-speech-bubble ${c.ui?.action ? 'ibox-speech-bubble--clickable' : ''}`}
        style={{ left: c.x, top: c.y }}
        role={c.ui?.action ? 'button' : undefined}
        tabIndex={c.ui?.action ? 0 : undefined}
        onKeyDown={
          c.ui?.action
            ? (e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  c.onAction?.(String(c.ui!.action), (c.ui!.actionPayload || {}) as Record<string, any>);
                }
              }
            : undefined
        }
        onClick={() => {
          if (c.ui?.action) {
            c.onAction?.(String(c.ui.action), (c.ui.actionPayload || {}) as Record<string, any>);
          }
        }}
      >
        <p className="ibox-speech-text">{c.title}</p>
      </div>
    ),
    speechBubbleBottom: (c) => {
      const speakerLabel = c.ttsPlaying ? strings.stopListening : strings.listen;
      return (
        <div
          key={c.key}
          className={`ibox-speech-bottom-wrap ${c.ui?.action ? 'ibox-speech-bubble--clickable' : ''}`}
          role={c.ui?.action ? 'button' : undefined}
          tabIndex={c.ui?.action ? 0 : undefined}
          onKeyDown={
            c.ui?.action
              ? (e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    c.onAction?.(String(c.ui!.action), (c.ui!.actionPayload || {}) as Record<string, any>);
                  }
                }
              : undefined
          }
          onClick={() => {
            if (c.ui?.action) {
              c.onAction?.(String(c.ui.action), (c.ui.actionPayload || {}) as Record<string, any>);
            }
          }}
        >
          <span className="ibox-speech-bottom-avatar-wrap" aria-hidden>
            <img className="ibox-speech-bottom-avatar" src={imageAvatarSvg} alt="" draggable={false} />
          </span>
          <div className="ibox-speech-bubble ibox-speech-bubble--bottom">
            <p className="ibox-speech-text">{c.title}</p>
            <button
              type="button"
              className={`ibox-speech-bottom-speaker${c.ttsPlaying ? ' ibox-speech-bottom-speaker--playing' : ''}`}
              title={speakerLabel}
              aria-label={speakerLabel}
              aria-pressed={c.ttsPlaying === true}
              onClick={(e) => {
                e.stopPropagation();
                c.onSpeak?.();
              }}
            >
              <InteractionBubbleSpeakerIcon />
            </button>
          </div>
        </div>
      );
    },
    interactivePointer: (c) => (
      <div key={c.key} className="ibox-interactive-pointer-wrap" style={{ left: c.x, top: c.y }}>
        <img className="ibox-interactive-pointer-icon" src={interactivePointerSvg} alt="" draggable={false} />
      </div>
    ),
    videoTrigger: (c) => {
      const action = c.ui?.action || 'video.open';
      const payload = c.ui?.actionPayload || {};
      return (
        <div key={c.key} className="ibox-video-trigger" style={{ left: c.x, top: c.y }}>
          <p className="ibox-video-trigger-title">{c.title}</p>
          <button
            type="button"
            className="ibox-video-trigger-btn"
            onClick={() => c.onAction?.(action, payload)}
          >
            <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden><polygon points="5,3 19,12 5,21" fill="currentColor" /></svg>
            {strings.watch}
          </button>
        </div>
      );
    },
    userLocation: (c) => {
      const rawHeading = Number((c.ui as Record<string, any> | undefined)?.headingDeg);
      const headingDeg = Number.isFinite(rawHeading) ? rawHeading : 0;
      const rotation = headingDeg + USER_LOCATION_ARROW_SVG_OFFSET_DEG;
      return (
        <div key={c.key} className="ibox-user-location" style={{ left: c.x, top: c.y }}>
          <img
            className="ibox-user-location-icon"
            src={userLocationSvg}
            alt=""
            draggable={false}
            style={{ transform: `rotate(${rotation}deg)` }}
          />
        </div>
      );
    },
  };
}

const AUTOMOVE_BOTTOM_EXCLUSION_PX = 220;

/**
 * Bird’s-eye “Find my seat” map pin — opens SeatNavigateWidget (same as search chip).
 * Match Kit icon and/or localized title so asset renames do not break.
 */
function isFindMySeatMapPin(
  ui: Record<string, any> | undefined,
  markerTitle: string,
  findSeatLabelLower: string,
  interactionId: string | undefined,
): boolean {
  if (ui?.markerVariant !== 'findSeat') return false;
  // Interaction id is authoritative — map marker icons may be swapped in data without changing behavior.
  if (interactionId === 'map_marker_arena') return true;
  if (interactionId === 'map_marker_entrance') return false;
  const icon = String(ui?.icon || '').toLowerCase();
  const titleLower = markerTitle.trim().toLowerCase();
  const byTitle = titleLower === findSeatLabelLower;
  const byIcon =
    icon === 'find_my_seat.png' ||
    icon.endsWith('find_my_seat.png') ||
    icon === 'arena.png' ||
    icon === 'arena' ||
    icon.endsWith('/arena.png') ||
    icon.endsWith('arena.png') ||
    /^arena\.(png|webp|jpe?g)$/i.test(icon);
  return byIcon || byTitle;
}

function MapMarkerPin({
  c,
  onActivate,
  selectedMapMarkerId,
}: {
  c: CardData;
  onActivate: (card: CardData) => void;
  selectedMapMarkerId: string | null;
}) {
  const iconSrc = markerImages[c.ui?.icon] || '';
  const payload = c.mapMarkerPayload;
  const ui = c.ui as Record<string, any> | undefined;
  const findSeat = ui?.markerVariant === 'findSeat';
  const sheetSelected =
    findSeat && payload && selectedMapMarkerId != null && selectedMapMarkerId === payload.id;
  /** After opening a marker sheet, non-selected pins fade so the active one reads as lime. */
  const peerFaded =
    findSeat &&
    payload &&
    selectedMapMarkerId != null &&
    selectedMapMarkerId !== payload.id;
  return (
    <div
      className={`ibox-map-marker${findSeat ? ' ibox-map-marker--find-seat' : ''}${
        sheetSelected ? ' ibox-map-marker--find-seat-selected' : ''
      }${peerFaded ? ' ibox-map-marker--find-seat-peer' : ''}`}
      style={{ left: c.x, top: c.y }}
      role="button"
      tabIndex={0}
      aria-pressed={findSeat ? sheetSelected : undefined}
      aria-label={c.title}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onActivate(c);
        }
      }}
      onClick={() => {
        onActivate(c);
      }}
    >
      {/*
        Adjacent label already announces the marker name, so the icon is
        decorative (alt=""). This avoids duplicate "<title> <title>"
        announcements in screen readers (WCAG 1.1.1).
      */}
      {iconSrc ? <img className="ibox-map-marker-icon" src={iconSrc} alt="" /> : null}
      <span className="ibox-map-marker-label">{c.title}</span>
    </div>
  );
}

export type InteractionBoxesOverlayProps = { videoElementId?: string };

export const InteractionBoxesOverlay: React.FC<InteractionBoxesOverlayProps> = ({
  videoElementId = 'remote-video',
}) => {
  const stream = useStream();
  const ctrl = useControl();
  const env = useEnvironment();
  const nav = useNavigation();
  const chat = useChat();
  const appUI = useAppUI();

  const { t, i18n } = useTranslation();
  const findSeatTitleLower = useMemo(() => t('search.findSeat').trim().toLowerCase(), [t]);

  const handleMapMarkerActivate = useCallback(
    (card: CardData) => {
      const payload = card.mapMarkerPayload;
      const ui = card.ui as Record<string, any> | undefined;
      if (payload?.id && isFindMySeatMapPin(ui, card.title, findSeatTitleLower, card.id)) {
        nav.openFindMySeatFromBirdEyeMap(payload.id);
        appUI.handleSearchChipNavigate('seat');
        return;
      }
      if (payload && (payload.primPath || payload.spawnPoint)) {
        nav.openMapMarkerSheet(payload);
      }
    },
    [nav, appUI, findSeatTitleLower],
  );

  const update: UiInteractionBoxesUpdate | null = stream.sceneLoading ? null : ctrl.uiInteractionBoxes;
  /** Hide default POI pins + player pin while map-marker "Get directions" preview is open (custom route overlay replaces them). */
  const directionsPreviewActive =
    nav.mapMarkerDirectionsPreview != null && !nav.movingToPoiId;

  const hiddenStyles = useMemo(
    () => [
      ...(env.currentCamera !== 'bird_eye' || directionsPreviewActive ? ['mapMarker', 'userLocation'] : []),
      ...(ctrl.avatarChatOpen ? ['interactivePointer'] : []),
    ],
    [env.currentCamera, ctrl.avatarChatOpen, directionsPreviewActive],
  );
  const autoMoveActive = appUI.streamNavOverlayActive;
  const onAction = useCallback(
    (action: string, payload: Record<string, any>) => {
      chat.interactionActions.dispatch('overlay', action, payload);
    },
    [chat.interactionActions],
  );

  const rootRef = useRef<HTMLDivElement | null>(null);
  const [contentRect, setContentRect] = useState<ContentRect | null>(null);
  const ttsControllerRef = useRef<SpeechController | null>(null);
  const [ttsPlayingCardKey, setTtsPlayingCardKey] = useState<string | null>(null);

  /**
   * Resolve a localized field from the interaction UI object.
   *
   * Kit emits per-language overrides via the `<field>_<lang>` convention
   * (e.g. `title_sv`, `subtitle_fr`, `body_es`, `severity_sv`). We cover the
   * full set we surface in the UI here, with English (the bare field) as the
   * fallback so untranslated fields still render rather than disappearing.
   */
  const resolveLocalized = useCallback((ui: Record<string, any>, field: string): string | undefined => {
    const lang = (i18n.language || 'en').split('-')[0];
    if (lang && lang !== 'en') {
      const localized = ui[`${field}_${lang}`];
      if (localized) return String(localized);
    }
    return ui[field] != null ? String(ui[field]) : undefined;
  }, [i18n.language]);

  const handleSpeakToggle = useCallback(
    (cardKey: string, text: string, voiceProfile?: AvatarVoiceProfile) => {
      if (ttsPlayingCardKey === cardKey) {
        ttsControllerRef.current?.cancel();
        setTtsPlayingCardKey(null);
        return;
      }
      ttsControllerRef.current = speakText(text, {
        uiLang: i18n.language,
        voiceProfile,
        onStart: () => setTtsPlayingCardKey(cardKey),
        onEnd: () => setTtsPlayingCardKey((prev) => (prev === cardKey ? null : prev)),
        onError: () => setTtsPlayingCardKey((prev) => (prev === cardKey ? null : prev)),
      });
    },
    [ttsPlayingCardKey, i18n.language],
  );

  // Build localized renderers once per language change.
  const styleRenderers = useMemo(() => {
    const sevLabel = (key: SeverityKey) => t(`severity.${key}`);
    const sevBadge = (key: SeverityKey) => t(`severity.${key}Badge`);
    return buildStyleRenderers({
      listen: t('common.listen'),
      stopListening: t('common.stopListening'),
      watch: t('video.play'),
      severityLabel: sevLabel,
      severityBadge: sevBadge,
    });
  }, [t]);

  // Cancel any in-flight utterance on unmount.
  useEffect(() => {
    return () => {
      ttsControllerRef.current?.cancel();
    };
  }, []);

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

        const ui = (it.ui || {}) as Record<string, any>;
        // Severity is also localized (Kit may emit `severity_sv` etc.) so the
        // displayed badge label matches the rest of the card. Falls back to
        // the raw English value when no localized form exists.
        const severity = (resolveLocalized(ui, 'severity') || 'info') as string;
        const style = (ui.style || 'infoCard') as string;
        const localTitle = resolveLocalized(ui, 'title') || it.id;
        const localSubtitle = resolveLocalized(ui, 'subtitle');
        const localBody = resolveLocalized(ui, 'body') || '';
        const mapMarkerPayload: MapMarkerSheetData | undefined =
          style === 'mapMarker'
            ? {
                id: it.id,
                title: localTitle,
                spawnPoint: String(ui.spawnPoint || ''),
                primPath: String(it.path || ''),
                isAccessible: ui.is_accessible === true || ui.is_accessible === 'true',
              }
            : undefined;
        return {
          key: it.id,
          x,
          y,
          id: it.id,
          title: localTitle,
          subtitle: localSubtitle,
          body: localBody,
          severity,
          style,
          ui,
          mapMarkerPayload,
          onAction,
          onSpeak: style === 'speechBubbleBottom'
            ? () => handleSpeakToggle(it.id, localTitle, parseVoiceProfile(ui?.voice ?? ui?.voiceProfile))
            : undefined,
          ttsPlaying: style === 'speechBubbleBottom' ? ttsPlayingCardKey === it.id : false,
        };
      })
      .filter((card) => {
        if (!autoMoveActive) return true;
        if (card.style === 'speechBubbleBottom') return true;
        return card.y < window.innerHeight - AUTOMOVE_BOTTOM_EXCLUSION_PX;
      });
  }, [update, contentRect, hiddenStyles, autoMoveActive, onAction, handleSpeakToggle, ttsPlayingCardKey, resolveLocalized]);

  if (!update || !update.viewport) return null;

  return (
    <div ref={rootRef} className={`ibox-overlay-root${autoMoveActive ? ' ibox-overlay-root--automove' : ''}`}>
      {cards.map((c) => {
        if (c.style === 'mapMarker') {
          return (
            <MapMarkerPin
              key={c.key}
              c={c}
              onActivate={handleMapMarkerActivate}
              selectedMapMarkerId={nav.mapMarkerSheet?.id ?? nav.birdEyeMapMarkerFocusId ?? null}
            />
          );
        }
        const renderer = styleRenderers[c.style] || styleRenderers.infoCard;
        return renderer(c);
      })}
    </div>
  );
};

