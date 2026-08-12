import React from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsSwitchProps } from '../../../types';

/** OFF/ON segmented toggle */
const SettingsSwitch: React.FC<SettingsSwitchProps> = ({
    id,
    label,
    checked,
    onChange,
    leftContent,
    rightContent,
    variant = 'default',
    hideSegmentLabels = false,
}) => {
    const { t } = useTranslation();
    const rich = !hideSegmentLabels && Boolean(leftContent ?? rightContent);
    const segClass = hideSegmentLabels
        ? 'cu-settings-switch-seg cu-settings-switch-seg--blank'
        : rich
          ? 'cu-settings-switch-seg cu-settings-switch-seg--rich'
          : 'cu-settings-switch-seg';
    const offLabel = t('common.off');
    const onLabel = t('common.on');
    const darkLabel = t('settings.dark');
    const lightLabel = t('settings.light');
    const visibleSegmentLabel =
        variant === 'theme'
            ? checked
                ? lightLabel
                : darkLabel
            : checked
              ? onLabel
              : offLabel;
    const accessibleName = hideSegmentLabels
        ? label
        : t('common.labelInName', { visible: visibleSegmentLabel, name: label });
    return (
        <button
            type="button"
            id={id}
            role="switch"
            aria-checked={checked}
            aria-label={accessibleName}
            className={[
                'cu-settings-switch',
                variant === 'theme' && 'cu-settings-switch--theme',
                hideSegmentLabels && 'cu-settings-switch--no-seg-text',
                checked && 'cu-settings-switch--on',
            ]
                .filter(Boolean)
                .join(' ')}
            onClick={() => onChange(!checked)}
        >
            <span className="cu-settings-switch-highlight" aria-hidden="true" />
            <span className={segClass} aria-hidden="true">
                {hideSegmentLabels ? '\u00A0' : leftContent ?? offLabel}
            </span>
            <span className={segClass} aria-hidden="true">
                {hideSegmentLabels ? '\u00A0' : rightContent ?? onLabel}
            </span>
        </button>
    );
};

export default SettingsSwitch;
