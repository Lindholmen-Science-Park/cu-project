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

    const bubbleText = t(cfg.greeting || '');

    const resolveConfigLine = (value: unknown) => {
        const s = String(value ?? '');
        if (!s) return '';
        return s.startsWith('interactions.') ? t(s) : s;
    };

    /** Video book proximity bubble: two-line CTA + Group 163 icon (see `interactions.icon_ipad`). */
    const isIpadVideoBookBubble = String(cfg.iconId || '') === 'ipad' && cfg.mediaType !== 'spatialSound';
    const isSpatialSoundBubble = cfg.mediaType === 'spatialSound';
    const isVr360Bubble = cfg.mediaType === 'video360';

    const spatialBubbleLine1 = t('interactions.icon_headphones.bubbleLine1');
    const spatialLine2 = resolveConfigLine(cfg.soundTitle ?? cfg.title);
    const spatialBubbleAriaLabel =
        isSpatialSoundBubble && spatialLine2 ? `${spatialBubbleLine1} ${spatialLine2}` : undefined;

    const vrBubbleLine1 = t('interactions.icon_vr.bubbleLine1');
    const vrLine2 = resolveConfigLine(cfg.videoTitle ?? cfg.title);
    const vrBubbleAriaLabel =
        isVr360Bubble && vrLine2 ? `${vrBubbleLine1} ${vrLine2}` : undefined;

    const ipadBubbleLine1 = t('interactions.icon_ipad.bubbleLine1', 'Watch Video Book:');
    const ipadTitle = t(cfg.title || '');
    const ipadBubbleAriaLabel =
        isIpadVideoBookBubble && cfg.title ? `${ipadBubbleLine1} ${ipadTitle}` : undefined;

    const pillCtaLayout = isIpadVideoBookBubble || isSpatialSoundBubble || isVr360Bubble;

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
                className={`icon-bubble-btn${pillCtaLayout ? ' icon-bubble-btn--videobook-cta' : ''}`}
                aria-label={ipadBubbleAriaLabel ?? spatialBubbleAriaLabel ?? vrBubbleAriaLabel}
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
                ) : isSpatialSoundBubble ? (
                    <span className="icon-bubble-text icon-bubble-text--stack">
                        <span className="icon-bubble-text-line">{spatialBubbleLine1}</span>
                        <span className="icon-bubble-text-line">{spatialLine2}</span>
                    </span>
                ) : isVr360Bubble ? (
                    <span className="icon-bubble-text icon-bubble-text--stack">
                        <span className="icon-bubble-text-line">{vrBubbleLine1}</span>
                        <span className="icon-bubble-text-line">{vrLine2}</span>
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
