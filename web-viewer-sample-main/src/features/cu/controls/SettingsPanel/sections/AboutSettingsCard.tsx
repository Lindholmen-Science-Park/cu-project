import React, { useCallback, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { SettingsAboutChevronIcon } from '../../settings-icons/SettingsIcons';
import { APP_VERSION, DEV_MODE_VERSION_TAP_COUNT } from '../constants';

interface AboutSettingsCardProps {
    onSwitchToDevMode: () => void;
}

const AboutSettingsCard: React.FC<AboutSettingsCardProps> = ({ onSwitchToDevMode }) => {
    const { t } = useTranslation();
    const [isAboutExpanded, setIsAboutExpanded] = useState(false);
    const versionTapCountRef = useRef(0);

    const handleVersionTap = useCallback(() => {
        versionTapCountRef.current += 1;
        if (versionTapCountRef.current >= DEV_MODE_VERSION_TAP_COUNT) {
            versionTapCountRef.current = 0;
            onSwitchToDevMode();
        }
    }, [onSwitchToDevMode]);

    return (
        <div className="cu-settings-section cu-settings-section--about" aria-labelledby="cu-settings-grp-about">
            <div className="cu-settings-switch-host cu-settings-about-host">
                <button
                    type="button"
                    className={`cu-settings-about-trigger${isAboutExpanded ? ' cu-settings-about-trigger--open' : ''}`}
                    aria-expanded={isAboutExpanded}
                    aria-controls="cu-settings-about-content"
                    onClick={() => setIsAboutExpanded((v) => !v)}
                >
                    <span className="cu-settings-about-trigger-label">{t('settings.about')}</span>
                    <SettingsAboutChevronIcon expanded={isAboutExpanded} />
                </button>
                {isAboutExpanded && (
                    <div
                        id="cu-settings-about-content"
                        className="cu-settings-about-body"
                        role="region"
                        aria-labelledby="cu-settings-grp-about"
                    >
                        <dl className="cu-settings-about-list">
                            <div className="cu-settings-about-row">
                                <dt className="cu-settings-about-dt">{t('settings.version')}</dt>
                                <dd className="cu-settings-about-dd">
                                    <button
                                        type="button"
                                        className="cu-settings-about-version-btn"
                                        onClick={handleVersionTap}
                                        aria-label={t('settings.version')}
                                    >
                                        {APP_VERSION}
                                    </button>
                                </dd>
                            </div>
                        </dl>
                    </div>
                )}
            </div>
        </div>
    );
};

export default AboutSettingsCard;
