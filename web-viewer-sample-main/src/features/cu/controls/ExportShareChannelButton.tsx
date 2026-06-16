import React from 'react';
import './ExportShareChannelButton.css';

export interface ExportShareChannelButtonProps {
    iconSrc: string;
    iconWidth: number;
    iconHeight: number;
    label: string;
    /** Live region or hint id (e.g. copy-link status). */
    ariaDescribedBy?: string;
    /** `md` — export modal (48px); `lg` — onboarding CTA (56px). */
    size?: 'md' | 'lg';
    className?: string;
    onClick: () => void;
}

/**
 * Figma export-modal share row — off-white pill with icon + label (reused per channel).
 */
const ExportShareChannelButton: React.FC<ExportShareChannelButtonProps> = ({
    iconSrc,
    iconWidth,
    iconHeight,
    label,
    ariaDescribedBy,
    size = 'md',
    className,
    onClick,
}) => (
    <button
        type="button"
        className={[
            'cu-export-share-channel-btn',
            size === 'lg' ? 'cu-export-share-channel-btn--lg' : '',
            className,
        ]
            .filter(Boolean)
            .join(' ')}
        aria-describedby={ariaDescribedBy}
        onClick={onClick}
    >
        <img
            className="cu-export-share-channel-btn__icon"
            src={iconSrc}
            alt=""
            width={iconWidth}
            height={iconHeight}
            aria-hidden
        />
        <span className="cu-export-share-channel-btn__label">{label}</span>
    </button>
);

export default ExportShareChannelButton;
