import React from 'react';
import { useTranslation } from 'react-i18next';
import exportSettingsIcon from '@icons/settings/export_icon.svg';

interface SettingsExportFooterProps {
    onOpenExport: () => void;
}

const SettingsExportFooter: React.FC<SettingsExportFooterProps> = ({ onOpenExport }) => {
    const { t } = useTranslation();

    return (
        <footer className="cu-settings-export-footer">
            <button type="button" className="cu-settings-export-cta" onClick={onOpenExport}>
                <img
                    className="cu-settings-export-cta-icon"
                    src={exportSettingsIcon}
                    alt=""
                    width={20}
                    height={20}
                    aria-hidden
                />
                <span className="cu-settings-export-cta-label">{t('settings.export.open')}</span>
            </button>
        </footer>
    );
};

export default SettingsExportFooter;
