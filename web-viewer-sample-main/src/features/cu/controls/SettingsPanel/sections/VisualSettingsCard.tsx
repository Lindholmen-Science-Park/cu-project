import React from 'react';
import { useTranslation } from 'react-i18next';
import SettingsTextSizeSlider from '../components/SettingsTextSizeSlider';
import SettingsToggleRow from '../components/SettingsToggleRow';

interface VisualSettingsCardProps {
    textSizePct: number;
    fullScreenNarration: boolean;
    narrateTextByDefault: boolean;
    onTextSizeChange: (pct: number) => void;
    onFullScreenNarrationChange: (next: boolean) => void;
    onNarrateByDefaultChange: (next: boolean) => void;
}

const VisualSettingsCard: React.FC<VisualSettingsCardProps> = ({
    textSizePct,
    fullScreenNarration,
    narrateTextByDefault,
    onTextSizeChange,
    onFullScreenNarrationChange,
    onNarrateByDefaultChange,
}) => {
    const { t } = useTranslation();

    return (
        <div className="cu-settings-section cu-settings-section--visual" aria-labelledby="cu-settings-grp-visual">
            <div className="cu-settings-switch-host cu-settings-switch-host--visual">
                <h3 className="cu-settings-card-title cu-settings-switch-host-title" id="cu-settings-grp-visual">
                    {t('settings.visualSettings')}
                </h3>
                <SettingsTextSizeSlider value={textSizePct} onChange={onTextSizeChange} />
                <SettingsToggleRow
                    id="cu-settings-fullscreen-narration"
                    labelId="cu-settings-fs-narr-label"
                    label={t('settings.fullScreenNarration')}
                    checked={fullScreenNarration}
                    onChange={onFullScreenNarrationChange}
                />
                <SettingsToggleRow
                    id="cu-settings-narrate-default"
                    labelId="cu-settings-narr-default-label"
                    label={t('settings.narrateTextByDefault')}
                    checked={narrateTextByDefault}
                    onChange={onNarrateByDefaultChange}
                />
            </div>
        </div>
    );
};

export default VisualSettingsCard;
