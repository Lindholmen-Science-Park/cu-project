import React, { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { useTranslation } from 'react-i18next';
import { kitMarkerIconUrlByBasename } from '@icons/kitMarkersRegistry';
import './InteractionBoxesOverlay.css';
import '../../DarkMode.css';
import { useAppUI, useChat, useControl, useEnvironment, useNavigation, useStream } from '../../contexts';
import { useNavTour } from '../../../cu/overlays/onboarding/navTour/NavTourContext';
import type { MapMarkerSheetData } from '../../hooks/navigationHandlers/useMapMarkerPoiNavigation';
import interactivePointerSvg from '@icons/interaction/interactive-pointer.svg';
import { npcPortraitSrc } from '@icons/npcPortraitIcons';
import userLocationSvg from '@icons/figma/location_arrow.svg';
import {
  clusterAvatarMapPins,
  clusterFocusZoomLevel,
} from '../../mapMarkers/clusterAvatarMapPins';
import { USER_LOCATION_ARROW_SVG_OFFSET_DEG } from '../../mapMarkers/userLocationArrow';
import { BIRD_EYE_CLUSTER_ZOOM_ANIM_MS, BIRD_EYE_ZOOM_MAX, animateBirdEyeZoomTo, getBirdEyeZoomLevel } from '../../birdEyeMapGestures';
import { sendMessage } from '../../messaging';
import {
  getBirdEyeOverviewMotionSnapshot,
  hideBirdEyePinsForCameraAnim,
  isBirdEyeOverviewKitMotionPulseSuppressed,
  pulseBirdEyeOverviewMotion,
  resetBirdEyeOverviewMotion,
  subscribeBirdEyeOverviewMotion,
} from '../../birdEyeOverviewMotionStore';
import { getBirdEyePinPlacingSnapshot } from '../../birdEyePinPlacingStore';
import {
  speakText,
  parseVoiceProfile,
  ttsErrorKeyForCode,
  type AvatarVoiceProfile,
  type SpeechController,
  type TtsErrorI18nKey,
  type TtsPlaybackStatus,
} from '../../../../services/speechSynthesis';
import TtsSpeakerIcon from '../TtsSpeakerIcon';
import { computeVideoContentRect, kitViewportMatchesStreamPixels, type ContentRect } from '../overlayUtils';
import { useSmoothedOverlayPosition } from '../useSmoothedOverlayPosition';

/**
 * Map raw severity strings (from Kit/interactions/engine.json) to a display label and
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
type InteractionPayload = Record<string, unknown>;

export type InteractionUi = {
  [key: string]: unknown;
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

/* Bird-eye map marker icons: see `icons/figma/` + `icons/kitMarkersRegistry.ts`. */
const markerImages = kitMarkerIconUrlByBasename;
const AVATAR_PIN_CHROME = 'Pin_scandinavium.svg';

function mapMarkerIconSrc(icon: unknown): string | undefined {
  const raw = String(icon || '').trim();
  if (!raw) return undefined;
  if (raw.startsWith('http://') || raw.startsWith('https://')) return raw;
  return markerImages[raw];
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
  ui?: InteractionPayload;
  world?: { x: number; y: number; z: number };
  onTeleport?: () => void;
  onAction?: (action: string, payload: InteractionPayload) => void;
  onSpeak?: () => void;
  ttsPlaying?: boolean;
  ttsStatusText?: string;
  ttsStatusError?: boolean;
  mapMarkerPayload?: MapMarkerSheetData;
};

/** Bird's-eye avatar NPC pins (`markerVariant: pinOnly`). */
function isAvatarMapPin(ui: InteractionPayload | undefined): boolean {
  return ui?.markerVariant === 'pinOnly';
}

function interactionPayload(value: unknown): InteractionPayload {
  return value && typeof value === 'object' ? value as InteractionPayload : {};
}

type RendererStrings = {
  listen: string;
  stopListening: string;
  watch: string;
  watchTitle: (title: string) => string;
  severityLabel: (key: SeverityKey) => string;
  severityBadge: (key: SeverityKey) => string;
};

type SmoothedOverlayAnchorProps = React.PropsWithChildren<{
  targetX: number;
  targetY: number;
  /** When true, snap to Kit targets (no lag trail) — used while overview pins are faded. */
  snapTargets?: boolean;
  /** Hide pin entirely while the bird-eye camera is moving. */
  motionHidden?: boolean;
  className?: string;
  style?: React.CSSProperties;
}> &
  React.HTMLAttributes<HTMLDivElement>;

/** Positions projected Kit UI with the same easing as map markers (stream vs compositor jitter). */
function SmoothedOverlayAnchor({
  targetX,
  targetY,
  snapTargets = false,
  motionHidden = false,
  className,
  style,
  children,
  'aria-hidden': ariaHiddenProp,
  ...divProps
}: SmoothedOverlayAnchorProps) {
  const { x, y } = useSmoothedOverlayPosition(targetX, targetY, { enabled: !snapTargets });
  return (
    <div
      className={className}
      style={{
        ...style,
        left: x,
        top: y,
        ...(motionHidden
          ? { display: 'none', visibility: 'hidden', pointerEvents: 'none' }
          : undefined),
      }}
      aria-hidden={motionHidden ? true : ariaHiddenProp}
      {...divProps}
    >
      {children}
    </div>
  );
}

function buildStyleRenderers(
  strings: RendererStrings,
  keyboardTabStop: boolean,
  birdEyePinSnapTargets: boolean,
  birdEyePinMotionHidden: boolean,
  guidePortraitUrl?: string,
): Record<string, (c: CardData) => JSX.Element> {
  const actionTabIndex = (hasAction: boolean) =>
    !hasAction ? undefined : keyboardTabStop ? 0 : -1;
  return {
    infoCard: (c) => {
      const sev = normalizeSeverity(c.severity);
      return (
        <SmoothedOverlayAnchor key={c.key} className="ibox-card" targetX={c.x} targetY={c.y}>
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
        </SmoothedOverlayAnchor>
      );
    },
    speechBubble: (c) => (
      <SmoothedOverlayAnchor
        key={c.key}
        className={`ibox-speech-bubble ${c.ui?.action ? 'ibox-speech-bubble--clickable' : ''}`}
        targetX={c.x}
        targetY={c.y}
        role={c.ui?.action ? 'button' : undefined}
        aria-label={c.ui?.action ? c.title : undefined}
        tabIndex={actionTabIndex(!!c.ui?.action)}
        onKeyDown={
          c.ui?.action
            ? (e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  c.onAction?.(String(c.ui!.action), interactionPayload(c.ui!.actionPayload));
                }
              }
            : undefined
        }
        onClick={() => {
          if (c.ui?.action) {
            c.onAction?.(String(c.ui.action), interactionPayload(c.ui.actionPayload));
          }
        }}
      >
        <p className="ibox-speech-text">{c.title}</p>
      </SmoothedOverlayAnchor>
    ),
    speechBubbleBottom: (c) => {
      const speakerLabel = c.ttsPlaying ? strings.stopListening : strings.listen;
      return (
        <div
          key={c.key}
          className={`ibox-speech-bottom-wrap ${c.ui?.action ? 'ibox-speech-bubble--clickable' : ''}`}
          role={c.ui?.action ? 'button' : undefined}
          aria-label={c.ui?.action ? c.title : undefined}
          tabIndex={actionTabIndex(!!c.ui?.action)}
          onKeyDown={
            c.ui?.action
              ? (e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    c.onAction?.(String(c.ui!.action), interactionPayload(c.ui!.actionPayload));
                  }
                }
              : undefined
          }
          onClick={() => {
            if (c.ui?.action) {
              c.onAction?.(String(c.ui.action), interactionPayload(c.ui.actionPayload));
            }
          }}
        >
          <span className="ibox-speech-bottom-avatar-wrap" aria-hidden>
            {guidePortraitUrl ? (
              <img className="ibox-speech-bottom-avatar" src={guidePortraitUrl} alt="" draggable={false} />
            ) : null}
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
              <TtsSpeakerIcon className="ibox-speech-bottom-speaker-icon" playing={c.ttsPlaying === true} />
            </button>
            {c.ttsStatusText ? (
              <p
                className={`ibox-speech-bottom-tts-status${c.ttsStatusError ? ' ibox-speech-bottom-tts-status--error' : ''}`}
                role={c.ttsStatusError ? 'alert' : 'status'}
                aria-live="polite"
              >
                {c.ttsStatusText}
              </p>
            ) : null}
          </div>
        </div>
      );
    },
    interactivePointer: (c) => (
      <SmoothedOverlayAnchor key={c.key} className="ibox-interactive-pointer-wrap" targetX={c.x} targetY={c.y}>
        <img className="ibox-interactive-pointer-icon" src={interactivePointerSvg} alt="" draggable={false} />
      </SmoothedOverlayAnchor>
    ),
    videoTrigger: (c) => {
      const action = String(c.ui?.action || 'video.open');
      const payload = interactionPayload(c.ui?.actionPayload);
      return (
        <SmoothedOverlayAnchor key={c.key} className="ibox-video-trigger" targetX={c.x} targetY={c.y}>
          <p className="ibox-video-trigger-title">{c.title}</p>
          <button
            type="button"
            className="ibox-video-trigger-btn"
            aria-label={strings.watchTitle(c.title)}
            title={strings.watchTitle(c.title)}
            onClick={() => c.onAction?.(action, payload)}
          >
            <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden><polygon points="5,3 19,12 5,21" fill="currentColor" /></svg>
            {strings.watch}
          </button>
        </SmoothedOverlayAnchor>
      );
    },
    userLocation: (c) => {
      const rawHeading = Number(c.ui?.headingDeg);
      const headingDeg = Number.isFinite(rawHeading) ? rawHeading : 0;
      const rotation = headingDeg + USER_LOCATION_ARROW_SVG_OFFSET_DEG;
      return (
        <SmoothedOverlayAnchor
          key={c.key}
          className="ibox-user-location"
          targetX={c.x}
          targetY={c.y}
          snapTargets={birdEyePinSnapTargets}
          motionHidden={birdEyePinMotionHidden}
        >
          <img
            className="ibox-user-location-icon"
            src={userLocationSvg}
            alt=""
            draggable={false}
            style={{ transform: `rotate(${rotation}deg)` }}
          />
        </SmoothedOverlayAnchor>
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
  ui: InteractionPayload | undefined,
  markerTitle: string,
  findSeatLabelLower: string,
  interactionId: string | undefined,
): boolean {
  if (ui?.markerVariant !== 'findSeat') return false;
  // Interaction id is authoritative — map marker icons may be swapped in data without changing behavior.
  if (interactionId === 'map_marker_arena') return true;
  const icon = String(ui?.icon || '').toLowerCase();
  const titleLower = markerTitle.trim().toLowerCase();
  const byTitle = titleLower === findSeatLabelLower;
  const byIcon =
    icon === 'find_my_seat.png' ||
    icon.endsWith('find_my_seat.png') ||
    icon === 'find seat.svg' ||
    icon.endsWith('find seat.svg') ||
    icon === 'find_seat.svg' ||
    icon.endsWith('find_seat.svg') ||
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
  keyboardTabStop,
  snapTargets,
  motionHidden,
}: {
  c: CardData;
  onActivate: (card: CardData) => void;
  selectedMapMarkerId: string | null;
  keyboardTabStop: boolean;
  snapTargets: boolean;
  motionHidden: boolean;
}) {
  const iconSrc = mapMarkerIconSrc(c.ui?.icon);
  const payload = c.mapMarkerPayload;
  const ui = c.ui as Record<string, any> | undefined;
  const pinChromeSrc = markerImages[AVATAR_PIN_CHROME];
  const pinFaceSrc = mapMarkerIconSrc(ui?.avatarIcon);
  const pinOnly = ui?.markerVariant === 'pinOnly';
  const findSeat = ui?.markerVariant === 'findSeat';
  /** Shares find-seat cluster chrome, peer fade, and sheet-selected lime with foyer / arena pins. */
  const findSeatCluster = findSeat || ui?.markerVariant === 'entrance';
  const sheetSelected =
    findSeatCluster && payload && selectedMapMarkerId != null && selectedMapMarkerId === payload.id;
  /** After opening a marker sheet, non-selected pins fade so the active one reads as lime. */
  const peerFaded =
    findSeatCluster &&
    payload &&
    selectedMapMarkerId != null &&
    selectedMapMarkerId !== payload.id;
  const entranceVariant = ui?.markerVariant === 'entrance';
  /** Same Lexend / dark-purple label as Entrance (Start pin unchanged). */
  const cuPoiLexendLabel = c.id === 'map_marker_foyer' || c.id === 'map_marker_arena';
  return (
    <SmoothedOverlayAnchor
      className={`ibox-map-marker${pinOnly ? ' ibox-map-marker--pin-only' : ''}${findSeatCluster ? ' ibox-map-marker--find-seat' : ''}${
        sheetSelected ? ' ibox-map-marker--find-seat-selected' : ''
      }${peerFaded ? ' ibox-map-marker--find-seat-peer' : ''}${entranceVariant ? ' ibox-map-marker--entrance' : ''}${
        cuPoiLexendLabel ? ' ibox-map-marker--cu-poi-label' : ''
      }`}
      targetX={c.x}
      targetY={c.y}
      snapTargets={snapTargets}
      motionHidden={motionHidden}
      role="button"
      tabIndex={keyboardTabStop ? 0 : -1}
      aria-pressed={findSeatCluster ? sheetSelected : undefined}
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
      {pinOnly ? (
        <span className="ibox-map-marker-avatar-pin">
          {pinChromeSrc ? (
            <img
              className="ibox-map-marker-avatar-pin-chrome"
              src={pinChromeSrc}
              alt=""
              draggable={false}
            />
          ) : null}
          {pinFaceSrc ? (
            <img
              className="ibox-map-marker-avatar-pin-face"
              src={pinFaceSrc}
              alt=""
              draggable={false}
            />
          ) : (
            <span className="ibox-map-marker-avatar-pin-face" aria-hidden />
          )}
        </span>
      ) : (
        <>
          {/*
            Adjacent label already announces the marker name, so the icon is
            decorative (alt=""). This avoids duplicate "<title> <title>"
            announcements in screen readers (WCAG 1.1.1).
          */}
          {iconSrc ? (
            findSeat ? (
              <span
                className="ibox-map-marker-icon ibox-map-marker-icon--masked"
                style={{
                  WebkitMaskImage: `url(${iconSrc})`,
                  maskImage: `url(${iconSrc})`,
                }}
                aria-hidden
              />
            ) : (
              <img className="ibox-map-marker-icon" src={iconSrc} alt="" />
            )
          ) : null}
          <span className="ibox-map-marker-label">{c.title}</span>
        </>
      )}
    </SmoothedOverlayAnchor>
  );
}

function AvatarPinCluster({
  x,
  y,
  count,
  ariaLabel,
  onActivate,
  keyboardTabStop,
  snapTargets,
  motionHidden,
}: {
  x: number;
  y: number;
  count: number;
  ariaLabel: string;
  onActivate: () => void;
  keyboardTabStop: boolean;
  snapTargets: boolean;
  motionHidden: boolean;
}) {
  return (
    <SmoothedOverlayAnchor
      className="ibox-avatar-pin-cluster"
      targetX={x}
      targetY={y}
      snapTargets={snapTargets}
      motionHidden={motionHidden}
      role="button"
      tabIndex={keyboardTabStop ? 0 : -1}
      aria-label={ariaLabel}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onActivate();
        }
      }}
      onClick={() => {
        onActivate();
      }}
    >
      <span className="ibox-avatar-pin-cluster__inner" aria-hidden>
        <span className="ibox-avatar-pin-cluster__count">{count}</span>
      </span>
    </SmoothedOverlayAnchor>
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
  const navTour = useNavTour();

  const { t, i18n } = useTranslation();
  const findSeatTitleLower = useMemo(() => t('search.findSeat').trim().toLowerCase(), [t]);

  const handleMapMarkerActivate = useCallback(
    (card: CardData) => {
      const payload = card.mapMarkerPayload;
      const ui = card.ui;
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

  const rootRef = useRef<HTMLDivElement | null>(null);
  const prevKitPinScreensRef = useRef<Map<string, { x: number; y: number }>>(new Map());
  const prevKitViewportRef = useRef<{ width: number; height: number } | null>(null);
  const prevContentRectRef = useRef<{ width: number; height: number } | null>(null);
  const isBirdEyeRef = useRef(env.currentCamera === 'bird_eye');
  isBirdEyeRef.current = env.currentCamera === 'bird_eye';
  const [contentRect, setContentRect] = useState<ContentRect | null>(null);
  const [streamPixelSize, setStreamPixelSize] = useState<{ width: number; height: number } | null>(null);

  const handleAvatarClusterActivate = useCallback((members: CardData[], screenX: number, screenY: number) => {
    const level = clusterFocusZoomLevel(members, getBirdEyeZoomLevel(), BIRD_EYE_ZOOM_MAX);
    const reduceMotion =
      typeof window !== 'undefined'
      && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const worlds = members.map((m) => m.world).filter((w): w is NonNullable<CardData['world']> => !!w);
    let panPx: { dx: number; dy: number } | undefined;
    if (contentRect && contentRect.width > 1 && contentRect.height > 1) {
      panPx = {
        dx: contentRect.left + contentRect.width * 0.5 - screenX,
        dy: contentRect.top + contentRect.height * 0.5 - screenY,
      };
    }
    if (reduceMotion) {
      if (worlds.length > 0) {
        const cx = worlds.reduce((s, w) => s + w.x, 0) / worlds.length;
        const cy = worlds.reduce((s, w) => s + w.y, 0) / worlds.length;
        const cz = worlds.reduce((s, w) => s + w.z, 0) / worlds.length;
        sendMessage('birdEyePanFocusWorld', { worldPos: [cx, cy, cz] });
      }
      animateBirdEyeZoomTo(level, 0);
      return;
    }
    hideBirdEyePinsForCameraAnim(BIRD_EYE_CLUSTER_ZOOM_ANIM_MS);
    animateBirdEyeZoomTo(level, BIRD_EYE_CLUSTER_ZOOM_ANIM_MS, panPx);
  }, [contentRect]);
  /** Keep last decoded stream size so a brief videoWidth=0 during layout resize does not hide pins. */
  const lastStreamPixelSizeRef = useRef<{ width: number; height: number } | null>(null);
  const ttsControllerRef = useRef<SpeechController | null>(null);
  const [ttsPlayingCardKey, setTtsPlayingCardKey] = useState<string | null>(null);
  const [ttsStatusCardKey, setTtsStatusCardKey] = useState<string | null>(null);
  const [ttsPlaybackStatus, setTtsPlaybackStatus] = useState<TtsPlaybackStatus | null>(null);
  const [ttsErrorKey, setTtsErrorKey] = useState<TtsErrorI18nKey | null>(null);

  const birdEyeOverviewMotion = useSyncExternalStore(
    subscribeBirdEyeOverviewMotion,
    getBirdEyeOverviewMotionSnapshot,
  );
  const birdEyeOverviewMotionActive = birdEyeOverviewMotion.pinsHidden;
  const framingBaselineEpoch = birdEyeOverviewMotion.framingBaselineEpoch;

  if (streamPixelSize?.width && streamPixelSize?.height) {
    lastStreamPixelSizeRef.current = streamPixelSize;
  }
  const streamPixelsForMatch = streamPixelSize ?? lastStreamPixelSizeRef.current;

  const kitViewportMatchesStream = useMemo(
    () => kitViewportMatchesStreamPixels(update?.viewport, streamPixelsForMatch),
    [update?.viewport, streamPixelsForMatch],
  );

  const birdEyeOverviewPinsFaded =
    env.currentCamera === 'bird_eye'
    && !directionsPreviewActive
    && birdEyeOverviewMotionActive
    && kitViewportMatchesStream;

  // After cinematic tilt reveal, drop prior Kit screens so settle noise cannot
  // compare against mid-tilt positions and pulse a second hide.
  useEffect(() => {
    if (framingBaselineEpoch === 0) return;
    prevKitPinScreensRef.current.clear();
  }, [framingBaselineEpoch]);

  // WASD / programmatic pan: Kit screen coords still move even when web gestures are idle.
  useEffect(() => {
    if (env.currentCamera !== 'bird_eye' || !update?.items?.length) {
      prevKitPinScreensRef.current.clear();
      prevKitViewportRef.current = null;
      if (env.currentCamera !== 'bird_eye') {
        resetBirdEyeOverviewMotion();
      }
      return;
    }

    if (!kitViewportMatchesStream) {
      prevKitPinScreensRef.current.clear();
      prevKitViewportRef.current = null;
      resetBirdEyeOverviewMotion();
      return;
    }

    const viewport = update.viewport;
    if (!viewport?.width || !viewport?.height) return;

    const prevVp = prevKitViewportRef.current;
    if (
      prevVp &&
      (prevVp.width !== viewport.width || prevVp.height !== viewport.height)
    ) {
      // Stream resolution / viewport remap — not camera motion; do not keep pins hidden.
      prevKitPinScreensRef.current.clear();
      prevKitViewportRef.current = { width: viewport.width, height: viewport.height };
      resetBirdEyeOverviewMotion();
      return;
    }
    prevKitViewportRef.current = { width: viewport.width, height: viewport.height };

    let maxDelta = 0;
    for (const it of update.items) {
      const style = String((it.ui as Record<string, unknown> | undefined)?.style || '');
      if (style !== 'mapMarker' && style !== 'userLocation') continue;
      if (!it.screen) continue;
      const sx = Number(it.screen.x);
      const sy = Number(it.screen.y);
      if (!Number.isFinite(sx) || !Number.isFinite(sy)) continue;
      const prev = prevKitPinScreensRef.current.get(it.id);
      if (prev) {
        maxDelta = Math.max(maxDelta, Math.hypot(sx - prev.x, sy - prev.y));
      }
      prevKitPinScreensRef.current.set(it.id, { x: sx, y: sy });
    }
    // Framing tilt owns a dedicated hide window — ignore Kit deltas so the
    // post-tilt reveal is not immediately re-hidden. Gesture pulses still apply.
    if (
      maxDelta >= 1
      && !isBirdEyeOverviewKitMotionPulseSuppressed()
      && !getBirdEyePinPlacingSnapshot()
    ) {
      pulseBirdEyeOverviewMotion();
    }
  }, [
    update?.timestampMs,
    env.currentCamera,
    update?.items,
    update?.viewport,
    update?.viewport?.width,
    update?.viewport?.height,
    kitViewportMatchesStream,
  ]);

  // Orientation / layout resize remaps browser-side projection — not bird-eye pan.
  useEffect(() => {
    if (env.currentCamera !== 'bird_eye') return;

    const onLayoutChange = () => {
      prevKitPinScreensRef.current.clear();
      prevKitViewportRef.current = null;
      resetBirdEyeOverviewMotion();
    };

    window.addEventListener('resize', onLayoutChange);
    window.addEventListener('orientationchange', onLayoutChange);
    return () => {
      window.removeEventListener('resize', onLayoutChange);
      window.removeEventListener('orientationchange', onLayoutChange);
    };
  }, [env.currentCamera]);

  // Reconnect can leave motion "active" while Kit coords are re-baselined.
  useEffect(() => {
    if (!stream.streamReady) {
      prevKitPinScreensRef.current.clear();
      prevKitViewportRef.current = null;
      lastStreamPixelSizeRef.current = null;
      resetBirdEyeOverviewMotion();
    }
  }, [stream.streamReady]);

  const hiddenStyles = useMemo(
    () => [
      ...(env.currentCamera !== 'bird_eye' || directionsPreviewActive ? ['mapMarker', 'userLocation'] : []),
      ...(ctrl.avatarChatOpen && !navTour.inTour ? ['interactivePointer'] : []),
    ],
    [env.currentCamera, ctrl.avatarChatOpen, directionsPreviewActive, navTour.inTour],
  );
  const autoMoveActive = appUI.streamNavOverlayActive;
  const onAction = useCallback(
    (action: string, payload: InteractionPayload) => {
      chat.interactionActions.dispatch('overlay', action, payload);
    },
    [chat.interactionActions],
  );

  /**
   * Resolve a localized field from the interaction UI object.
   *
   * 1. Optional `titleI18nKey` / `subtitleI18nKey` / `bodyI18nKey` — full i18next
   *    key (e.g. `interactions.map_marker_stadium_entrance.title`, `search.findSeat`);
   *    English fallback is the bare `title` / `subtitle` / `body` from Kit JSON.
   * 2. Kit per-language overrides: `title_sv`, `subtitle_fr`, etc. (legacy).
   */
  const resolveLocalized = useCallback((ui: InteractionPayload, field: string): string | undefined => {
    const i18nKeyField = `${field}I18nKey`;
    const i18nKey = ui[i18nKeyField];
    if (typeof i18nKey === 'string' && i18nKey.trim()) {
      const def = ui[field] != null ? String(ui[field]) : '';
      return String(t(i18nKey.trim(), def ? { defaultValue: def } : {}));
    }
    const lang = (i18n.language || 'en').split('-')[0];
    if (lang && lang !== 'en') {
      const localized = ui[`${field}_${lang}`];
      if (localized) return String(localized);
    }
    return ui[field] != null ? String(ui[field]) : undefined;
  }, [i18n.language, t]);

  const handleSpeakToggle = useCallback(
    (cardKey: string, text: string, voiceProfile?: AvatarVoiceProfile) => {
      if (ttsPlayingCardKey === cardKey) {
        ttsControllerRef.current?.cancel();
        ttsControllerRef.current = null;
        setTtsPlayingCardKey(null);
        setTtsStatusCardKey(null);
        setTtsPlaybackStatus(null);
        setTtsErrorKey(null);
        return;
      }
      setTtsErrorKey(null);
      setTtsPlaybackStatus(null);
      ttsControllerRef.current = speakText(text, {
        uiLang: i18n.language,
        voiceProfile,
        onStart: () => {
          setTtsPlayingCardKey(cardKey);
          setTtsStatusCardKey(cardKey);
          setTtsPlaybackStatus('preparing');
        },
        onStatus: (status) => {
          setTtsPlayingCardKey(cardKey);
          setTtsStatusCardKey(cardKey);
          setTtsPlaybackStatus(status);
        },
        onEnd: () => {
          setTtsPlayingCardKey((prev) => (prev === cardKey ? null : prev));
          setTtsPlaybackStatus(null);
        },
        onError: (error) => {
          setTtsStatusCardKey(cardKey);
          setTtsErrorKey(ttsErrorKeyForCode(error.code));
        },
      });
    },
    [ttsPlayingCardKey, i18n.language],
  );

  const ttsStatusText = ttsErrorKey
    ? t(ttsErrorKey)
    : ttsPlaybackStatus === 'preparing'
      ? t('common.ttsPreparing')
      : ttsPlaybackStatus === 'playing'
        ? t('common.ttsPlaying')
        : '';
  const guidePortraitUrl = npcPortraitSrc({
    avatarId: chat.welcomeAvatarChatConfig.avatarId,
    avatarImage: chat.welcomeAvatarChatConfig.avatarImage,
  });

  // Build localized renderers once per language change.
  const styleRenderers = useMemo(() => {
    const sevLabel = (key: SeverityKey) => t(`severity.${key}`);
    const sevBadge = (key: SeverityKey) => t(`severity.${key}Badge`);
    return buildStyleRenderers(
      {
        listen: t('common.listen'),
        stopListening: t('common.stopListening'),
        watch: t('video.play'),
        watchTitle: (title: string) => t('video.watchTitle', { title }),
        severityLabel: sevLabel,
        severityBadge: sevBadge,
      },
      !autoMoveActive,
      birdEyeOverviewPinsFaded,
      birdEyeOverviewPinsFaded,
      guidePortraitUrl,
    );
  }, [t, autoMoveActive, birdEyeOverviewPinsFaded, guidePortraitUrl]);

  // Cancel any in-flight TTS request/playback on unmount.
  useEffect(() => {
    return () => {
      ttsControllerRef.current?.cancel({ notify: false });
    };
  }, []);

  useEffect(() => {
    const video = document.getElementById(videoElementId) as HTMLVideoElement | null;
    if (!video) return;

    let raf = 0;
    const refresh = () => {
      try {
        const next = computeVideoContentRect(video);
        setContentRect(next);
        const w = video.videoWidth;
        const h = video.videoHeight;
        if (w > 0 && h > 0) {
          setStreamPixelSize((prev) => {
            if (prev?.width === w && prev?.height === h) return prev;
            if (isBirdEyeRef.current) {
              prevKitPinScreensRef.current.clear();
              prevKitViewportRef.current = null;
              resetBirdEyeOverviewMotion();
            }
            return { width: w, height: h };
          });
        } else {
          setStreamPixelSize(null);
        }
      } catch {
        setContentRect(null);
        setStreamPixelSize(null);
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
    video.addEventListener('resize', onResize as EventListener);
    const resizeObserver = typeof ResizeObserver !== 'undefined'
      ? new ResizeObserver(() => onResize())
      : null;
    resizeObserver?.observe(video);

    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', onResize);
      video.removeEventListener('loadedmetadata', onResize);
      video.removeEventListener('resize', onResize as EventListener);
      resizeObserver?.disconnect();
    };
  }, [videoElementId]);

  // Also refresh when new data arrives (covers layout shifts without resize events)
  useEffect(() => {
    const video = document.getElementById(videoElementId) as HTMLVideoElement | null;
    if (!video) return;
    try {
      const next = computeVideoContentRect(video);
      setContentRect(next);
      const w = video.videoWidth;
      const h = video.videoHeight;
      if (w > 0 && h > 0) {
        setStreamPixelSize({ width: w, height: h });
      }
      if (next && env.currentCamera === 'bird_eye') {
        const prev = prevContentRectRef.current;
        if (
          prev &&
          (Math.abs(prev.width - next.width) > 2 || Math.abs(prev.height - next.height) > 2)
        ) {
          prevKitPinScreensRef.current.clear();
          prevKitViewportRef.current = null;
          resetBirdEyeOverviewMotion();
        }
        prevContentRectRef.current = { width: next.width, height: next.height };
      }
    } catch {
      // ignore
    }
  }, [update?.timestampMs, videoElementId, env.currentCamera, update]);

  const cards = useMemo(() => {
    const viewport = update?.viewport;
    if (!update || !viewport || !contentRect) return [];

    const rootRect = rootRef.current?.getBoundingClientRect() ?? { left: 0, top: 0 };

    const hidden = hiddenStyles;
    const birdEyePinsStale =
      env.currentCamera === 'bird_eye' && !kitViewportMatchesStream;
    return update.items
      .filter((it) => {
        if (!it.inView || !it.screen || viewport.width <= 0 || viewport.height <= 0) return false;
        const s = String(it.ui?.style || 'infoCard');
        if (birdEyePinsStale && (s === 'mapMarker' || s === 'userLocation')) return false;
        if (hidden && hidden.length > 0) {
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

        const ui = (it.ui || {}) as InteractionPayload;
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
                primPath: String(ui.routingPrimPath || it.path || ''),
                isAccessible: ui.is_accessible === true || ui.is_accessible === 'true',
                worldPos:
                  it.world
                  && Number.isFinite(it.world.x)
                  && Number.isFinite(it.world.z)
                    ? { x: it.world.x, y: it.world.y, z: it.world.z }
                    : undefined,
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
          world: it.world,
          mapMarkerPayload,
          onAction,
          onSpeak: style === 'speechBubbleBottom'
            ? () => handleSpeakToggle(it.id, localTitle, parseVoiceProfile(ui?.voice ?? ui?.voiceProfile))
            : undefined,
          ttsPlaying: style === 'speechBubbleBottom' ? ttsPlayingCardKey === it.id : false,
          ttsStatusText:
            style === 'speechBubbleBottom' && ttsStatusCardKey === it.id
              ? ttsStatusText
              : undefined,
          ttsStatusError:
            style === 'speechBubbleBottom' &&
            ttsStatusCardKey === it.id &&
            Boolean(ttsErrorKey),
        };
      })
      .filter((card) => {
        if (!autoMoveActive) return true;
        if (card.style === 'speechBubbleBottom') return true;
        return card.y < window.innerHeight - AUTOMOVE_BOTTOM_EXCLUSION_PX;
      });
  }, [
    update,
    contentRect,
    hiddenStyles,
    autoMoveActive,
    onAction,
    handleSpeakToggle,
    ttsPlayingCardKey,
    ttsStatusCardKey,
    ttsStatusText,
    ttsErrorKey,
    resolveLocalized,
    env.currentCamera,
    kitViewportMatchesStream,
  ]);

  const { nonMapMarkerCards, avatarPinClusters, otherMapMarkerCards } = useMemo(() => {
    const nonMapMarkerCards: CardData[] = [];
    const avatarPins: CardData[] = [];
    const otherMapMarkerCards: CardData[] = [];

    for (const card of cards) {
      if (card.style !== 'mapMarker') {
        nonMapMarkerCards.push(card);
        continue;
      }
      if (isAvatarMapPin(card.ui)) avatarPins.push(card);
      else otherMapMarkerCards.push(card);
    }

    return {
      nonMapMarkerCards,
      avatarPinClusters: clusterAvatarMapPins(avatarPins),
      otherMapMarkerCards,
    };
  }, [cards]);

  if (!update || !update.viewport) return null;

  return (
    <div
      ref={rootRef}
      className={`ibox-overlay-root${autoMoveActive ? ' ibox-overlay-root--automove' : ''}${
        birdEyeOverviewPinsFaded ? ' ibox-overlay-root--bird-eye-pins-faded' : ''
      }`}
    >
      {nonMapMarkerCards.map((c) => {
        const renderer = styleRenderers[c.style] || styleRenderers.infoCard;
        return renderer(c);
      })}
      {otherMapMarkerCards.map((c) => (
        <MapMarkerPin
          key={c.key}
          c={c}
          onActivate={handleMapMarkerActivate}
          selectedMapMarkerId={nav.mapMarkerSheet?.id ?? nav.birdEyeMapMarkerFocusId ?? null}
          keyboardTabStop={!autoMoveActive}
          snapTargets={birdEyeOverviewPinsFaded}
          motionHidden={birdEyeOverviewPinsFaded}
        />
      ))}
      {avatarPinClusters.map((cluster) => {
        if (cluster.members.length === 1) {
          const c = cluster.members[0];
          return (
            <MapMarkerPin
              key={c.key}
              c={c}
              onActivate={handleMapMarkerActivate}
              selectedMapMarkerId={nav.mapMarkerSheet?.id ?? nav.birdEyeMapMarkerFocusId ?? null}
              keyboardTabStop={!autoMoveActive}
              snapTargets={birdEyeOverviewPinsFaded}
              motionHidden={birdEyeOverviewPinsFaded}
            />
          );
        }
        const clusterLabel = t('mapMarkers.avatarCluster', { count: cluster.members.length });
        return (
          <AvatarPinCluster
            key={cluster.key}
            x={cluster.x}
            y={cluster.y}
            count={cluster.members.length}
            ariaLabel={clusterLabel}
            onActivate={() => handleAvatarClusterActivate(cluster.members, cluster.x, cluster.y)}
            keyboardTabStop={!autoMoveActive}
            snapTargets={birdEyeOverviewPinsFaded}
            motionHidden={birdEyeOverviewPinsFaded}
          />
        );
      })}
    </div>
  );
};
