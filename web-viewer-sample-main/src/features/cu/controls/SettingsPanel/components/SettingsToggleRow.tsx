import React from 'react';
import { useTranslation } from 'react-i18next';
import SettingsTrackSwitch from './SettingsTrackSwitch';

interface SettingsToggleRowProps {
    id: string;
    label: string;
    checked: boolean;
    onChange: (next: boolean) => void;
    labelId?: string;
}

const SettingsToggleRow: React.FC<SettingsToggleRowProps> = ({ id, label, checked, onChange, labelId }) => {
    const { t } = useTranslation();

    return (
        <div className="cu-settings-toggle-row">
            <span className="cu-settings-toggle-row-label" id={labelId}>
                {label}
            </span>
            <span className="cu-settings-toggle-row-state" aria-hidden={true}>
                {checked ? t('common.on') : t('common.off')}
            </span>
            <SettingsTrackSwitch id={id} label={label} checked={checked} onChange={onChange} />
        </div>
    );
};

export default SettingsToggleRow;
