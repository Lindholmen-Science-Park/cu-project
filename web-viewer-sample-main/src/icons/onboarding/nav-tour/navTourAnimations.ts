import holdAndDragGif from './hold-and-drag.gif';
import pressToMoveGif from './press-to-move.gif';
import interactGif from './interact.gif';

/** Figma onboarding navigation clips — one per nav-tour step. */
export const NAV_TOUR_ANIMATIONS = {
    look: holdAndDragGif,
    move: pressToMoveGif,
    interact: interactGif,
} as const;

export type NavTourAnimationStep = keyof typeof NAV_TOUR_ANIMATIONS;
