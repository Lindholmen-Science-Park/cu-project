import React from 'react';
import { useTranslation } from 'react-i18next';
import { TeleportMeButtonIcon } from './NavigationIcons';
import './TeleportMeButton.css';

export interface TeleportMeButtonProps {
    onClick: () => void;
    disabled?: boolean;
    /** Tooltip. The visible label is always “Teleport me”. */
    title?: string;
    className?: string;
}

/**
 * Shared “Teleport me” pill. Same chrome as Get directions: filled primary
 * button, lemon teleport glyph. Every sheet uses this — do not restyle a copy.
 */
const TeleportMeButton: React.FC<TeleportMeButtonProps> = ({
    onClick,
    disabled = false,
    title,
    className,
}) => {
    const { t } = useTranslation();
    const classes = ['cu-primary-pill-btn', 'cu-teleport-me-btn', className].filter(Boolean).join(' ');

    return (
        <button
            type="button"
            className={classes}
            onClick={onClick}
            disabled={disabled}
            title={title}
        >
            <TeleportMeButtonIcon aria-hidden />
            <span className="cu-teleport-me-btn__label">{t('common.teleportMe')}</span>
        </button>
    );
};

export default TeleportMeButton;
