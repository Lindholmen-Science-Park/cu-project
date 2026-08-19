import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import './LanguageDropdown.css';
import './EventDropdown.css';
import { SettingsEventCalendarIcon, SettingsLangCaretIcon } from './settings-icons/SettingsIcons';
import { sendMessage } from '../../streaming/messaging';
import { useControl } from '../../streaming/contexts';
import {
    getSelectableCmsEvents,
    isCmsEventEnabled,
    resolveFallbackEnabledCmsEventId,
} from '../../streaming/utils/cmsEventCatalog';
import { useShowDisabledCmsEvents } from '../../../services/devPrefs/showDisabledCmsEvents';
import { resolveCmsLocalizedString } from '../../streaming/utils/cmsLocalizedString';
import { writeCmsEventSelectionPreference } from '../../../services/userPrefs/userPrefsStorage';
import { beginViewTransition } from '../../streaming/viewTransition';

export type { CmsEventListItem } from '../../streaming/utils/cmsEventCatalog';

/** Dev empty selection — clears Kit event (`cmsEventId: null`); not a CMS row. */
const NONE_EVENT_ID = '';

/**
 * Quick settings event selector — options from Kit CMS catalog (`cmsEvents`) only.
 * Hidden when no selectable events exist (e.g. no enabled CMS events).
 */
interface EventDropdownProps {
    /** Visible label id from parent (WCAG 3.3.2). */
    labelId?: string;
}

const EventDropdown: React.FC<EventDropdownProps> = ({ labelId }) => {
    const { cmsEvents, selectedCmsEventId } = useControl();
    const [showDisabledCmsEvents] = useShowDisabledCmsEvents();
    const [open, setOpen] = useState(false);
    const { t, i18n } = useTranslation();
    const triggerRef = useRef<HTMLButtonElement>(null);
    const anchorRef = useRef<HTMLDivElement>(null);
    const listRef = useRef<HTMLDivElement>(null);
    const optionRefs = useRef<(HTMLButtonElement | null)[]>([]);

    const reactId = useId();
    const listId = `cu-quick-event-listbox-${reactId}`;
    const triggerId = `cu-quick-event-trigger-${reactId}`;
    const triggerValueId = `cu-quick-event-value-${reactId}`;
    const optionId = (id: string) => `cu-quick-event-opt-${reactId}-${id}`;

    const events = useMemo(
        () => getSelectableCmsEvents(cmsEvents, { includeDisabled: showDisabledCmsEvents }),
        [cmsEvents, showDisabledCmsEvents],
    );
    const selectableIds = useMemo(() => new Set(events.map((event) => event.id)), [events]);
    const resolveEventLabel = useCallback(
        (name: string | Record<string, string>, fallbackId: string) =>
            resolveCmsLocalizedString(name, i18n.language) || fallbackId,
        [i18n.language],
    );
    const options = useMemo(() => {
        const cmsOptions = events.map((event) => {
            const baseLabel = resolveEventLabel(event.name, event.id);
            const label =
                showDisabledCmsEvents && !isCmsEventEnabled(event)
                    ? `${baseLabel} (disabled)`
                    : baseLabel;
            return {
                id: event.id,
                label,
            };
        });
        if (!showDisabledCmsEvents) {
            return cmsOptions;
        }
        return [{ id: NONE_EVENT_ID, label: t('people.eventNone') }, ...cmsOptions];
    }, [events, resolveEventLabel, showDisabledCmsEvents, t]);

    const fallbackEventId = useMemo(
        () => resolveFallbackEnabledCmsEventId(events) ?? NONE_EVENT_ID,
        [events],
    );
    const value = useMemo(() => {
        if (showDisabledCmsEvents) {
            if (selectedCmsEventId == null || selectedCmsEventId === '') {
                return NONE_EVENT_ID;
            }
            return String(selectedCmsEventId);
        }
        if (selectedCmsEventId && selectableIds.has(String(selectedCmsEventId))) {
            return String(selectedCmsEventId);
        }
        return fallbackEventId;
    }, [showDisabledCmsEvents, selectedCmsEventId, selectableIds, fallbackEventId]);
    const selectedIdx = Math.max(0, options.findIndex((opt) => opt.id === value));
    const [activeIdx, setActiveIdx] = useState<number>(selectedIdx);

    const focusOption = useCallback((idx: number) => {
        const clamped = Math.max(0, Math.min(options.length - 1, idx));
        setActiveIdx(clamped);
        optionRefs.current[clamped]?.focus({ preventScroll: true });
    }, [options.length]);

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

    if (events.length === 0 && !showDisabledCmsEvents) {
        return null;
    }

    const commit = (idx: number) => {
        const opt = options[idx];
        if (!opt) return;
        setOpen(false);
        triggerRef.current?.focus();
        if (opt.id === value) return;
        const nextId = opt.id === NONE_EVENT_ID ? null : opt.id;
        writeCmsEventSelectionPreference(nextId, cmsEvents, { persist: !showDisabledCmsEvents });
        beginViewTransition({
            message: t('streaming.changingEvent'),
            onFadeOutComplete: () => {
                try {
                    sendMessage('cmsEventSelect', {
                        cmsEventId: nextId,
                    });
                } catch {
                    /* stream not ready */
                }
            },
        });
    };

    const onTriggerKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            if (!open) {
                setOpen(true);
            } else {
                focusOption(selectedIdx);
            }
            return;
        }
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            if (!open) {
                setOpen(true);
            } else {
                focusOption(selectedIdx);
            }
        }
    };

    const onOptionKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>, idx: number) => {
        const last = options.length - 1;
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

    const selectedOption = options[selectedIdx] ?? options[0];
    const triggerDisplayLabel =
        value === NONE_EVENT_ID
            ? t('people.eventNone')
            : (selectedOption?.label ?? t('people.selectEvent'));
    const triggerAriaLabel =
        value === NONE_EVENT_ID
            ? t('people.eventNone')
            : `${t('people.selectEvent')}: ${triggerDisplayLabel}`;

    return (
        <div className="cu-quick-settings-event">
            <div className="Dropdown_Language_LIGHT cu-event-dropdown-wrap">
                <div
                    ref={anchorRef}
                    className={`cu-lang-dropdown-anchor${open ? ' cu-lang-dropdown-anchor--open' : ''}`}
                >
                    <button
                        ref={triggerRef}
                        type="button"
                        id={triggerId}
                        className="cu-lang-dropdown-trigger"
                        tabIndex={0}
                        aria-label={labelId ? undefined : triggerAriaLabel}
                        aria-labelledby={labelId ? `${labelId} ${triggerValueId}` : undefined}
                        aria-haspopup="listbox"
                        aria-expanded={open}
                        aria-controls={open ? listId : undefined}
                        onClick={() => setOpen((v) => !v)}
                        onKeyDown={onTriggerKeyDown}
                    >
                        <span className="cu-lang-dropdown-trigger-main">
                            <SettingsEventCalendarIcon />
                            <span className="cu-lang-dropdown-value-row cu-event-dropdown-value-row">
                                <span className="cu-lang-dropdown-value" id={triggerValueId}>
                                    {triggerDisplayLabel}
                                </span>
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
                            aria-label={t('people.selectEvent')}
                        >
                            {options.map((opt, idx) => {
                                const selected = value === opt.id;
                                const active = idx === activeIdx;
                                return (
                                    <button
                                        key={opt.id || 'none'}
                                        ref={(el) => {
                                            optionRefs.current[idx] = el;
                                        }}
                                        type="button"
                                        id={optionId(opt.id)}
                                        role="option"
                                        tabIndex={0}
                                        aria-selected={selected}
                                        className={`cu-lang-dropdown-option cu-event-dropdown-option${selected ? ' cu-lang-dropdown-option--selected' : ''}${active ? ' cu-lang-dropdown-option--active' : ''}`}
                                        aria-label={opt.label}
                                        onFocus={() => setActiveIdx(idx)}
                                        onMouseEnter={() => setActiveIdx(idx)}
                                        onClick={() => commit(idx)}
                                        onKeyDown={(e) => onOptionKeyDown(e, idx)}
                                    >
                                        <span className="cu-lang-dropdown-option-name">{opt.label}</span>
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

export default EventDropdown;
