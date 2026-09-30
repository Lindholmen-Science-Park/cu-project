import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsEventCalendarIcon, SettingsLangCaretIcon } from '../controls/settings-icons/SettingsIcons';
import '../controls/LanguageDropdown.css';
import '../controls/EventDropdown.css';
export type VenueMapSensorySource = 'live' | 'range';

const OPTIONS: VenueMapSensorySource[] = ['live', 'range'];

interface VenueMapSensorySourceDropdownProps {
    source: VenueMapSensorySource;
    onSourceChange: (next: VenueMapSensorySource) => void;
}

/** Live / time period picker. Same listbox as the event dropdown, without CMS events. */
const VenueMapSensorySourceDropdown: React.FC<VenueMapSensorySourceDropdownProps> = ({
    source,
    onSourceChange,
}) => {
    const { t } = useTranslation();
    const [open, setOpen] = useState(false);
    const triggerRef = useRef<HTMLButtonElement>(null);
    const anchorRef = useRef<HTMLDivElement>(null);
    const listRef = useRef<HTMLDivElement>(null);
    const optionRefs = useRef<(HTMLButtonElement | null)[]>([]);
    const reactId = useId();
    const listId = `vm-sensory-source-list-${reactId}`;
    const selectedIdx = Math.max(0, OPTIONS.indexOf(source));
    const [activeIdx, setActiveIdx] = useState(selectedIdx);

    const labelFor = useCallback(
        (id: VenueMapSensorySource) =>
            id === 'live' ? t('venueMap.sensoryLive') : t('venueMap.sensoryPeriod'),
        [t],
    );

    const focusOption = useCallback((idx: number) => {
        const clamped = Math.max(0, Math.min(OPTIONS.length - 1, idx));
        setActiveIdx(clamped);
        optionRefs.current[clamped]?.focus({ preventScroll: true });
    }, []);

    useEffect(() => {
        setActiveIdx(selectedIdx);
    }, [selectedIdx]);

    useEffect(() => {
        if (!open) return;
        const raf = requestAnimationFrame(() => focusOption(selectedIdx));
        return () => cancelAnimationFrame(raf);
    }, [open, selectedIdx, focusOption]);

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
            if (e.key !== 'Escape') return;
            e.preventDefault();
            e.stopPropagation();
            setOpen(false);
            triggerRef.current?.focus();
        };
        window.addEventListener('mousedown', onClickAway);
        window.addEventListener('keydown', onKey, true);
        return () => {
            window.removeEventListener('mousedown', onClickAway);
            window.removeEventListener('keydown', onKey, true);
        };
    }, [open]);

    useEffect(() => {
        if (!open) return;
        const anchor = anchorRef.current;
        if (!anchor) return;
        const onFocusOut = (e: FocusEvent) => {
            const next = e.relatedTarget as Node | null;
            if (next && anchor.contains(next)) return;
            setOpen(false);
        };
        anchor.addEventListener('focusout', onFocusOut);
        return () => anchor.removeEventListener('focusout', onFocusOut);
    }, [open]);

    const commit = (idx: number) => {
        const next = OPTIONS[idx];
        if (!next) return;
        onSourceChange(next);
        setOpen(false);
        triggerRef.current?.focus();
    };

    const onTriggerKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
        if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            if (!open) setOpen(true);
            else focusOption(selectedIdx);
        }
    };

    const onOptionKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>, idx: number) => {
        const last = OPTIONS.length - 1;
        switch (e.key) {
            case 'ArrowDown':
                e.preventDefault();
                focusOption(idx + 1);
                return;
            case 'ArrowUp':
                e.preventDefault();
                focusOption(idx - 1);
                return;
            case 'Home':
                e.preventDefault();
                focusOption(0);
                return;
            case 'End':
                e.preventDefault();
                focusOption(last);
                return;
            case 'Enter':
            case ' ':
                e.preventDefault();
                commit(idx);
                return;
            case 'Escape':
                e.preventDefault();
                e.stopPropagation();
                setOpen(false);
                triggerRef.current?.focus();
                return;
            default:
                return;
        }
    };

    return (
        <div className="vm-sensory-source cu-quick-settings-event">
            <div className="Dropdown_Language_LIGHT cu-event-dropdown-wrap">
                <div
                    ref={anchorRef}
                    className={`cu-lang-dropdown-anchor${open ? ' cu-lang-dropdown-anchor--open' : ''}`}
                >
                    <button
                        ref={triggerRef}
                        type="button"
                        className="cu-lang-dropdown-trigger"
                        aria-haspopup="listbox"
                        aria-expanded={open}
                        aria-controls={open ? listId : undefined}
                        onClick={() => setOpen((value) => !value)}
                        onKeyDown={onTriggerKeyDown}
                    >
                        <span className="cu-lang-dropdown-trigger-main">
                            <SettingsEventCalendarIcon />
                            <span className="cu-lang-dropdown-value-row cu-event-dropdown-value-row">
                                <span className="cu-lang-dropdown-value">{labelFor(source)}</span>
                            </span>
                        </span>
                        <SettingsLangCaretIcon open={open} />
                    </button>
                    {open ? (
                        <div
                            ref={listRef}
                            id={listId}
                            role="listbox"
                            className="cu-lang-dropdown-list"
                            aria-label={t('venueMap.sensorySource')}
                        >
                            {OPTIONS.map((id, idx) => {
                                const selected = source === id;
                                const active = idx === activeIdx;
                                const label = labelFor(id);
                                return (
                                    <button
                                        key={id}
                                        ref={(el) => {
                                            optionRefs.current[idx] = el;
                                        }}
                                        type="button"
                                        role="option"
                                        tabIndex={0}
                                        aria-selected={selected}
                                        className={`cu-lang-dropdown-option cu-event-dropdown-option${selected ? ' cu-lang-dropdown-option--selected' : ''}${active ? ' cu-lang-dropdown-option--active' : ''}`}
                                        onFocus={() => setActiveIdx(idx)}
                                        onMouseEnter={() => setActiveIdx(idx)}
                                        onClick={() => commit(idx)}
                                        onKeyDown={(e) => onOptionKeyDown(e, idx)}
                                    >
                                        <span className="cu-lang-dropdown-option-name">{label}</span>
                                    </button>
                                );
                            })}
                        </div>
                    ) : null}
                </div>
            </div>
        </div>
    );
};

export default VenueMapSensorySourceDropdown;
