import React from 'react';
import { useTranslation } from 'react-i18next';
import densityPersonLowUrl from '@icons/venue_map_icons/density_person_low.svg';
import densityPersonHighUrl from '@icons/venue_map_icons/density_person_high.svg';
import './VenueMapCrowdDensityMeter.css';

interface VenueMapCrowdDensityMeterProps {
    className?: string;
}

const VenueMapCrowdDensityMeter: React.FC<VenueMapCrowdDensityMeterProps> = ({ className }) => {
    const { t } = useTranslation();

    return (
        <section
            className={className ? `vm-crowd-meter ${className}` : 'vm-crowd-meter'}
            aria-label={t('venueMap.crowdDensity')}
        >
            <h2 className="vm-crowd-meter-title">{t('venueMap.crowdDensity')}</h2>
            <div className="vm-crowd-meter-scale" role="img" aria-label={t('venueMap.crowdDensityScaleAria')}>
                <img src={densityPersonLowUrl} alt="" width={16} height={20} aria-hidden />
                <div className="vm-crowd-meter-bar">
                    <span className="vm-crowd-meter-seg vm-crowd-meter-seg--low">
                        <span className="vm-crowd-meter-seg-label">{t('venueMap.densityLow')}</span>
                    </span>
                    <span className="vm-crowd-meter-seg vm-crowd-meter-seg--mid" aria-hidden />
                    <span className="vm-crowd-meter-seg vm-crowd-meter-seg--high">
                        <span className="vm-crowd-meter-seg-label">{t('venueMap.densityHigh')}</span>
                    </span>
                </div>
                <img src={densityPersonHighUrl} alt="" width={28} height={20} aria-hidden />
            </div>
        </section>
    );
};

export default VenueMapCrowdDensityMeter;
