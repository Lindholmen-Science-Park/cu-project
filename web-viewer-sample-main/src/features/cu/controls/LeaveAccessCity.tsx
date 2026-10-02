import React, { useCallback, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { Cross02Icon, FeedbackIcon, PersonWalkingOutIcon } from '@icons/FigmaIcons';
import { useModalAccessibility } from '../../streaming/hooks/useModalAccessibility';
import { CU_LEAVE_ACCESSCITY_EVENT } from '../../streaming/streamUtils';
import './CuPillButton.css';
import './CuPrimaryPillButton.css';
import './LeaveAccessCity.css';

/** Flip on when feedback has a destination. Markup and styles stay in place. */
const SHOW_LEAVE_FEEDBACK = false;

interface LeaveAccessCityButtonProps {
    onClick: (event: React.MouseEvent<HTMLButtonElement>) => void;
}

/** Purple 48px leave control. Same slot on first person, overview, and the main menu. */
export const LeaveAccessCityButton: React.FC<LeaveAccessCityButtonProps> = ({ onClick }) => {
    const { t } = useTranslation();
    const label = t('controls.leaveAccessCity');

    return (
        <button
            type="button"
            className="cu-leave-accesscity-btn"
            onClick={onClick}
            aria-label={label}
            title={label}
        >
            <PersonWalkingOutIcon width={24} height={24} />
        </button>
    );
};

interface LeaveAccessCityDialogProps {
    open: boolean;
    onStay: () => void;
}

export const LeaveAccessCityDialog: React.FC<LeaveAccessCityDialogProps> = ({ open, onStay }) => {
    const { t } = useTranslation();
    const panelRef = useRef<HTMLDivElement>(null);
    const stayRef = useRef<HTMLButtonElement>(null);

    useModalAccessibility(panelRef, { enabled: open, initialFocusRef: stayRef });

    useEffect(() => {
        if (!open) return;
        const onKey = (event: KeyboardEvent) => {
            if (event.key !== 'Escape') return;
            event.preventDefault();
            event.stopImmediatePropagation();
            onStay();
        };
        window.addEventListener('keydown', onKey, true);
        return () => window.removeEventListener('keydown', onKey, true);
    }, [open, onStay]);

    const handleBackdropClick = useCallback(() => {
        onStay();
    }, [onStay]);

    const handlePanelClick = useCallback((event: React.MouseEvent) => {
        event.stopPropagation();
    }, []);

    const handleLeave = useCallback(() => {
        window.dispatchEvent(new Event(CU_LEAVE_ACCESSCITY_EVENT));
    }, []);

    if (!open) return null;

    return createPortal(
        <div className="cu-leave-dialog-backdrop" role="presentation" onClick={handleBackdropClick}>
            <div
                ref={panelRef}
                className="cu-leave-dialog"
                role="alertdialog"
                aria-modal="true"
                aria-labelledby="cu-leave-dialog-title"
                onClick={handlePanelClick}
            >
                <h2 id="cu-leave-dialog-title" className="cu-leave-dialog__title">
                    {t('controls.leaveConfirmTitle')}
                </h2>
                <button
                    type="button"
                    className="cu-pill-btn cu-leave-dialog__choice"
                    onClick={handleLeave}
                >
                    <PersonWalkingOutIcon width={24} height={24} />
                    {t('controls.leaveConfirmYes')}
                </button>
                <button
                    ref={stayRef}
                    type="button"
                    className="cu-primary-pill-btn cu-leave-dialog__choice"
                    onClick={onStay}
                >
                    <Cross02Icon width={24} height={24} />
                    {t('controls.leaveConfirmStay')}
                </button>
                {SHOW_LEAVE_FEEDBACK && (
                    <button type="button" className="cu-leave-dialog__feedback">
                        <FeedbackIcon width={24} height={24} />
                        {t('controls.leaveConfirmFeedback')}
                    </button>
                )}
            </div>
        </div>,
        document.body,
    );
};
