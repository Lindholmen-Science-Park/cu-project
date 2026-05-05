import React, { useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import './LanguageDropdown.css';
import './EventDropdown.css';
import { SettingsEventCalendarIcon, SettingsLangCaretIcon } from './settings-icons/SettingsIcons';

/** Placeholder IDs until Kit / world-state wiring exists */
export type QuickSettingsEventId = 'none' | 'horse_show_2026' | 'hockey';

const QUICK_SETTINGS_EVENT_IDS: readonly QuickSettingsEventId[] = ['none', 'horse_show_2026', 'hockey'];

function eventLabelKey(id: QuickSettingsEventId): string {
    switch (id) {
        case 'none':
            return 'people.eventNone';
        case 'horse_show_2026':
            return 'people.eventHorseShow2026';
        case 'hockey':
            return 'people.eventHockey';
        default:
            return 'people.eventNone';
    }
}

/**
 * Quick settings event selector — same combobox pattern as {@link LanguageDropdown}.
 * Selection is local UI state only until backend integration is added.
 */
const EventDropdown: React.FC = () => {
    const [open, setOpen] = useState(false);
    const [value, setValue] = useState<QuickSettingsEventId>('none');
    const { t } = useTranslation();
    const triggerRef = useRef<HTMLButtonElement>(null);
    const listRef = useRef<HTMLDivElement>(null);

    const reactId = useId();
    const listId = `cu-quick-event-listbox-${reactId}`;
    const triggerId = `cu-quick-event-trigger-${reactId}`;
    const optionId = (id: string) => `cu-quick-event-opt-${reactId}-${id}`;

    const initialIdx = Math.max(0, QUICK_SETTINGS_EVENT_IDS.indexOf(value));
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
                e.preventDefault();
                e.stopPropagation();
                setOpen(false);
                triggerRef.current?.focus();
            }
        };
        window.addEventListener('mousedown', onClickAway);
        window.addEventListener('keydown', onKey, true);
        return () => {
            window.removeEventListener('mousedown', onClickAway);
            window.removeEventListener('keydown', onKey, true);
        };
    }, [open]);

    const commit = (idx: number) => {
        const opt = QUICK_SETTINGS_EVENT_IDS[idx];
        if (!opt) return;
        setValue(opt);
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
        const last = QUICK_SETTINGS_EVENT_IDS.length - 1;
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

    const activeOption = QUICK_SETTINGS_EVENT_IDS[activeIdx];
    const triggerDisplayLabel =
        value === 'none' ? t('people.selectEvent') : t(eventLabelKey(value));
    const triggerAriaLabel =
        value === 'none'
            ? t('people.selectEvent')
            : `${t('people.selectEvent')}: ${t(eventLabelKey(value))}`;
    const options = QUICK_SETTINGS_EVENT_IDS.map((id) => ({
        id,
        label: t(eventLabelKey(id)),
    }));

    return (
        <div className="Dropdown_Language_LIGHT cu-event-dropdown-wrap">
            <div
                className={`cu-lang-dropdown-anchor${open ? ' cu-lang-dropdown-anchor--open' : ''}`}
            >
                <button
                    ref={triggerRef}
                    type="button"
                    id={triggerId}
                    className="cu-lang-dropdown-trigger"
                    aria-label={triggerAriaLabel}
                    aria-haspopup="listbox"
                    aria-expanded={open}
                    aria-controls={listId}
                    title={value !== 'none' ? t(eventLabelKey(value)) : undefined}
                    onClick={() => setOpen((v) => !v)}
                    onKeyDown={onTriggerKeyDown}
                >
                    <span className="cu-lang-dropdown-trigger-main">
                        <SettingsEventCalendarIcon />
                        <span className="cu-lang-dropdown-value-row cu-event-dropdown-value-row">
                            <span className="cu-lang-dropdown-value">{triggerDisplayLabel}</span>
                        </span>
                    </span>
                    <SettingsLangCaretIcon open={open} />
                </button>
                {open ? (
                    <div
                        ref={(el) => {
                            listRef.current = el;
                            if (el && document.activeElement !== el) {
                                try {
                                    el.focus({ preventScroll: true });
                                } catch {
                                    el.focus();
                                }
                            }
                        }}
                        id={listId}
                        role="listbox"
                        className="cu-lang-dropdown-list"
                        aria-label={t('people.selectEvent')}
                        aria-activedescendant={activeOption ? optionId(activeOption) : undefined}
                        tabIndex={-1}
                        onKeyDown={onListKeyDown}
                    >
                        {options.map((opt, idx) => {
                            const selected = value === opt.id;
                            const active = idx === activeIdx;
                            return (
                                <div
                                    key={opt.id}
                                    id={optionId(opt.id)}
                                    role="option"
                                    aria-selected={selected}
                                    className={`cu-lang-dropdown-option cu-event-dropdown-option${selected ? ' cu-lang-dropdown-option--selected' : ''}${active ? ' cu-lang-dropdown-option--active' : ''}`}
                                    title={opt.label}
                                    onMouseEnter={() => setActiveIdx(idx)}
                                    onClick={() => commit(idx)}
                                >
                                    <span className="cu-lang-dropdown-option-name">{opt.label}</span>
                                </div>
                            );
                        })}
                    </div>
                ) : null}
            </div>
        </div>
    );
};

export default EventDropdown;
