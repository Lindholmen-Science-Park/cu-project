import React from 'react';
import { useTranslation } from 'react-i18next';
import type { CUControlsSearchChipIntent } from '../../../types';
import {
    searchCardStyle,
    type SearchSuggestionChip,
} from '../searchSuggestionChips';

interface ControlsSearchChipsProps {
    chips: readonly SearchSuggestionChip[];
    searchText: string;
    activeSearchChipIntent: CUControlsSearchChipIntent | null;
    onChipClick: (chipLabelKey: string, intent: CUControlsSearchChipIntent) => void;
}

function chipClassName(chip: SearchSuggestionChip, pressed: boolean): string {
    const names = ['cu-controls-search-chip'];
    if (pressed) names.push('cu-controls-search-chip--pressed');
    if (chip.pressedBackground) names.push('cu-controls-search-chip--has-pressed');
    if (chip.comingSoon) names.push('cu-controls-search-chip--coming-soon');
    return names.join(' ');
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
                        const Icon = chip.Icon;

                        return (
                            <button
                                key={chip.labelKey}
                                type="button"
                                aria-pressed={chipPressed}
                                className={chipClassName(chip, chipPressed)}
                                style={searchCardStyle(chip)}
                                disabled={chip.comingSoon}
                                onClick={() => onChipClick(chip.labelKey, chip.intent)}
                            >
                                <Icon className="cu-controls-search-chip-icon" />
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
