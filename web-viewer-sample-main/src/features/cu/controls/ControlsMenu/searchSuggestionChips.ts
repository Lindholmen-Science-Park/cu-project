import type { ComponentType, CSSProperties } from 'react';
import {
    CardFindSeatIcon,
    CardQuietAreaIcon,
    CardUnisexToiletsIcon,
    type FigmaIconProps,
} from '@icons/FigmaIcons';
import type { CUControlsSearchChipIntent } from '../../types';

/**
 * Search landing cards. Append one entry and a `search.*` locale key to add a card.
 * `intent` must be a wired `CUControlsSearchChipIntent` — that is what the click opens.
 * `pressedBackground` is optional; without it the card keeps `background` while selected.
 */
export interface SearchSuggestionChip {
    labelKey: string;
    intent: CUControlsSearchChipIntent;
    Icon: ComponentType<FigmaIconProps>;
    background: string;
    pressedBackground?: string;
    pressedColor?: string;
    comingSoon?: boolean;
}

export const SEARCH_SUGGESTION_CHIPS: readonly SearchSuggestionChip[] = [
    {
        labelKey: 'search.cardFindSeat',
        intent: 'seat',
        Icon: CardFindSeatIcon,
        background: '#9ecdff',
        pressedBackground: '#3731e5',
        pressedColor: '#f6f6f6',
    },
    {
        labelKey: 'search.cardToilets',
        intent: 'restroom',
        Icon: CardUnisexToiletsIcon,
        background: '#9edfd9',
    },
    {
        labelKey: 'search.cardQuietArea',
        intent: 'quiet',
        Icon: CardQuietAreaIcon,
        background: '#fdd7b7',
    },
];

export function searchCardStyle(chip: SearchSuggestionChip): CSSProperties {
    const style: Record<string, string> = {
        '--cu-search-card-bg': chip.background,
    };
    if (chip.pressedBackground) style['--cu-search-card-pressed-bg'] = chip.pressedBackground;
    if (chip.pressedColor) style['--cu-search-card-pressed-color'] = chip.pressedColor;
    return style as CSSProperties;
}
