import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppUI, useControl, useStream, useSpatialSound, useVideo360 } from '../../contexts';
import { unlockSharedAudioContext } from '../../audio/sharedAudioContext';
import { resolveInteractionConfigString, resolveMediaUrl, resolveCmsMediaUrl } from '../../utils/cmsLocalizedString';
import { resolvePoiLocalizedTitle } from '../../utils/poiLocalizedTitle';
import './IconBubbleOverlay.css';
import type { NearestIconInfo } from '../../hooks/useControlHandlers';
import { resolveIconBubbleAvatarUrl } from '@icons/iconBubbleAvatars';
import {
    HeadphonesIcon,
    Video360Icon,
    VideoBookIcon,
} from '@icons/FigmaIcons';
import { resolveRestroomCoinType, RestroomCoinPillIcon } from '../../widgets/RestroomIcons';
import { resolveGeneralCoinPillType, GeneralCoinPillIcon } from '../../widgets/CoinPillIcons';

/** During auto-move, keep a bottom pill readable even when proximity clears quickly. */
const AUTOMOVE_BUBBLE_MIN_MS = 2000;

const IconBubbleOverlayInner: React.FC<{ icon: NearestIconInfo }> = ({ icon }) => {
    const { t, i18n } = useTranslation();
    const appUI = useAppUI();
    const ctrl = useControl();
    const spatialSound = useSpatialSound();
    const video360 = useVideo360();
    const cfg = icon.iconConfig;

    const bubbleText = resolveInteractionConfigString(cfg.greeting, i18n.language, t);

    const resolveConfigLine = (value: unknown) =>
        resolveInteractionConfigString(value, i18n.language, t);

    /** Videobook proximity bubble: shared CTA line + per-entry title from CMS. */
    const isVideobookBubble = cfg.mediaType === 'videobook';
    const isSpatialSoundBubble = cfg.mediaType === 'spatialSound';
    const isVr360Bubble = cfg.mediaType === 'video360';
    const isCoinPoiBubble = cfg.mediaType === 'coinPoi';

    const spatialBubbleLine1 = t('interactions.icon_headphones.bubbleLine1');
    const spatialLine2 = resolveConfigLine(cfg.soundTitle ?? cfg.title);
    const spatialBubbleAriaLabel =
        isSpatialSoundBubble && spatialLine2 ? `${spatialBubbleLine1} ${spatialLine2}` : undefined;

    const vrBubbleLine1 = t('interactions.icon_vr.bubbleLine1');
    const vrLine2 = resolveConfigLine(cfg.videoTitle ?? cfg.title);
    const vrBubbleAriaLabel =
        isVr360Bubble && vrLine2 ? `${vrBubbleLine1} ${vrLine2}` : undefined;

    const videobookBubbleLine1 = t('interactions.icon_ipad.bubbleLine1');
    const videobookLine2 = resolveConfigLine(cfg.title);
    const videobookBubbleAriaLabel =
        isVideobookBubble && videobookLine2
            ? `${videobookBubbleLine1} ${videobookLine2}`
            : undefined;

    /** POI coin proximity pill: localized title from metadata, else Kit label. */
    const coinTitle = useMemo(() => {
        if (!isCoinPoiBubble) return '';
        const md = (cfg.metadata && typeof cfg.metadata === 'object' ? cfg.metadata : {}) as Record<string, unknown>;
        const localized = resolvePoiLocalizedTitle(String(cfg.poiType || ''), md, t);
        return localized || String(cfg.title || cfg.displayName || '');
    }, [isCoinPoiBubble, cfg.metadata, cfg.poiType, cfg.title, cfg.displayName, cfg.mediaType, t]);
    const coinBubbleAriaLabel = isCoinPoiBubble && coinTitle ? coinTitle : undefined;

    const isRichMediaBubble = isVideobookBubble || isSpatialSoundBubble || isVr360Bubble;
    /** Shared Figma “Rich medias” pill (hug content) — media icons + coin POIs. */
    const usesSharedPillCta = isRichMediaBubble || isCoinPoiBubble;

    const coinType = String(cfg.coinType || '');
    const labelIcon = cfg.labelIcon ? String(cfg.labelIcon) : undefined;
    const restroomCoinType = isCoinPoiBubble
        ? resolveRestroomCoinType(coinType, labelIcon)
        : null;
    const generalCoinPillType = isCoinPoiBubble && !restroomCoinType
        ? resolveGeneralCoinPillType(coinType, labelIcon)
        : null;
    const figmaCoinPillType = restroomCoinType ?? generalCoinPillType;

    const richMediaLabel = isVideobookBubble
        ? `${videobookBubbleLine1} ${videobookLine2}`.trim()
        : isSpatialSoundBubble
            ? `${spatialBubbleLine1} ${spatialLine2}`.trim()
            : isVr360Bubble
                ? `${vrBubbleLine1} ${vrLine2}`.trim()
                : '';

    const pillLabel = isRichMediaBubble
        ? richMediaLabel
        : isCoinPoiBubble
            ? coinTitle
            : bubbleText;

    const avatarWrapClass = isRichMediaBubble || figmaCoinPillType
        ? ' icon-bubble-avatar-wrap--rich-media'
        : isCoinPoiBubble
            ? ' icon-bubble-avatar-wrap--coin'
            : '';

    const iconSrc = useMemo(
        () => resolveIconBubbleAvatarUrl(cfg.iconImage || ''),
        [cfg.iconImage],
    );

    const handleClick = () => {
        if (cfg.mediaType === 'coinPoi') {
            ctrl.setCoinPoiPayload({
                poiType: String(cfg.poiType || ''),
                xformId: String(cfg.xformId || ''),
                coinType: String(cfg.coinType || ''),
                primPath: cfg.primPath ? String(cfg.primPath) : undefined,
                displayName: cfg.displayName ? String(cfg.displayName) : (coinTitle || undefined),
                labelIcon,
                metadata: (cfg.metadata && typeof cfg.metadata === 'object')
                    ? (cfg.metadata as Record<string, unknown>)
                    : {},
            });
            ctrl.setCoinPoiOpen(true);
            return;
        }
        if (cfg.mediaType === 'spatialSound') {
            void unlockSharedAudioContext();
            spatialSound.open({
                id: String(cfg.iconId || ''),
                iconId: String(cfg.iconId || ''),
                title: resolveConfigLine(cfg.title),
                soundUrl: resolveCmsMediaUrl(cfg.soundUrl),
                soundTitle: resolveConfigLine(cfg.soundTitle),
                captionsUrl: resolveMediaUrl(cfg.captionsUrl, i18n.language) || undefined,
                primPath: cfg.primPath || undefined,
            });
            return;
        }
        if (cfg.mediaType === 'video360') {
            void unlockSharedAudioContext();
            video360.open({
                id: String(cfg.iconId || ''),
                iconId: String(cfg.iconId || ''),
                title: resolveConfigLine(cfg.title),
                videoUrl: resolveCmsMediaUrl(cfg.videoUrl),
                videoTitle: resolveConfigLine(cfg.videoTitle),
                captionsUrl: resolveMediaUrl(cfg.captionsUrl, i18n.language) || undefined,
                primPath: cfg.primPath || undefined,
            });
            return;
        }
        /* Same flow as 3D ipad click (`videobook.open`): hero splash → auto-open player with full autoplay. */
        ctrl.setVideobookShowEntrySplash(true);
        const chapters = Array.isArray(cfg.chapters) ? cfg.chapters : [];
        ctrl.setVideobookEntry({
            id: String(cfg.iconId || ''),
            iconId: String(cfg.iconId || ''),
            title: resolveConfigLine(cfg.title),
            videoUrl: resolveCmsMediaUrl(cfg.videoUrl),
            captionsUrl: resolveMediaUrl(cfg.captionsUrl, i18n.language) || undefined,
            chapters: chapters.map((ch: { id?: string; label?: unknown; timestampSeconds?: number }) => ({
                id: String(ch.id || ''),
                label: resolveConfigLine(ch.label),
                timestampSeconds: Number(ch.timestampSeconds || 0),
            })),
        });
        ctrl.setVideobookOpen(true);
    };

    return (
        <div className={`icon-bubble-wrap${appUI.streamNavOverlayActive ? ' icon-bubble-wrap--automove' : ''}`}>
            <button
                type="button"
                tabIndex={appUI.streamNavOverlayActive ? -1 : 0}
                className={`icon-bubble-btn${usesSharedPillCta ? ' icon-bubble-btn--rich-media' : ''}`}
                aria-label={videobookBubbleAriaLabel ?? spatialBubbleAriaLabel ?? vrBubbleAriaLabel ?? coinBubbleAriaLabel}
                onClick={handleClick}
            >
                <span className={`icon-bubble-avatar-wrap${avatarWrapClass}`} aria-hidden>
                    {restroomCoinType ? (
                        <RestroomCoinPillIcon coinType={coinType} aria-hidden />
                    ) : generalCoinPillType ? (
                        <GeneralCoinPillIcon coinType={coinType} labelIcon={labelIcon} aria-hidden />
                    ) : isVideobookBubble ? (
                        <VideoBookIcon className="icon-bubble-coin-glyph" width={20} height={20} fit="contain" aria-hidden />
                    ) : isVr360Bubble ? (
                        <Video360Icon className="icon-bubble-coin-glyph" width={20} height={20} fit="contain" aria-hidden />
                    ) : isSpatialSoundBubble ? (
                        <HeadphonesIcon className="icon-bubble-coin-glyph" width={20} height={20} fit="contain" aria-hidden />
                    ) : iconSrc ? (
                        <img src={iconSrc} alt="" draggable={false} />
                    ) : (
                        <span className="icon-bubble-avatar-placeholder" />
                    )}
                </span>
                <span className="icon-bubble-text">{pillLabel}</span>
            </button>
        </div>
    );
};

/**
 * During stream auto-move, Kit nearest updates can clear within a few frames as the
 * player passes a coin/kiosk. Hold the last shown pill for {@link AUTOMOVE_BUBBLE_MIN_MS}
 * so labels stay readable; a new nearest icon switches immediately and restarts the hold.
 * Outside auto-move, display tracks Kit 1:1.
 * When {@link suppressed}, drop the hold so a later un-suppress does not revive a stale pill.
 */
function useAutomoveStickyIcon(
    liveIcon: NearestIconInfo | null,
    automoveActive: boolean,
    suppressed: boolean,
): NearestIconInfo | null {
    const [held, setHeld] = useState<NearestIconInfo | null>(liveIcon);
    const shownAtRef = useRef(0);
    const clearTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const heldIdRef = useRef<string | null>(liveIcon?.id ?? null);

    useEffect(() => {
        const clearPending = () => {
            if (clearTimerRef.current != null) {
                clearTimeout(clearTimerRef.current);
                clearTimerRef.current = null;
            }
        };

        if (suppressed) {
            clearPending();
            heldIdRef.current = null;
            setHeld(null);
            return;
        }

        if (!automoveActive) {
            clearPending();
            heldIdRef.current = liveIcon?.id ?? null;
            setHeld(liveIcon);
            return;
        }

        if (liveIcon) {
            clearPending();
            if (heldIdRef.current !== liveIcon.id) {
                shownAtRef.current = performance.now();
                heldIdRef.current = liveIcon.id;
            }
            setHeld(liveIcon);
            return;
        }

        // Kit cleared nearest — keep showing until the minimum dwell elapses.
        if (!heldIdRef.current) {
            setHeld(null);
            return;
        }

        const remaining = AUTOMOVE_BUBBLE_MIN_MS - (performance.now() - shownAtRef.current);
        if (remaining <= 0) {
            clearPending();
            heldIdRef.current = null;
            setHeld(null);
            return;
        }

        if (clearTimerRef.current == null) {
            clearTimerRef.current = setTimeout(() => {
                clearTimerRef.current = null;
                heldIdRef.current = null;
                setHeld(null);
            }, remaining);
        }
    }, [liveIcon, automoveActive, suppressed]);

    useEffect(() => () => {
        if (clearTimerRef.current != null) {
            clearTimeout(clearTimerRef.current);
            clearTimerRef.current = null;
        }
    }, []);

    if (suppressed) return null;
    return automoveActive ? held : liveIcon;
}

const IconBubbleOverlay: React.FC = () => {
    const ctrl = useControl();
    const appUI = useAppUI();
    const stream = useStream();
    const spatialSound = useSpatialSound();
    const video360 = useVideo360();
    const suppressed =
        ctrl.avatarChatOpen ||
        stream.sceneLoading ||
        !!ctrl.nearestNpc ||
        ctrl.videobookOpen ||
        spatialSound.isOpen ||
        video360.isOpen;
    const displayIcon = useAutomoveStickyIcon(
        ctrl.nearestIcon,
        appUI.streamNavOverlayActive,
        suppressed,
    );

    if (!displayIcon) {
        return null;
    }
    return <IconBubbleOverlayInner key={displayIcon.id} icon={displayIcon} />;
};

export default IconBubbleOverlay;
