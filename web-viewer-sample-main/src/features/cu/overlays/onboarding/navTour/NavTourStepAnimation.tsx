import React, { useEffect, useState } from 'react';
import {
    NAV_TOUR_ANIMATIONS,
    NAV_TOUR_MOBILE_POINTER_MQ,
    navTourAnimationPlatform,
    type NavTourAnimationStep,
} from '@icons/onboarding/nav-tour/navTourAnimations';

type NavTourStepAnimationProps = {
    step: NavTourAnimationStep;
    className?: string;
};

function useCoarsePointer(): boolean {
    const [coarse, setCoarse] = useState(
        () => typeof window !== 'undefined' && window.matchMedia(NAV_TOUR_MOBILE_POINTER_MQ).matches,
    );

    useEffect(() => {
        const mq = window.matchMedia(NAV_TOUR_MOBILE_POINTER_MQ);
        const onChange = () => setCoarse(mq.matches);
        onChange();
        mq.addEventListener('change', onChange);
        return () => mq.removeEventListener('change', onChange);
    }, []);

    return coarse;
}

/** Looping step hint from design GIF (decorative — instructional text is primary). */
export const NavTourStepAnimation: React.FC<NavTourStepAnimationProps> = ({ step, className }) => {
    const coarsePointer = useCoarsePointer();
    const platform = navTourAnimationPlatform(coarsePointer);

    return (
        <img
            key={`${platform}-${step}`}
            className={className}
            src={NAV_TOUR_ANIMATIONS[platform][step]}
            alt=""
            aria-hidden
            draggable={false}
        />
    );
};

export default NavTourStepAnimation;
