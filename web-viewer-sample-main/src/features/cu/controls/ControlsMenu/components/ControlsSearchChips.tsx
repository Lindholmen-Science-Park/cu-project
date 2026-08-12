import React from 'react';
import { useTranslation } from 'react-i18next';
import {
    SEARCH_CHIP_FIND_SEAT,
    SEARCH_CHIP_FIND_TOILET,
    SEARCH_CHIP_FIND_QUIET,
} from '../../../constants';
import type { CUControlsSearchChipIntent } from '../../../types';

interface SearchSuggestionChip {
    labelKey: string;
    intent: CUControlsSearchChipIntent;
    icon: string;
    comingSoon?: boolean;
}

interface ControlsSearchChipsProps {
    chips: readonly SearchSuggestionChip[];
    searchText: string;
    activeSearchChipIntent: CUControlsSearchChipIntent | null;
    onChipClick: (chipLabelKey: string, intent: CUControlsSearchChipIntent) => void;
}

function chipModifierClass(labelKey: string): string {
    if (labelKey === SEARCH_CHIP_FIND_SEAT) return ' cu-controls-search-chip--find-seat';
    if (labelKey === SEARCH_CHIP_FIND_TOILET) return ' cu-controls-search-chip--toilet';
    if (labelKey === SEARCH_CHIP_FIND_QUIET) return ' cu-controls-search-chip--quiet';
    return '';
}

const ControlsSearchChips: React.FC<ControlsSearchChipsProps> = ({
    chips,
    searchText,
    activeSearchChipIntent,
    onChipClick,
}) => {
    const { t } = useTranslation();
    const normalizedSearch = searchText.trim().toLowerCase();

    return (
        <section className="cu-controls-search-section">
            <div
                className="cu-controls-search-chips"
                role="group"
                aria-label={t('controls.searchSuggestions')}
            >
                {chips.length === 0 ? (
                    <p className="cu-controls-search-chips-empty" role="status">
                        {t('controls.noMatchingSuggestions')}
                    </p>
                ) : (
                    chips.map((chip) => {
                        const filterMatchesChip =
                            normalizedSearch === t(chip.labelKey).trim().toLowerCase();
                        const chipPressed =
                            filterMatchesChip || activeSearchChipIntent === chip.intent;

                        return (
                            <button
                                key={chip.labelKey}
                                type="button"
                                aria-pressed={chipPressed}
                                className={`cu-controls-search-chip${chipModifierClass(chip.labelKey)}${chipPressed ? ' cu-controls-search-chip--pressed' : ''}${chip.comingSoon ? ' cu-controls-search-chip--coming-soon' : ''}`}
                                disabled={chip.comingSoon}
                                onClick={() => onChipClick(chip.labelKey, chip.intent)}
                            >
                                <span
                                    className="cu-controls-search-chip-icon"
                                    style={{ backgroundImage: `url(${chip.icon})` }}
                                    aria-hidden
                                />
                                <span className="cu-controls-search-chip-label">{t(chip.labelKey)}</span>
                            </button>
                        );
                    })
                )}
            </div>
        </section>
    );
};

export default ControlsSearchChips;
