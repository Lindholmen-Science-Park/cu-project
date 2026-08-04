import React from 'react';

interface ControlsMenuActionCardProps {
    iconUrl: string;
    title: string;
    subtitle: string;
    titleAttr: string;
    ariaLabel: string;
    pressed?: boolean;
    ariaPressed?: boolean;
    onClick: (e: React.MouseEvent) => void;
}

const ControlsMenuActionCard: React.FC<ControlsMenuActionCardProps> = ({
    iconUrl,
    title,
    subtitle,
    titleAttr,
    ariaLabel,
    pressed = false,
    ariaPressed,
    onClick,
}) => (
    <button
        type="button"
        className={`cu-figma-action-btn cu-figma-action-btn--featured${pressed ? ' cu-figma-action-btn--pressed' : ''}`}
        title={titleAttr}
        aria-label={ariaLabel}
        aria-pressed={ariaPressed}
        onClick={onClick}
    >
        <div className="cu-figma-action-btn-row">
            <span className="cu-figma-action-btn-icon-wrap cu-figma-action-btn-icon-wrap--featured">
                <img
                    className="cu-figma-action-btn-menu-icon--featured"
                    src={iconUrl}
                    alt=""
                    width={72}
                    height={72}
                    draggable={false}
                />
            </span>
            <span className="cu-figma-action-btn-text-stack">
                <span className="cu-figma-action-btn-title">{title}</span>
                <span className="cu-figma-action-btn-sub">{subtitle}</span>
            </span>
        </div>
    </button>
);

export default ControlsMenuActionCard;
