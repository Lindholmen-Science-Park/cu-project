import React from 'react';
import { NAV_TOUR_ANIMATIONS, type NavTourAnimationStep } from '@icons/onboarding/nav-tour/navTourAnimations';

type NavTourStepAnimationProps = {
    step: NavTourAnimationStep;
    className?: string;
};

/** Looping step hint from design GIF (decorative — instructional text is primary). */
export const NavTourStepAnimation: React.FC<NavTourStepAnimationProps> = ({ step, className }) => (
    <img
        key={step}
        className={className}
        src={NAV_TOUR_ANIMATIONS[step]}
        alt=""
        aria-hidden
        draggable={false}
    />
);

export default NavTourStepAnimation;
