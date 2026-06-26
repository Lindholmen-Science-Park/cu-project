import React, { useCallback, useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import PanelCloseButton from '../../../controls/PanelCloseButton';
import { useModalAccessibility } from '../../../../streaming/hooks/useModalAccessibility';
import { useNavTour } from './NavTourContext';
import type { NavTourStep } from './navTourConstants';
import NavTourStepAnimation from './NavTourStepAnimation';
import './NavTourOverlay.css';

function stepMessageKey(step: NavTourStep): string {
    switch (step) {
        case 'look':
            return 'onboarding.navTour.stepLook';
        case 'move':
            return 'onboarding.navTour.stepMove';
        case 'interact':
            return 'onboarding.navTour.stepInteract';
    }
}

function NavTourAnimBadge({ step }: { step: NavTourStep }) {
    return (
        <div className="nav-tour-overlay__anim-badge">
            <NavTourStepAnimation step={step} className="nav-tour-overlay__anim" />
        </div>
    );
}

const NavTourOverlay: React.FC = () => {
    const { t } = useTranslation();
    const navTour = useNavTour();
    const overlayRef = useRef<HTMLDivElement>(null);
    const { step, cancelNavTour, handleMoveStepTap } = navTour;

    // Do not use useCuModalBackgroundInert here — it marks #main-div inert, which
    // contains #remote-video and blocks drag-to-look / stream clicks for all tour steps.
    useModalAccessibility(overlayRef, { enabled: step !== null });

    useEffect(() => {
        if (!step) return;
        overlayRef.current?.querySelector<HTMLButtonElement>('.cu-panel-close-btn')?.focus();
    }, [step]);

    useEffect(() => {
        if (!step) return;
        const onKeyDown = (evt: KeyboardEvent) => {
            if (evt.key === 'Escape') {
                evt.preventDefault();
                cancelNavTour();
            }
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [step, cancelNavTour]);

    const onMoveHotspotClick = useCallback(() => {
        handleMoveStepTap();
    }, [handleMoveStepTap]);

    if (!step) return null;

    const stepText = t(stepMessageKey(step));

    return (
        <div
            ref={overlayRef}
            className="nav-tour-overlay"
            role="dialog"
            aria-modal="true"
            aria-labelledby="nav-tour-step-text"
        >
            <PanelCloseButton
                className="nav-tour-overlay__close-btn"
                onClick={cancelNavTour}
                ariaLabel={t('onboarding.navTour.close')}
            />

            <div className="nav-tour-overlay__panel">
                <div className="nav-tour-overlay__panel-fx" aria-hidden>
                    <div className="nav-tour-overlay__blur-step nav-tour-overlay__blur-step--1" />
                    <div className="nav-tour-overlay__blur-step nav-tour-overlay__blur-step--2" />
                    <div className="nav-tour-overlay__blur-step nav-tour-overlay__blur-step--3" />
                    <div className="nav-tour-overlay__blur-step nav-tour-overlay__blur-step--4" />
                    <div className="nav-tour-overlay__blur-step nav-tour-overlay__blur-step--5" />
                </div>
                <div className="nav-tour-overlay__panel-tint" aria-hidden />

                <div className="nav-tour-overlay__content">
                    <div className="nav-tour-overlay__hint">
                        {step === 'move' ? (
                            <button
                                type="button"
                                className="nav-tour-overlay__move-hotspot"
                                aria-label={t('onboarding.navTour.moveHotspotLabel')}
                                onClick={onMoveHotspotClick}
                            >
                                <NavTourAnimBadge step="move" />
                            </button>
                        ) : (
                            <div className="nav-tour-overlay__anim-wrap">
                                <NavTourAnimBadge step={step} />
                            </div>
                        )}

                        <p id="nav-tour-step-text" className="nav-tour-overlay__text">
                            {stepText}
                        </p>
                        <p className="sr-only" role="status" aria-live="polite" aria-atomic="true">
                            {stepText}
                        </p>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default NavTourOverlay;
