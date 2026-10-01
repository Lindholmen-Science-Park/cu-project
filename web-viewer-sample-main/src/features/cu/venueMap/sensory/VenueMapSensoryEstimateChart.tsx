import React, { useId } from 'react';
import { useTranslation } from 'react-i18next';
import type { VenueMapSensoryEstimate, VenueMapSensoryKind } from './types';
import {
    ESTIMATE_FIRST_HOUR,
    ESTIMATE_LAST_HOUR,
    formatVenueHour,
} from './venueDay';
import './VenueMapSensoryEstimateChart.css';

/** Bars start here so a quiet hall still shows a short bar. */
const SOUND_BAR_FLOOR_DB = 30;
/** Design: ten bars from 08:00 to 00:00, first and last on the ends of the track. */
const BAR_COUNT = 10;
const AXIS_END_HOUR = 24;
const AXIS_HOURS = [8, 12, 16, 19, AXIS_END_HOUR];
const AXIS_SPAN = AXIS_END_HOUR - ESTIMATE_FIRST_HOUR;

/** 08:00 is the first bar centre. 00:00 is the last bar centre. */
function hourAnchor(hour: number): string {
    const along = (hour - ESTIMATE_FIRST_HOUR) / AXIS_SPAN;
    return `calc(var(--vm-estimate-bar) / 2 + ${along} * (100% - var(--vm-estimate-bar)))`;
}

/** Hours whose mid-point falls in this bar. The last bar is 23:00, which ends at midnight. */
function hoursInBar(index: number): number[] {
    const gap = AXIS_SPAN / (BAR_COUNT - 1);
    const center = ESTIMATE_FIRST_HOUR + index * gap;
    const start = index === 0 ? ESTIMATE_FIRST_HOUR : center - gap / 2;
    const end = index === BAR_COUNT - 1 ? AXIS_END_HOUR : center + gap / 2;
    const hours: number[] = [];
    for (let hour = ESTIMATE_FIRST_HOUR; hour <= ESTIMATE_LAST_HOUR; hour += 1) {
        const mid = hour + 0.5;
        if (mid >= start && mid < end) hours.push(hour);
    }
    return hours;
}

interface VenueMapSensoryEstimateChartProps {
    kind: VenueMapSensoryKind;
    estimate: VenueMapSensoryEstimate | null;
    /** Selected hour; null on Live means right now. */
    hour: number | null;
    /** Stockholm hour now, or null when the window is a past period. */
    nowHour: number | null;
    basis: string;
    onHourChange: (hour: number) => void;
}

const VenueMapSensoryEstimateChart: React.FC<VenueMapSensoryEstimateChartProps> = ({
    kind,
    estimate,
    hour,
    nowHour,
    basis,
    onHourChange,
}) => {
    const { t } = useTranslation();
    const titleId = useId();
    const byHour = new Map(estimate?.hours.map((row) => [row.hour, row]) ?? []);
    const valueOf = (h: number): number | null => {
        const row = byHour.get(h);
        return (kind === 'crowd' ? row?.people : row?.soundDb) ?? null;
    };
    const barValue = (index: number): number | null => {
        const samples = hoursInBar(index)
            .map(valueOf)
            .filter((value): value is number => value !== null);
        if (!samples.length) return null;
        return samples.reduce((sum, value) => sum + value, 0) / samples.length;
    };
    const values = Array.from({ length: BAR_COUNT }, (_, index) => barValue(index));
    const present = values.filter((value): value is number => value !== null);
    const max = present.length ? Math.max(...present) : 0;
    const heightOf = (value: number | null): number => {
        if (value === null || max <= 0) return 0;
        if (kind === 'sound') {
            const span = Math.max(1, max - SOUND_BAR_FLOOR_DB);
            return Math.max(0.06, (value - SOUND_BAR_FLOOR_DB) / span);
        }
        return Math.max(0.06, value / max);
    };

    const rawHour = hour ?? nowHour ?? ESTIMATE_FIRST_HOUR;
    const sliderHour = Math.min(AXIS_END_HOUR, Math.max(ESTIMATE_FIRST_HOUR, rawHour));
    const valueText = (h: number): string => {
        const value = valueOf(h >= AXIS_END_HOUR ? ESTIMATE_LAST_HOUR : h);
        const reading = value === null
            ? t('venueMap.estimateNoData')
            : kind === 'crowd'
              ? t('venueMap.estimatePeople', { count: Math.round(value) })
              : t('venueMap.estimateDb', { db: Math.round(value) });
        const label = hour === null && nowHour !== null ? t('venueMap.estimateNow') : formatVenueHour(h);
        return `${label}, ${reading}`;
    };

    const loading = estimate === null;
    const empty = !loading && present.length === 0;

    return (
        <section className={`vm-estimate vm-estimate--${kind}`} aria-labelledby={titleId}>
            <h3 className="vm-estimate-title" id={titleId}>
                <span className="vm-estimate-dot" aria-hidden />
                {t(kind === 'crowd' ? 'venueMap.estimateCrowd' : 'venueMap.estimateSound')}
            </h3>
            <div className="vm-estimate-chart">
            <div className="vm-estimate-plot">
                <div className="vm-estimate-bars" aria-hidden>
                    {values.map((value, index) => (
                        <span
                            key={index}
                            className={`vm-estimate-bar${value === null ? ' vm-estimate-bar--empty' : ''}`}
                            style={{
                                left: `calc(${hourAnchor(ESTIMATE_FIRST_HOUR + (index / (BAR_COUNT - 1)) * AXIS_SPAN)} - var(--vm-estimate-bar) / 2)`,
                                height: `${heightOf(value) * 100}%`,
                            }}
                        />
                    ))}
                </div>
                <div className="vm-estimate-track" aria-hidden />
                <input
                    className="vm-estimate-slider"
                    type="range"
                    min={ESTIMATE_FIRST_HOUR}
                    max={AXIS_END_HOUR}
                    step={1}
                    value={sliderHour}
                    aria-label={t('venueMap.estimateHourLabel')}
                    aria-valuetext={valueText(sliderHour)}
                    onChange={(event) => onHourChange(Number(event.target.value))}
                />
                <span
                    className="vm-estimate-handle"
                    aria-hidden
                    style={{ left: hourAnchor(sliderHour) }}
                />
            </div>
            <div className="vm-estimate-axis" aria-hidden>
                {AXIS_HOURS.map((h) => (
                    <span key={h} style={{ left: hourAnchor(h) }}>
                        {formatVenueHour(h)}
                    </span>
                ))}
            </div>
            </div>
            <p className="vm-estimate-basis" role="status">
                {loading ? t('venueMap.estimateLoading') : empty ? t('venueMap.estimateEmpty') : basis}
            </p>
        </section>
    );
};

export default VenueMapSensoryEstimateChart;
