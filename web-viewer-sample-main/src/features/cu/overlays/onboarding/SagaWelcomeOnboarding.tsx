import React from 'react';
import { useTranslation } from 'react-i18next';
import { MainViewNavigationIcon } from '../../controls/main-icons/MainViewIcons';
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
                <div className="saga-welcome-onboarding__cta-row">
                    <button
                        type="button"
                        className="saga-welcome-onboarding__cta"
                        onClick={navTour.startNavTour}
                    >
                        <MainViewNavigationIcon
                            className="saga-welcome-onboarding__cta-icon"
                            width={16}
                            height={16}
                        />
                        <span className="saga-welcome-onboarding__cta-label">
                            {t('onboarding.howDoINavigate')}
                        </span>
                    </button>
                </div>
            </div>
        </div>
    );
};

export default SagaWelcomeOnboarding;
