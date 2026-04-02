import React from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsSwitchProps } from '../types';

/** OFF/ON segmented toggle */
const SettingsSwitch: React.FC<SettingsSwitchProps> = ({
    id,
    label,
    checked,
    onChange,
    leftContent,
    rightContent,
}) => {
    const { t } = useTranslation();
    const rich = Boolean(leftContent ?? rightContent);
    const segClass = rich
        ? 'cu-settings-switch-seg cu-settings-switch-seg--rich'
        : 'cu-settings-switch-seg';
    return (
        <button
            type="button"
            id={id}
            role="switch"
            aria-checked={checked}
            aria-label={label}
            className={`cu-settings-switch ${checked ? 'cu-settings-switch--on' : ''}`}
            onClick={() => onChange(!checked)}
        >
            <span className="cu-settings-switch-highlight" aria-hidden="true" />
            <span className={segClass} aria-hidden="true">
                {leftContent ?? t('common.off')}
            </span>
            <span className={segClass} aria-hidden="true">
                {rightContent ?? t('common.on')}
            </span>
        </button>
    );
};

export default SettingsSwitch;
