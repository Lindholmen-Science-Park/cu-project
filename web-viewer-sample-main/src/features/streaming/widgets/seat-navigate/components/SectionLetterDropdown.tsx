import React, { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { CU_STADIUM_SECTION_LETTERS } from '../constants';
import { SettingsLangCaretIcon } from '../../../../cu/controls/settings-icons/SettingsIcons';
import '../../../../cu/controls/LanguageDropdown.css';

export interface SectionLetterDropdownProps {
    value: string;
    displayText: string;
    sectionGlyph: string;
    sectionInPresetList: boolean;
    onChange: (raw: string) => void;
    onKeyDown?: (e: React.KeyboardEvent) => void;
    disabled: boolean;
    error: boolean;
}

const LIST_ID = 'cu-seat-section-listbox';
const TRIGGER_ID = 'cu-seat-section';

const SectionLetterDropdown: React.FC<SectionLetterDropdownProps> = ({
    value,
    displayText,
    sectionGlyph,
    sectionInPresetList,
    onChange,
    onKeyDown,
    disabled,
    error,
}) => {
    const [open, setOpen] = useState(false);
    const anchorRef = useRef<HTMLDivElement>(null);
    const { t } = useTranslation();

    useEffect(() => {
        if (!open) return;
        const onDoc = (e: MouseEvent) => {
            if (anchorRef.current && !anchorRef.current.contains(e.target as Node)) {
                setOpen(false);
            }
        };
        document.addEventListener('mousedown', onDoc);
        return () => document.removeEventListener('mousedown', onDoc);
    }, [open]);

    useEffect(() => {
        if (!open) return;
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') setOpen(false);
        };
        document.addEventListener('keydown', onKey);
        return () => document.removeEventListener('keydown', onKey);
    }, [open]);

    return (
        <div
            className={`Dropdown_Language_LIGHT cu-seat-panel__section-lang-dropdown${error ? ' cu-seat-panel__section-lang-dropdown--error' : ''}${disabled ? ' cu-seat-panel__section-lang-dropdown--disabled' : ''}`}
        >
            <div
                ref={anchorRef}
                className={`cu-lang-dropdown-anchor${open ? ' cu-lang-dropdown-anchor--open' : ''}`}
            >
                <button
                    type="button"
                    id={TRIGGER_ID}
                    name="cu-seat-section"
                    className="cu-lang-dropdown-trigger"
                    disabled={disabled}
                    aria-invalid={error}
                    aria-haspopup="listbox"
                    aria-expanded={open}
                    aria-controls={LIST_ID}
                    onClick={() => {
                        if (!disabled) setOpen((v) => !v);
                    }}
                    onKeyDown={onKeyDown}
                >
                    <span className="cu-lang-dropdown-trigger-main cu-seat-panel__section-lang-trigger-main">
                        <span className="cu-lang-dropdown-value-row">
                            <span
                                className={`cu-lang-dropdown-value${!value ? ' cu-seat-panel__section-lang-placeholder' : ''}`}
                            >
                                {displayText}
                            </span>
                        </span>
                    </span>
                    <SettingsLangCaretIcon open={open} />
                </button>
                {open ? (
                    <div
                        id={LIST_ID}
                        role="listbox"
                        className="cu-lang-dropdown-list"
                        aria-label={t('seat.section')}
                    >
                        <button
                            type="button"
                            role="option"
                            aria-selected={value === ''}
                            className={`cu-lang-dropdown-option${value === '' ? ' cu-lang-dropdown-option--selected' : ''}`}
                            onClick={() => {
                                onChange('');
                                setOpen(false);
                            }}
                        >
                            <span className="cu-lang-dropdown-option-name">{t('seat.sectionSelectPlaceholder')}</span>
                        </button>
                        {sectionGlyph && !sectionInPresetList ? (
                            <button
                                type="button"
                                role="option"
                                aria-selected={value === sectionGlyph}
                                className={`cu-lang-dropdown-option${value === sectionGlyph ? ' cu-lang-dropdown-option--selected' : ''}`}
                                onClick={() => {
                                    onChange(sectionGlyph);
                                    setOpen(false);
                                }}
                            >
                                <span className="cu-lang-dropdown-option-name">{sectionGlyph}</span>
                            </button>
                        ) : null}
                        {CU_STADIUM_SECTION_LETTERS.map((letter) => (
                            <button
                                key={letter}
                                type="button"
                                role="option"
                                aria-selected={value === letter}
                                className={`cu-lang-dropdown-option${value === letter ? ' cu-lang-dropdown-option--selected' : ''}`}
                                onClick={() => {
                                    onChange(letter);
                                    setOpen(false);
                                }}
                            >
                                <span className="cu-lang-dropdown-option-name">{letter}</span>
                            </button>
                        ))}
                    </div>
                ) : null}
            </div>
        </div>
    );
};

export default SectionLetterDropdown;
