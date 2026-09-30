import React from 'react';
import { useTranslation } from 'react-i18next';
import { venueMapDensityPersonHighUrl, venueMapDensityPersonLowUrl } from '../VenueMapIcons';
import './VenueMapCrowdDensityMeter.css';

interface VenueMapCrowdDensityMeterProps {
    className?: string;
    onOpen?: () => void;
}

const VenueMapCrowdDensityMeter: React.FC<VenueMapCrowdDensityMeterProps> = ({ className, onOpen }) => {
    const { t } = useTranslation();
    const scale = (
        <div className="vm-crowd-meter-scale">
            <img src={venueMapDensityPersonLowUrl} alt="" width={16} height={20} />
            <div className="vm-crowd-meter-bar">
                <span className="vm-crowd-meter-seg vm-crowd-meter-seg--low">
                    <span className="vm-crowd-meter-seg-label">{t('venueMap.densityLow')}</span>
                </span>
                <span className="vm-crowd-meter-seg vm-crowd-meter-seg--mid" />
                <span className="vm-crowd-meter-seg vm-crowd-meter-seg--high">
                    <span className="vm-crowd-meter-seg-label">{t('venueMap.densityHigh')}</span>
                </span>
            </div>
            <img src={venueMapDensityPersonHighUrl} alt="" width={28} height={20} />
        </div>
    );

    if (onOpen) {
        return (
            <button
                type="button"
                className={className ? `vm-crowd-meter ${className}` : 'vm-crowd-meter'}
                onClick={(e) => {
                    e.stopPropagation();
                    onOpen();
                }}
            >
                <span className="vm-crowd-meter-title">{t('venueMap.crowdDensity')}</span>
                {scale}
                <span className="sr-only">{t('venueMap.crowdDensityScaleAria')}</span>
                <span className="sr-only">{t('venueMap.sensoryOpenFromLegend')}</span>
            </button>
        );
    }

    return (
        <section
            className={className ? `vm-crowd-meter ${className}` : 'vm-crowd-meter'}
            aria-label={t('venueMap.crowdDensity')}
        >
            <h2 className="vm-crowd-meter-title">{t('venueMap.crowdDensity')}</h2>
            <div className="vm-crowd-meter-scale" role="img" aria-label={t('venueMap.crowdDensityScaleAria')}>
                <img src={venueMapDensityPersonLowUrl} alt="" width={16} height={20} aria-hidden />
                <div className="vm-crowd-meter-bar">
                <span className="vm-crowd-meter-seg vm-crowd-meter-seg--low">
                    <span className="vm-crowd-meter-seg-label">{t('venueMap.densityLow')}</span>
                </span>
                <span className="vm-crowd-meter-seg vm-crowd-meter-seg--mid" />
                <span className="vm-crowd-meter-seg vm-crowd-meter-seg--high">
                    <span className="vm-crowd-meter-seg-label">{t('venueMap.densityHigh')}</span>
                </span>
                </div>
                <img src={venueMapDensityPersonHighUrl} alt="" width={28} height={20} aria-hidden />
            </div>
        </section>
    );
};

export default VenueMapCrowdDensityMeter;
