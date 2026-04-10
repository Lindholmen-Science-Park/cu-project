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
    const { i18n } = useTranslation();
    const appUI = useAppUI();
    const ctrl = useControl();
    const cfg = icon.iconConfig;

    const greeting = useMemo(() => {
        const lang = i18n.language;
        if (lang && lang !== 'en') {
            const localized = cfg[`greeting_${lang}`];
            if (localized) return String(localized);
        }
        return String(cfg.greeting || '');
    }, [cfg, i18n.language]);

    const iconSrc = useMemo(
        () => resolveIconImage(cfg.iconImage || ''),
        [cfg.iconImage],
    );

    const handleClick = () => {
        ctrl.setVideobookIconId(cfg.iconId);
        ctrl.setVideobookOpen(true);
    };

    return (
        <div
            className={`icon-bubble-wrap${appUI.seatStreamOverlayActive ? ' icon-bubble-wrap--automove' : ''}`}
            onClick={handleClick}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') handleClick(); }}
            style={{ cursor: 'pointer' }}
        >
            <span className="icon-bubble-avatar-wrap" aria-hidden>
                {iconSrc ? (
                    <img src={iconSrc} alt="" draggable={false} />
                ) : (
                    <span className="icon-bubble-avatar-placeholder" />
                )}
            </span>
            <div className="icon-bubble-body">
                <p className="icon-bubble-text">{greeting}</p>
            </div>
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
        ctrl.videobookOpen
    ) {
        return null;
    }
    return <IconBubbleOverlayInner icon={ctrl.nearestIcon} />;
};

export default IconBubbleOverlay;
