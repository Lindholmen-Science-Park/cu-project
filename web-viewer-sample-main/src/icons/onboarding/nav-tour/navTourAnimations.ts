import holdAndDragMobileGif from './mobile/hold-and-drag.gif';
import pressToMoveMobileGif from './mobile/press-to-move.gif';
import interactMobileGif from './mobile/interact.gif';
import holdAndDragDesktopGif from './desktop/HoldAndDrag_desktop.gif';
import pressToMoveDesktopGif from './desktop/PressToMove_desktop.gif';
import interactDesktopGif from './desktop/Interact_desktop.gif';

/** Figma onboarding navigation clips — one per nav-tour step, per pointer platform. */
export const NAV_TOUR_ANIMATIONS = {
    mobile: {
        look: holdAndDragMobileGif,
        move: pressToMoveMobileGif,
        interact: interactMobileGif,
    },
    desktop: {
        look: holdAndDragDesktopGif,
        move: pressToMoveDesktopGif,
        interact: interactDesktopGif,
    },
} as const;

export type NavTourAnimationPlatform = keyof typeof NAV_TOUR_ANIMATIONS;
export type NavTourAnimationStep = keyof typeof NAV_TOUR_ANIMATIONS.mobile;

/** Phones and tablets report a coarse pointer; mouse and trackpad stay desktop. */
export const NAV_TOUR_MOBILE_POINTER_MQ = '(pointer: coarse)';

export function navTourAnimationPlatform(coarsePointer: boolean): NavTourAnimationPlatform {
    return coarsePointer ? 'mobile' : 'desktop';
}
