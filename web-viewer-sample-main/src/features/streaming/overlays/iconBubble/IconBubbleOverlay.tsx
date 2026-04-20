import React, { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppUI, useControl, useStream, useSpatialSound, useVideo360 } from '../../contexts';
import './IconBubbleOverlay.css';
import type { NearestIconInfo } from '../../hooks/useControlHandlers';

const iconImageModules = import.meta.glob(
    '../../../cu/figma-export-icons/*_avatar.{svg,png,jpg,webp}',
    { eager: true, import: 'default' },
) as Record<string, string>;

function resolveIconImage(filename: string): string | null {
    for (const [path, url] of Object.entries(iconImageModules)) {
        if (path.endsWith(`/${filename}`)) return url;
    }
    return null;
}

const IconBubbleOverlayInner: React.FC<{ icon: NearestIconInfo }> = ({ icon }) => {
    const { t } = useTranslation();
    const appUI = useAppUI();
    const ctrl = useControl();
    const spatialSound = useSpatialSound();
    const video360 = useVideo360();
    const cfg = icon.iconConfig;

    const isSpatialSound = cfg.mediaType === 'spatialSound';
    const isVideo360 = cfg.mediaType === 'video360';
    const spatialSoundTitle = isSpatialSound
        ? (t(cfg.soundTitle || '') || t(cfg.title || ''))
        : '';
    const video360Title = isVideo360
        ? (t(cfg.videoTitle || '') || t(cfg.title || ''))
        : '';
    let bubbleText: string;
    if (isSpatialSound) {
        bubbleText = t('spatialSound.listenButton', { title: spatialSoundTitle });
    } else if (isVideo360) {
        bubbleText = t('video360.watchButton', { title: video360Title });
    } else {
        bubbleText = t(cfg.greeting || '');
    }

    /** Video book proximity bubble: two-line CTA + Group 163 icon (see `interactions.icon_ipad`). */
    const isIpadVideoBookBubble = String(cfg.iconId || '') === 'ipad' && cfg.mediaType !== 'spatialSound';
    const ipadBubbleLine1 = t('interactions.icon_ipad.bubbleLine1', 'Watch Video Book:');
    const ipadTitle = t(cfg.title || '');
    const ipadBubbleAriaLabel =
        isIpadVideoBookBubble && cfg.title ? `${ipadBubbleLine1} ${ipadTitle}` : undefined;

    const iconSrc = useMemo(
        () => resolveIconImage(cfg.iconImage || ''),
        [cfg.iconImage],
    );

    const handleClick = () => {
        if (cfg.mediaType === 'spatialSound') {
            spatialSound.open({
                id: String(cfg.iconId || ''),
                iconId: String(cfg.iconId || ''),
                title: String(cfg.title || ''),
                soundUrl: String(cfg.soundUrl || ''),
                soundTitle: String(cfg.soundTitle || ''),
                captionsUrl: cfg.captionsUrl ? String(cfg.captionsUrl) : undefined,
                primPath: cfg.primPath || undefined,
            });
            return;
        }
        if (cfg.mediaType === 'video360') {
            video360.open({
                id: String(cfg.iconId || ''),
                iconId: String(cfg.iconId || ''),
                title: String(cfg.title || ''),
                videoUrl: String(cfg.videoUrl || ''),
                videoTitle: String(cfg.videoTitle || ''),
                captionsUrl: cfg.captionsUrl ? String(cfg.captionsUrl) : undefined,
                primPath: cfg.primPath || undefined,
            });
            return;
        }
        /* Open frosted chapter menu (`vbook-backdrop`) directly — no hero splash (3D ipad uses splash via `videobook.open`). */
        ctrl.setVideobookShowEntrySplash(false);
        ctrl.setVideobookEntry({
            id: String(cfg.iconId || ''),
            iconId: String(cfg.iconId || ''),
            title: String(cfg.title || ''),
            subtitle: String(cfg.subtitle || ''),
            videoUrl: String(cfg.videoUrl || ''),
            captionsUrl: cfg.captionsUrl ? String(cfg.captionsUrl) : undefined,
            chapters: Array.isArray(cfg.chapters) ? cfg.chapters : [],
        });
        ctrl.setVideobookOpen(true);
    };

    return (
        <div className={`icon-bubble-wrap${appUI.streamNavOverlayActive ? ' icon-bubble-wrap--automove' : ''}`}>
            <button
                type="button"
                className={`icon-bubble-btn${isIpadVideoBookBubble ? ' icon-bubble-btn--videobook-cta' : ''}`}
                aria-label={ipadBubbleAriaLabel}
                onClick={handleClick}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleClick(); }}
            >
                <span className={`icon-bubble-avatar-wrap${isIpadVideoBookBubble ? ' icon-bubble-avatar-wrap--videobook' : ''}`} aria-hidden>
                    {iconSrc ? (
                        <img src={iconSrc} alt="" draggable={false} />
                    ) : (
                        <span className="icon-bubble-avatar-placeholder" />
                    )}
                </span>
                {isIpadVideoBookBubble ? (
                    <span className="icon-bubble-text icon-bubble-text--stack">
                        <span className="icon-bubble-text-line">{ipadBubbleLine1}</span>
                        <span className="icon-bubble-text-line">{ipadTitle}</span>
                    </span>
                ) : (
                    <span className="icon-bubble-text">{bubbleText}</span>
                )}
            </button>
        </div>
    );
};

const IconBubbleOverlay: React.FC = () => {
    const ctrl = useControl();
    const stream = useStream();
    const spatialSound = useSpatialSound();
    const video360 = useVideo360();
    if (
        ctrl.avatarChatOpen ||
        stream.sceneLoading ||
        ctrl.nearestNpc ||
        !ctrl.nearestIcon ||
        ctrl.videobookOpen ||
        spatialSound.isOpen ||
        video360.isOpen
    ) {
        return null;
    }
    return <IconBubbleOverlayInner icon={ctrl.nearestIcon} />;
};

export default IconBubbleOverlay;
