import React from 'react';
import { useTranslation } from 'react-i18next';
import navigationIconUrl from '@icons/navigation/navigation.svg';
import flagPennantIconUrl from '@icons/onboarding/flag-pennant_lemon.svg';
import { useNavTour } from './navTour/NavTourContext';
import './SagaWelcomeOnboarding.css';

const SagaWelcomeOnboarding: React.FC = () => {
    const { t } = useTranslation();
    const navTour = useNavTour();

    return (
        <div
            className="saga-welcome-onboarding"
            aria-label={t('onboarding.sagaWelcomeAriaLabel')}
        >
            <div className="saga-welcome-onboarding__panel">
                <div className="saga-welcome-onboarding__bubble-slot" aria-hidden="true" />
                <div className="saga-welcome-onboarding__cta-row" role="group" aria-label={t('onboarding.sagaWelcomeCtaGroup')}>
                <button
                    type="button"
                    className="saga-welcome-onboarding__cta"
                    onClick={navTour.startNavTour}
                >
                    <img
                        className="saga-welcome-onboarding__cta-icon"
                        src={navigationIconUrl}
                        alt=""
                        width={13}
                        height={13}
                        aria-hidden="true"
                        draggable={false}
                    />
                    <span className="saga-welcome-onboarding__cta-label">
                        {t('onboarding.howDoINavigate')}
                    </span>
                </button>
                <button
                    type="button"
                    className="saga-welcome-onboarding__cta saga-welcome-onboarding__cta--placeholder"
                    disabled
                    aria-disabled="true"
                    aria-label={t('onboarding.takeWelcomeTourComingSoon')}
                >
                    <img
                        className="saga-welcome-onboarding__cta-icon"
                        src={flagPennantIconUrl}
                        alt=""
                        width={13}
                        height={13}
                        aria-hidden="true"
                        draggable={false}
                    />
                    <span className="saga-welcome-onboarding__cta-label">
                        {t('onboarding.takeWelcomeTour')}
                    </span>
                </button>
                </div>
            </div>
        </div>
    );
};

export default SagaWelcomeOnboarding;
