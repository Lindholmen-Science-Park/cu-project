import React, { useState } from 'react';
import { SettingsLanguageId } from '../types';
import { SETTINGS_LANGUAGES, settingsLanguageLabel, settingsLanguageCode } from '../constants';
import { useTranslation } from 'react-i18next';
import './LanguageDropdown.css';
import { SettingsGlobeIcon, SettingsLangCaretIcon } from './settings-icons/SettingsIcons';

interface LanguageDropdownProps {
    value: SettingsLanguageId;
    onChange: (id: SettingsLanguageId) => void;
}

const LanguageDropdown: React.FC<LanguageDropdownProps> = ({ value, onChange }) => {
    const [open, setOpen] = useState(false);
    const { t } = useTranslation();

    const listId = 'cu-settings-lang-listbox';
    const triggerId = 'cu-settings-lang-trigger';

    return (
        <div className="Dropdown_Language_LIGHT">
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
