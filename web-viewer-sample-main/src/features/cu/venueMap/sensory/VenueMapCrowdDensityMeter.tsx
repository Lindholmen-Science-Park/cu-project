import React from 'react';
import { useTranslation } from 'react-i18next';
import { venueMapDensityPersonHighUrl, venueMapDensityPersonLowUrl } from '../VenueMapIcons';
import type { VenueMapSensoryKind } from './types';
import './VenueMapCrowdDensityMeter.css';

interface VenueMapCrowdDensityMeterProps {
    kind?: VenueMapSensoryKind;
    className?: string;
    onOpen?: () => void;
}

/** Signal-strength glyph beside the sound scale; `filled` bars of four are solid. */
const SoundBars: React.FC<{ filled: number }> = ({ filled }) => (
    <svg width="22" height="16" viewBox="0 0 22 16" aria-hidden>
        {[0, 1, 2, 3].map((index) => (
            <rect
                key={index}
                x={index * 6}
                y={12 - index * 4}
                width="3"
                height={4 + index * 4}
                rx="1"
                fill="#351a84"
                opacity={index < filled ? 1 : 0.3}
            />
        ))}
    </svg>
);

const VenueMapCrowdDensityMeter: React.FC<VenueMapCrowdDensityMeterProps> = ({ kind = 'crowd', className, onOpen }) => {
    const { t } = useTranslation();
    const sound = kind === 'sound';
    const title = t(sound ? 'venueMap.sensorySoundLevel' : 'venueMap.crowdDensity');
    const scaleAria = t(sound ? 'venueMap.soundLevelScaleAria' : 'venueMap.crowdDensityScaleAria');
    const rootClass = ['vm-crowd-meter', sound ? 'vm-crowd-meter--sound' : '', className ?? ''].filter(Boolean).join(' ');
    const bar = (
        <div className="vm-crowd-meter-bar">
            <span className="vm-crowd-meter-seg vm-crowd-meter-seg--low">
                <span className="vm-crowd-meter-seg-label">{t('venueMap.densityLow')}</span>
            </span>
            <span className="vm-crowd-meter-seg vm-crowd-meter-seg--mid" />
            <span className="vm-crowd-meter-seg vm-crowd-meter-seg--high">
                <span className="vm-crowd-meter-seg-label">{t('venueMap.densityHigh')}</span>
            </span>
        </div>
    );
    const lowGlyph = sound
        ? <SoundBars filled={1} />
        : <img src={venueMapDensityPersonLowUrl} alt="" width={16} height={20} aria-hidden />;
    const highGlyph = sound
        ? <SoundBars filled={4} />
        : <img src={venueMapDensityPersonHighUrl} alt="" width={28} height={20} aria-hidden />;

    if (onOpen) {
        return (
            <button
                type="button"
                className={rootClass}
                onClick={(e) => {
                    e.stopPropagation();
                    onOpen();
                }}
            >
                <span className="vm-crowd-meter-title">{title}</span>
                <div className="vm-crowd-meter-scale">
                    {lowGlyph}
                    {bar}
                    {highGlyph}
                </div>
                <span className="sr-only">{scaleAria}</span>
                <span className="sr-only">{t('venueMap.sensoryOpenFromLegend')}</span>
            </button>
        );
    }

    return (
        <section className={rootClass} aria-label={title}>
            <h2 className="vm-crowd-meter-title">{title}</h2>
            <div className="vm-crowd-meter-scale" role="img" aria-label={scaleAria}>
                {lowGlyph}
                {bar}
                {highGlyph}
            </div>
        </section>
    );
};

export default VenueMapCrowdDensityMeter;
