import React, { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { CU_STADIUM_SECTION_LETTERS } from '../constants';
import '../../../../cu/controls/LanguageDropdown.css';

const SectionCaretIcon: React.FC<{ open: boolean }> = ({ open }) => (
    <svg
        className={`cu-lang-dropdown-caret${open ? ' cu-lang-dropdown-caret--open' : ''}`}
        width={24}
        height={16}
        viewBox="0 0 24 16"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <path
            d="M20.2969 11.796C20.1924 11.9009 20.0682 11.9841 19.9314 12.0409C19.7947 12.0976 19.6481 12.1269 19.5 12.1269C19.3519 12.1269 19.2053 12.0976 19.0686 12.0409C18.9318 11.9841 18.8076 11.9009 18.7031 11.796L12.0009 5.09379L5.29687 11.796C5.08553 12.0073 4.79888 12.1261 4.5 12.1261C4.20111 12.1261 3.91447 12.0073 3.70312 11.796C3.49178 11.5846 3.37305 11.298 3.37305 10.9991C3.37305 10.7002 3.49178 10.4136 3.70312 10.2022L11.2031 2.70222C11.3076 2.59734 11.4318 2.51413 11.5686 2.45735C11.7053 2.40057 11.8519 2.37134 12 2.37134C12.1481 2.37134 12.2947 2.40057 12.4314 2.45735C12.5682 2.51413 12.6924 2.59734 12.7969 2.70222L20.2969 10.2022C20.4018 10.3067 20.485 10.4309 20.5418 10.5677C20.5985 10.7044 20.6278 10.851 20.6278 10.9991C20.6278 11.1472 20.5985 11.2938 20.5418 11.4305C20.485 11.5673 20.4018 11.6915 20.2969 11.796Z"
            fill="currentColor"
        />
    </svg>
);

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
                    <SectionCaretIcon open={open} />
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
