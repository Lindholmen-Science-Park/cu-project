import React, { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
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

interface IconBubbleOverlayProps {
    icon: NearestIconInfo;
    autoMoveActive?: boolean;
    onAction?: (action: string, payload: Record<string, any>) => void;
}

const IconBubbleOverlay: React.FC<IconBubbleOverlayProps> = ({ icon, autoMoveActive, onAction }) => {
    const { i18n } = useTranslation();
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
        onAction?.('videobook.open', { iconId: cfg.iconId });
    };

    return (
        <div
            className={`icon-bubble-wrap${autoMoveActive ? ' icon-bubble-wrap--automove' : ''}`}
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

export default IconBubbleOverlay;
