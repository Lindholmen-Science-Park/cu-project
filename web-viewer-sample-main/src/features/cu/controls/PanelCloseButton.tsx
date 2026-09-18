import React from 'react';
import { useTranslation } from 'react-i18next';
import { PanelCloseIcon } from './settings-icons/SettingsIcons';
import './PanelCloseButton.css';

interface PanelCloseButtonProps {
    onClick: (e: React.MouseEvent<HTMLButtonElement>) => void;
    className?: string;
    ariaLabel?: string;
    title?: string;
}

const PanelCloseButton: React.FC<PanelCloseButtonProps> = ({
    onClick,
    className,
    ariaLabel,
    title,
}) => {
    const { t } = useTranslation();

    return (
        <button
            type="button"
            className={className ? `cu-panel-close-btn ${className}` : 'cu-panel-close-btn'}
            onPointerDown={(e) => e.stopPropagation()}
            onClick={onClick}
            aria-label={ariaLabel ?? t('common.close')}
            title={title ?? ariaLabel ?? t('common.close')}
        >
            <PanelCloseIcon />
        </button>
    );
};

export default PanelCloseButton;
