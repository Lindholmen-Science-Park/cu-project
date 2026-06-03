import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import clockIcon from '@icons/settings/icon_clock.svg';
import './LanguageDropdown.css';
import './ExportExpiryDropdown.css';
import { SettingsLangCaretIcon } from './settings-icons/SettingsIcons';

export type ExportExpiryOptionId = '24h' | '7d' | '30d';

const EXPIRY_OPTION_IDS: readonly ExportExpiryOptionId[] = ['24h', '7d', '30d'];

function expiryLabelKey(id: ExportExpiryOptionId): string {
    switch (id) {
        case '24h':
            return 'settings.export.expiry24h';
        case '7d':
            return 'settings.export.expiry7d';
        case '30d':
            return 'settings.export.expiry30d';
        default:
            return 'settings.export.expiry24h';
    }
}

interface ExportExpiryDropdownProps {
    value: ExportExpiryOptionId;
    onChange: (id: ExportExpiryOptionId) => void;
    /** Visible label id from parent (`aria-labelledby`). */
    labelId: string;
    /** Screen-reader hint (e.g. feature not wired yet). */
    describedById?: string;
}

/**
 * Export modal expiry select — same listbox pattern as LanguageDropdown / EventDropdown.
 * No backend wiring yet; local state only.
 */
const ExportExpiryDropdown: React.FC<ExportExpiryDropdownProps> = ({
    value,
    onChange,
    labelId,
    describedById,
}) => {
    const [open, setOpen] = useState(false);
    const { t } = useTranslation();
    const triggerRef = useRef<HTMLButtonElement>(null);
    const anchorRef = useRef<HTMLDivElement>(null);
    const listRef = useRef<HTMLDivElement>(null);
    const optionRefs = useRef<(HTMLButtonElement | null)[]>([]);

    const reactId = useId();
    const listId = `cu-export-expiry-listbox-${reactId}`;
    const triggerId = `cu-export-expiry-trigger-${reactId}`;
    const optionId = (id: string) => `cu-export-expiry-opt-${reactId}-${id}`;

    const selectedIdx = Math.max(0, EXPIRY_OPTION_IDS.indexOf(value));
    const [activeIdx, setActiveIdx] = useState(selectedIdx);

    const focusOption = useCallback((idx: number) => {
        const clamped = Math.max(0, Math.min(EXPIRY_OPTION_IDS.length - 1, idx));
        setActiveIdx(clamped);
        optionRefs.current[clamped]?.focus({ preventScroll: true });
    }, []);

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

    const commit = (idx: number) => {
        const id = EXPIRY_OPTION_IDS[idx];
        if (!id) return;
        onChange(id);
        setOpen(false);
        triggerRef.current?.focus();
    };

    const onTriggerKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            e.stopPropagation();
            if (!open) setOpen(true);
            else focusOption(selectedIdx);
            return;
        }
        if (e.key === 'ArrowUp' && open) {
            e.preventDefault();
            e.stopPropagation();
            focusOption(selectedIdx);
            return;
        }
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            e.stopPropagation();
            if (!open) setOpen(true);
            else focusOption(selectedIdx);
        }
    };

    const onOptionKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>, idx: number) => {
        const last = EXPIRY_OPTION_IDS.length - 1;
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

    const displayLabel = t(expiryLabelKey(value));

    return (
        <div className="Dropdown_Language_LIGHT cu-export-expiry-dropdown">
            <div
                ref={anchorRef}
                className={`cu-lang-dropdown-anchor${open ? ' cu-lang-dropdown-anchor--open' : ''}`}
            >
                <button
                    ref={triggerRef}
                    type="button"
                    id={triggerId}
                    className="cu-lang-dropdown-trigger cu-export-expiry-dropdown__trigger"
                    tabIndex={0}
                    aria-labelledby={labelId}
                    aria-describedby={describedById}
                    aria-haspopup="listbox"
                    aria-expanded={open}
                    aria-controls={open ? listId : undefined}
                    onClick={() => setOpen((v) => !v)}
                    onKeyDown={onTriggerKeyDown}
                >
                    <span className="cu-lang-dropdown-trigger-main cu-export-expiry-dropdown__trigger-main">
                        <img
                            className="cu-export-expiry-dropdown__clock"
                            src={clockIcon}
                            alt=""
                            width={20}
                            height={20}
                            aria-hidden
                        />
                        <span className="cu-lang-dropdown-value cu-export-expiry-dropdown__value">
                            {displayLabel}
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
                        aria-label={t('settings.export.linkExpireLabel')}
                    >
                        {EXPIRY_OPTION_IDS.map((id, idx) => {
                            const selected = value === id;
                            const active = idx === activeIdx;
                            return (
                                <button
                                    key={id}
                                    ref={(el) => {
                                        optionRefs.current[idx] = el;
                                    }}
                                    type="button"
                                    id={optionId(id)}
                                    role="option"
                                    tabIndex={0}
                                    aria-selected={selected}
                                    className={`cu-lang-dropdown-option cu-export-expiry-dropdown__option${selected ? ' cu-lang-dropdown-option--selected' : ''}${active ? ' cu-lang-dropdown-option--active' : ''}`}
                                    onFocus={() => setActiveIdx(idx)}
                                    onMouseEnter={() => setActiveIdx(idx)}
                                    onClick={() => commit(idx)}
                                    onKeyDown={(e) => onOptionKeyDown(e, idx)}
                                >
                                    <span className="cu-lang-dropdown-option-name">{t(expiryLabelKey(id))}</span>
                                </button>
                            );
                        })}
                    </div>
                ) : null}
            </div>
        </div>
    );
};

export default ExportExpiryDropdown;
