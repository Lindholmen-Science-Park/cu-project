import React from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsSectionCubeIcon } from '../../settings-icons/SettingsIcons';
import World3dSettings from './World3dSettings';

interface World3dSectionProps {
    sectionRef: React.RefObject<HTMLElement>;
}

const World3dSection: React.FC<World3dSectionProps> = ({ sectionRef }) => {
    const { t } = useTranslation();

    return (
        <section
            ref={sectionRef}
            id="cu-settings-section-world3d"
            className="cu-settings-anchor-section cu-settings-anchor-section--world3d"
            aria-labelledby="cu-settings-heading-world3d"
        >
            <h2 className="cu-settings-anchor-section-title" id="cu-settings-heading-world3d">
                <SettingsSectionCubeIcon className="cu-settings-anchor-section-title-icon" />
                <span>{t('settings.tabWorld3d')}</span>
            </h2>
            <div className="cu-settings-section cu-settings-section--world3d">
                <World3dSettings />
            </div>
        </section>
    );
};

export default World3dSection;
