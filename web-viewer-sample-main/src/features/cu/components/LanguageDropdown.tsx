import React, { useState, useEffect, useRef } from 'react';
import { SettingsLanguageId } from '../types';
import { SETTINGS_LANGUAGES, settingsLanguageLabel, settingsLanguageCode } from '../constants';
import { useTranslation } from 'react-i18next';
import './LanguageDropdown.css';

const LanguageGlobeIcon: React.FC = () => (
    <svg
        className="cu-lang-dropdown-globe"
        width={24}
        height={24}
        viewBox="0 0 24 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden
    >
        <path
            d="M12 2.25C10.0716 2.25 8.18657 2.82183 6.58319 3.89317C4.97982 4.96451 3.73013 6.48726 2.99218 8.26884C2.25422 10.0504 2.06114 12.0108 2.43735 13.9021C2.81355 15.7934 3.74215 17.5307 5.10571 18.8943C6.46928 20.2579 8.20656 21.1865 10.0979 21.5627C11.9892 21.9389 13.9496 21.7458 15.7312 21.0078C17.5127 20.2699 19.0355 19.0202 20.1068 17.4168C21.1782 15.8134 21.75 13.9284 21.75 12C21.747 9.41505 20.7188 6.93683 18.891 5.109C17.0632 3.28116 14.585 2.25298 12 2.25ZM20.25 12C20.2507 12.7608 20.1456 13.5181 19.9378 14.25H16.3275C16.5575 12.7588 16.5575 11.2412 16.3275 9.75H19.9378C20.1456 10.4819 20.2507 11.2392 20.25 12ZM9.5625 15.75H14.4375C13.9572 17.3237 13.1235 18.7667 12 19.9688C10.877 18.7664 10.0433 17.3235 9.5625 15.75ZM9.19688 14.25C8.93939 12.7611 8.93939 11.2389 9.19688 9.75H14.8106C15.0681 11.2389 15.0681 12.7611 14.8106 14.25H9.19688ZM3.75 12C3.74935 11.2392 3.85442 10.4819 4.06219 9.75H7.6725C7.4425 11.2412 7.4425 12.7588 7.6725 14.25H4.06219C3.85442 13.5181 3.74935 12.7608 3.75 12ZM14.4375 8.25H9.5625C10.0428 6.67632 10.8765 5.2333 12 4.03125C13.1231 5.23361 13.9567 6.67653 14.4375 8.25ZM19.3434 8.25H16.0041C15.5832 6.70585 14.8738 5.25532 13.9134 3.975C15.0738 4.25375 16.1602 4.7801 17.098 5.51799C18.0359 6.25588 18.8032 7.18784 19.3472 8.25H19.3434ZM10.0866 3.975C9.12619 5.25532 8.41683 6.70585 7.99594 8.25H4.65282C5.19682 7.18784 5.96407 6.25588 6.90196 5.51799C7.83985 4.7801 8.92621 4.25375 10.0866 3.975ZM4.65282 15.75H7.99594C8.41683 17.2941 9.12619 18.7447 10.0866 20.025C8.92621 19.7463 7.83985 19.2199 6.90196 18.482C5.96407 17.7441 5.19682 16.8122 4.65282 15.75ZM13.9134 20.025C14.8738 18.7447 15.5832 17.2941 16.0041 15.75H19.3472C18.8032 16.8122 18.0359 17.7441 17.098 18.482C16.1602 19.2199 15.0738 19.7463 13.9134 20.025Z"
            fill="currentColor"
        />
    </svg>
);

const LanguageCaretUpIcon: React.FC<{ open: boolean }> = ({ open }) => (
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

interface LanguageDropdownProps {
    value: SettingsLanguageId;
    onChange: (id: SettingsLanguageId) => void;
}

const LanguageDropdown: React.FC<LanguageDropdownProps> = ({ value, onChange }) => {
    const [open, setOpen] = useState(false);
    const rootRef = useRef<HTMLDivElement>(null);
    const { t } = useTranslation();

    useEffect(() => {
        if (!open) return;
        const onDocMouseDown = (e: MouseEvent) => {
            if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
                setOpen(false);
            }
        };
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') setOpen(false);
        };
        document.addEventListener('mousedown', onDocMouseDown);
        document.addEventListener('keydown', onKeyDown);
        return () => {
            document.removeEventListener('mousedown', onDocMouseDown);
            document.removeEventListener('keydown', onKeyDown);
        };
    }, [open]);

    const listId = 'cu-settings-lang-listbox';
    const triggerId = 'cu-settings-lang-trigger';

    return (
        <div className="Dropdown_Language_LIGHT" ref={rootRef}>
            <div
                className={`cu-lang-dropdown-anchor${open ? ' cu-lang-dropdown-anchor--open' : ''}`}
            >
                <button
                    type="button"
                    id={triggerId}
                    className="cu-lang-dropdown-trigger"
                    aria-label={`Language, ${settingsLanguageLabel(value)} (${settingsLanguageCode(value)})`}
                    aria-haspopup="listbox"
                    aria-expanded={open}
                    aria-controls={listId}
                    onClick={() => setOpen((v) => !v)}
                >
                    <span className="cu-lang-dropdown-trigger-main">
                        <LanguageGlobeIcon />
                        <span className="cu-lang-dropdown-value-row">
                            <span className="cu-lang-dropdown-value">{settingsLanguageLabel(value)}</span>
                            <span className="cu-lang-dropdown-code" aria-hidden>
                                {settingsLanguageCode(value)}
                            </span>
                        </span>
                    </span>
                    <LanguageCaretUpIcon open={open} />
                </button>
                {open ? (
                    <div
                        id={listId}
                        role="listbox"
                        className="cu-lang-dropdown-list"
                        aria-label={t('onboarding.selectLanguage')}
                    >
                        {SETTINGS_LANGUAGES.map((opt) => (
                            <button
                                key={opt.id}
                                type="button"
                                role="option"
                                aria-selected={value === opt.id}
                                className={`cu-lang-dropdown-option${value === opt.id ? ' cu-lang-dropdown-option--selected' : ''}`}
                                onClick={() => {
                                    onChange(opt.id);
                                    setOpen(false);
                                }}
                            >
                                <span className="cu-lang-dropdown-option-name">{opt.label}</span>
                                <span className="cu-lang-dropdown-code">{opt.code}</span>
                            </button>
                        ))}
                    </div>
                ) : null}
            </div>
        </div>
    );
};

export default LanguageDropdown;
