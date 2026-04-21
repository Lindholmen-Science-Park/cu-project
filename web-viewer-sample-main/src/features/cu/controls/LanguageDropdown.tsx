import React, { useEffect, useId, useRef, useState } from 'react';
import { SettingsLanguageId } from '../types';
import { SETTINGS_LANGUAGES, settingsLanguageLabel, settingsLanguageCode } from '../constants';
import { useTranslation } from 'react-i18next';
import './LanguageDropdown.css';
import { SettingsGlobeIcon, SettingsLangCaretIcon } from './settings-icons/SettingsIcons';

interface LanguageDropdownProps {
    value: SettingsLanguageId;
    onChange: (id: SettingsLanguageId) => void;
}

/**
 * WCAG 1.4.13 / 2.1.1 — keyboard-friendly listbox combobox.
 *
 * Trigger toggles the popup. Once open:
 *   - ↑ / ↓     move active option (visual highlight + aria-activedescendant)
 *   - Home/End  jump to first/last
 *   - Enter / Space commit the active option
 *   - Esc       closes the popup and returns focus to the trigger
 *   - Click outside also closes the popup
 *
 * Options use `<div role="option">` rather than nested `<button>` elements
 * (anti-pattern for ARIA listboxes — buttons inside an explicit `listbox` role
 * confuse the role's accessibility tree).
 */
const LanguageDropdown: React.FC<LanguageDropdownProps> = ({ value, onChange }) => {
    const [open, setOpen] = useState(false);
    const { t } = useTranslation();
    const triggerRef = useRef<HTMLButtonElement>(null);
    const listRef = useRef<HTMLDivElement>(null);

    const reactId = useId();
    const listId = `cu-settings-lang-listbox-${reactId}`;
    const triggerId = `cu-settings-lang-trigger-${reactId}`;
    const optionId = (id: string) => `cu-lang-opt-${reactId}-${id}`;

    const initialIdx = Math.max(0, SETTINGS_LANGUAGES.findIndex((o) => o.id === value));
    const [activeIdx, setActiveIdx] = useState<number>(initialIdx);

    useEffect(() => {
        if (open) setActiveIdx(initialIdx);
    }, [open, initialIdx]);

    useEffect(() => {
        if (!open) return;
        const onClickAway = (e: MouseEvent) => {
            const target = e.target as Node | null;
            if (
                target &&
                !triggerRef.current?.contains(target) &&
                !listRef.current?.contains(target)
            ) {
                setOpen(false);
            }
        };
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                e.stopPropagation();
                setOpen(false);
                triggerRef.current?.focus();
            }
        };
        window.addEventListener('mousedown', onClickAway);
        window.addEventListener('keydown', onKey);
        return () => {
            window.removeEventListener('mousedown', onClickAway);
            window.removeEventListener('keydown', onKey);
        };
    }, [open]);

    const commit = (idx: number) => {
        const opt = SETTINGS_LANGUAGES[idx];
        if (!opt) return;
        onChange(opt.id);
        setOpen(false);
        triggerRef.current?.focus();
    };

    const onTriggerKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
        if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            setOpen(true);
            setActiveIdx(initialIdx);
        }
    };

    const onListKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
        const last = SETTINGS_LANGUAGES.length - 1;
        switch (e.key) {
            case 'ArrowDown':
                e.preventDefault();
                setActiveIdx((i) => Math.min(last, i + 1));
                return;
            case 'ArrowUp':
                e.preventDefault();
                setActiveIdx((i) => Math.max(0, i - 1));
                return;
            case 'Home':
                e.preventDefault();
                setActiveIdx(0);
                return;
            case 'End':
                e.preventDefault();
                setActiveIdx(last);
                return;
            case 'Enter':
            case ' ':
                e.preventDefault();
                commit(activeIdx);
                return;
            case 'Tab':
                setOpen(false);
                return;
            default:
                return;
        }
    };

    const activeOption = SETTINGS_LANGUAGES[activeIdx];

    return (
        <div className="Dropdown_Language_LIGHT">
            <div
                className={`cu-lang-dropdown-anchor${open ? ' cu-lang-dropdown-anchor--open' : ''}`}
            >
                <button
                    ref={triggerRef}
                    type="button"
                    id={triggerId}
                    className="cu-lang-dropdown-trigger"
                    aria-label={`${t('onboarding.selectLanguage')}: ${settingsLanguageLabel(value)} (${settingsLanguageCode(value)})`}
                    aria-haspopup="listbox"
                    aria-expanded={open}
                    aria-controls={listId}
                    onClick={() => setOpen((v) => !v)}
                    onKeyDown={onTriggerKeyDown}
                >
                    <span className="cu-lang-dropdown-trigger-main">
                        <SettingsGlobeIcon />
                        <span className="cu-lang-dropdown-value-row">
                            <span className="cu-lang-dropdown-value">{settingsLanguageLabel(value)}</span>
                            <span className="cu-lang-dropdown-code" aria-hidden>
                                {settingsLanguageCode(value)}
                            </span>
                        </span>
                    </span>
                    <SettingsLangCaretIcon open={open} />
                </button>
                {open ? (
                    <div
                        // Combined callback ref: store DOM node and auto-focus
                        // the listbox so arrow keys work without an extra Tab.
                        ref={(el) => {
                            listRef.current = el;
                            if (el && document.activeElement !== el) {
                                try { el.focus({ preventScroll: true }); } catch { el.focus(); }
                            }
                        }}
                        id={listId}
                        role="listbox"
                        className="cu-lang-dropdown-list"
                        aria-label={t('onboarding.selectLanguage')}
                        aria-activedescendant={activeOption ? optionId(activeOption.id) : undefined}
                        tabIndex={-1}
                        onKeyDown={onListKeyDown}
                    >
                        {SETTINGS_LANGUAGES.map((opt, idx) => {
                            const selected = value === opt.id;
                            const active = idx === activeIdx;
                            return (
                                <div
                                    key={opt.id}
                                    id={optionId(opt.id)}
                                    role="option"
                                    aria-selected={selected}
                                    className={`cu-lang-dropdown-option${selected ? ' cu-lang-dropdown-option--selected' : ''}${active ? ' cu-lang-dropdown-option--active' : ''}`}
                                    onMouseEnter={() => setActiveIdx(idx)}
                                    onClick={() => commit(idx)}
                                >
                                    <span className="cu-lang-dropdown-option-name">{opt.label}</span>
                                    <span className="cu-lang-dropdown-code">{opt.code}</span>
                                </div>
                            );
                        })}
                    </div>
                ) : null}
            </div>
        </div>
    );
};

export default LanguageDropdown;
