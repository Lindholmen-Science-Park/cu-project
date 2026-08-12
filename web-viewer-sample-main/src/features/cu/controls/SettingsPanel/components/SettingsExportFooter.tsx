import React from 'react';
import { useTranslation } from 'react-i18next';
import { ExportCtaIcon } from '../../settings-icons/SettingsIcons';

interface SettingsExportFooterProps {
    onOpenExport: () => void;
}

const SettingsExportFooter: React.FC<SettingsExportFooterProps> = ({ onOpenExport }) => {
    const { t } = useTranslation();

    return (
        <footer className="cu-settings-export-footer">
            <button type="button" className="cu-primary-pill-btn cu-settings-export-cta" onClick={onOpenExport}>
                <ExportCtaIcon />
                <span className="cu-settings-export-cta-label">{t('settings.export.open')}</span>
            </button>
        </footer>
    );
};

export default SettingsExportFooter;
