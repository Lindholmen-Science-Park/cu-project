import React from 'react';
import './ExportShareChannelButton.css';

export interface ExportShareChannelButtonProps {
    iconSrc: string;
    iconWidth: number;
    iconHeight: number;
    label: string;
    /** Live region or hint id (e.g. copy-link status). */
    ariaDescribedBy?: string;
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
    onClick,
}) => (
    <button
        type="button"
        className="cu-export-share-channel-btn"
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
