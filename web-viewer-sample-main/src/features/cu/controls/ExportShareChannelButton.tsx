import React from 'react';
import './CuPillButton.css';
import './ExportShareChannelButton.css';

export interface ExportShareChannelButtonProps {
    /** Figma share-channel glyph (export modal). */
    icon?: React.ReactNode;
    /** Legacy img src for non-export CTAs (e.g. onboarding). */
    iconSrc?: string;
    iconWidth?: number;
    iconHeight?: number;
    label: string;
    /** Live region or hint id (e.g. copy-link status). */
    ariaDescribedBy?: string;
    /** `md` — export modal (48px); `lg` — onboarding CTA (56px). */
    size?: 'md' | 'lg';
    className?: string;
    disabled?: boolean;
    onClick: () => void;
}

/**
 * Figma export-modal share row — off-white pill with icon + label (reused per channel).
 */
const ExportShareChannelButton: React.FC<ExportShareChannelButtonProps> = ({
    icon,
    iconSrc,
    iconWidth = 24,
    iconHeight = 24,
    label,
    ariaDescribedBy,
    size = 'md',
    className,
    disabled = false,
    onClick,
}) => (
    <button
        type="button"
        className={[
            'cu-pill-btn',
            'cu-export-share-channel-btn',
            size === 'lg' ? 'cu-export-share-channel-btn--lg' : '',
            className,
        ]
            .filter(Boolean)
            .join(' ')}
        aria-describedby={ariaDescribedBy}
        disabled={disabled}
        onClick={onClick}
    >
        {icon ?? (
            <img
                className="cu-export-share-channel-btn__icon"
                src={iconSrc}
                alt=""
                width={iconWidth}
                height={iconHeight}
                aria-hidden
            />
        )}
        <span className="cu-export-share-channel-btn__label">{label}</span>
    </button>
);

export default ExportShareChannelButton;
