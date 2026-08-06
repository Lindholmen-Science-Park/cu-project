import React, { useState, useRef, useCallback, useEffect } from 'react';
import { useCuModalBackgroundInert } from '../../hooks/useCuModalBackgroundInert';
import { useModalAccessibility } from '../../../streaming/hooks/useModalAccessibility';
import { SettingsLanguageId } from '../../types';
import LanguageDropdown from '../../controls/LanguageDropdown';
import ExportShareChannelButton from '../../controls/ExportShareChannelButton';
import { MainViewLogoIcon } from '../../controls/main-icons/MainViewIcons';
import decorativeArcsUrl from '@icons/loading/decorativeArcs.svg';
import girlAvt2Url from '@icons/onboarding/girl-avt2.svg';
import { useTranslation } from 'react-i18next';
import { useAppUI, useCuUiPrefs } from '../../../streaming/contexts';
import './OnboardingOverlay.css';

const OnboardingOverlay: React.FC = () => {
    const appUI = useAppUI();
    const onDone = appUI.handleOnboardingLanguageDone;
    const { t } = useTranslation();
    const { settingsLanguageId, setLanguage, confirmOnboardingLanguage } = useCuUiPrefs();
    useCuModalBackgroundInert(true);
    const overlayRef = useRef<HTMLDivElement>(null);
    useModalAccessibility(overlayRef, { enabled: true });
    const [language, setLanguageSelection] = useState<SettingsLanguageId>(settingsLanguageId);

    useEffect(() => {
        setLanguageSelection(settingsLanguageId);
    }, [settingsLanguageId]);

    const handleLanguageChange = useCallback((id: SettingsLanguageId) => {
        setLanguageSelection(id);
        setLanguage(id, { persist: false });
    }, [setLanguage]);

    const handleDone = useCallback(() => {
        confirmOnboardingLanguage(language);
        onDone();
    }, [confirmOnboardingLanguage, language, onDone]);

    useEffect(() => {
        const raf = requestAnimationFrame(() => {
            const trigger = overlayRef.current?.querySelector<HTMLButtonElement>(
                '.cu-lang-dropdown-trigger',
            );
            trigger?.focus({ preventScroll: true });
        });
        return () => cancelAnimationFrame(raf);
    }, []);

    return (
        <div
            ref={overlayRef}
            className="onboarding-overlay onboarding-overlay--language"
            role="dialog"
            aria-modal="true"
            aria-labelledby="onboarding-minimal-heading"
        >
            <img
                className="onboarding-overlay__arcs"
                src={decorativeArcsUrl}
                alt=""
                aria-hidden="true"
                draggable={false}
            />
            <img
                className="onboarding-minimal-avatar onboarding-minimal-avatar--enter"
                src={girlAvt2Url}
                alt=""
                aria-hidden="true"
                draggable={false}
            />
            <div className="onboarding-minimal-card onboarding-minimal-card--enter">
                <div className="onboarding-minimal-card__content">
                    <h2 id="onboarding-minimal-heading" className="onboarding-minimal-heading">
                        {t('onboarding.welcomeHeading')}
                    </h2>
                    <p className="onboarding-minimal-subheading" id="onboarding-minimal-lang-prompt">
                        {t('onboarding.languagePrompt')}
                    </p>
                    <div
                        className="onboarding-language-wrap onboarding-language-wrap--minimal"
                        aria-labelledby="onboarding-minimal-lang-prompt"
                    >
                        <LanguageDropdown
                            value={language}
                            onChange={handleLanguageChange}
                            variant="onboarding"
                        />
                    </div>
                </div>
            </div>
            <ExportShareChannelButton
                className="onboarding-cta onboarding-cta--language onboarding-cta--enter"
                size="lg"
                icon={<MainViewLogoIcon className="cu-export-share-channel-btn__icon" />}
                label={t('onboarding.letsStartExploring')}
                onClick={handleDone}
            />
        </div>
    );
};

export default OnboardingOverlay;
