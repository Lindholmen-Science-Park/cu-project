import React, { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useAppUI, useControl, useStream } from '../../contexts';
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
    const cfg = icon.iconConfig;

    const isSpatialSound = cfg.mediaType === 'spatialSound';
    const spatialSoundTitle = isSpatialSound
        ? (t(cfg.soundTitle || '') || t(cfg.title || ''))
        : '';
    const bubbleText = isSpatialSound
        ? t('spatialSound.listenButton', { title: spatialSoundTitle })
        : t(cfg.greeting || '');

    const iconSrc = useMemo(
        () => resolveIconImage(cfg.iconImage || ''),
        [cfg.iconImage],
    );

    const handleClick = () => {
        if (cfg.mediaType === 'spatialSound') {
            ctrl.setSpatialSoundEntry({
                id: String(cfg.iconId || ''),
                iconId: String(cfg.iconId || ''),
                title: String(cfg.title || ''),
                soundUrl: String(cfg.soundUrl || ''),
                soundTitle: String(cfg.soundTitle || ''),
                primPath: cfg.primPath || undefined,
            });
            ctrl.setSpatialSoundOpen(true);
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
                className="icon-bubble-btn"
                onClick={handleClick}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleClick(); }}
            >
                <span className="icon-bubble-avatar-wrap" aria-hidden>
                    {iconSrc ? (
                        <img src={iconSrc} alt="" draggable={false} />
                    ) : (
                        <span className="icon-bubble-avatar-placeholder" />
                    )}
                </span>
                <span className="icon-bubble-text">{bubbleText}</span>
            </button>
        </div>
    );
};

const IconBubbleOverlay: React.FC = () => {
    const ctrl = useControl();
    const stream = useStream();
    if (
        ctrl.avatarChatOpen ||
        stream.sceneLoading ||
        ctrl.nearestNpc ||
        !ctrl.nearestIcon ||
        ctrl.videobookOpen ||
        ctrl.spatialSoundOpen
    ) {
        return null;
    }
    return <IconBubbleOverlayInner icon={ctrl.nearestIcon} />;
};

export default IconBubbleOverlay;
