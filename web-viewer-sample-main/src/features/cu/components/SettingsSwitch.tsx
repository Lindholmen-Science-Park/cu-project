import React from 'react';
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
                {leftContent ?? 'OFF'}
            </span>
            <span className={segClass} aria-hidden="true">
                {rightContent ?? 'ON'}
            </span>
        </button>
    );
};

export default SettingsSwitch;
