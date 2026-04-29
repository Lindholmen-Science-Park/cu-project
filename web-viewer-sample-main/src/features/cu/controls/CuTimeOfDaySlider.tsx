import React from 'react';
import { useTranslation } from 'react-i18next';
import RangeTrackWithIcons from './RangeTrackWithIcons';
import CuDiscreteSliderTicks from './CuDiscreteSliderTicks';
import { SettingsIconAssets, SettingsSliderEndIcons } from './settings-icons/SettingsIcons';
import { useEnvironment } from '../../streaming/contexts';
import {
    CU_SLIDER_MAX_MINUTES,
    CU_SLIDER_MIN_MINUTES,
    CU_TIME_OF_DAY_TICK_KEYS_QUICK,
    CU_TIME_OF_DAY_TICK_KEYS_WORLD3D,
    formatTimeOfDayLabelHh,
} from '../constants';

export type CuTimeOfDaySliderVariant = 'quick' | 'world3d';

interface CuTimeOfDaySliderProps {
    variant: CuTimeOfDaySliderVariant;
}

/**
 * Shared time-of-day range for Quick settings and Settings → 3D world.
 * Quick: 60-minute steps, midnight at max; ticks stack below rail. World3d: 1-minute steps; ticks under track column.
 */
const CuTimeOfDaySlider: React.FC<CuTimeOfDaySliderProps> = ({ variant }) => {
    const { timeOfDayMinutes, applyTimeOfDay } = useEnvironment();
    const { t } = useTranslation();

    const timeSliderMinutes =
        timeOfDayMinutes === 0
            ? CU_SLIDER_MAX_MINUTES
            : Math.max(CU_SLIDER_MIN_MINUTES, Math.min(CU_SLIDER_MAX_MINUTES, timeOfDayMinutes));

    const onChangeQuick = (e: React.ChangeEvent<HTMLInputElement>) => {
        const raw = Number(e.target.value);
        applyTimeOfDay(raw >= CU_SLIDER_MAX_MINUTES ? 0 : raw);
    };

    const onChangeWorld3d = (e: React.ChangeEvent<HTMLInputElement>) => {
        const v = Number(e.target.value);
        if (Number.isFinite(v)) {
            applyTimeOfDay(
                Math.min(CU_SLIDER_MAX_MINUTES, Math.max(CU_SLIDER_MIN_MINUTES, Math.round(v))),
            );
        }
    };

    const tickKeys = variant === 'quick' ? CU_TIME_OF_DAY_TICK_KEYS_QUICK : CU_TIME_OF_DAY_TICK_KEYS_WORLD3D;
    const tickLabels = tickKeys.map((key) => t(key));

    if (variant === 'quick') {
        return (
            <div className="cu-time-slider-stack">
                <RangeTrackWithIcons
                    railClassName="cu-time-slider-rail cu-time-slider-rail--quick"
                    startIconClassName="cu-time-slider-end-icon"
                    endIconClassName="cu-time-slider-end-icon"
                    trackWrapClassName="cu-time-slider-track-wrap cu-time-slider-track-wrap--230"
                    trackClassName="cu-time-slider-track-img"
                    trackSrc={SettingsIconAssets.track254}
                    startIcon={SettingsSliderEndIcons.worldTimeStart}
                    endIcon={SettingsSliderEndIcons.worldTimeEnd}
                >
                    <input
                        id="cu-time-of-day-slider"
                        type="range"
                        className="cu-time-slider"
                        min={CU_SLIDER_MIN_MINUTES}
                        max={CU_SLIDER_MAX_MINUTES}
                        step={60}
                        value={timeSliderMinutes}
                        onChange={onChangeQuick}
                        aria-label={t('people.timeOfDayAria')}
                        aria-valuemin={CU_SLIDER_MIN_MINUTES}
                        aria-valuemax={CU_SLIDER_MAX_MINUTES}
                        aria-valuenow={timeSliderMinutes}
                        aria-valuetext={formatTimeOfDayLabelHh(timeOfDayMinutes)}
                    />
                </RangeTrackWithIcons>
                <CuDiscreteSliderTicks labels={tickLabels} className="cu-discrete-slider-ticks--quick" />
            </div>
        );
    }

    return (
        <div className="cu-settings-world3d-time-slider-stack">
            <RangeTrackWithIcons
                railClassName="cu-settings-world3d-slider-block cu-settings-world3d-slider-block--time-of-day"
                startIconClassName="cu-settings-world3d-time-icon"
                endIconClassName="cu-settings-world3d-time-icon cu-settings-world3d-time-icon--moon"
                trackWrapClassName="cu-settings-world3d-slider-rail-inner-time"
                trackClassName="cu-settings-world3d-track-bg"
                trackSrc={SettingsIconAssets.track254}
                startIcon={SettingsSliderEndIcons.worldTimeStart}
                endIcon={SettingsSliderEndIcons.worldTimeEnd}
                trackColumnClassName="cu-settings-world3d-time-track-column cu-settings-world3d-slider-rail--time-of-day"
                belowTrack={
                    <CuDiscreteSliderTicks
                        labels={tickLabels}
                        className="cu-discrete-slider-ticks--under-world3d-time-track"
                    />
                }
            >
                <input
                    type="range"
                    className="cu-settings-world3d-range cu-settings-world3d-range--time-of-day"
                    min={CU_SLIDER_MIN_MINUTES}
                    max={CU_SLIDER_MAX_MINUTES}
                    step={1}
                    value={timeOfDayMinutes}
                    onChange={onChangeWorld3d}
                    aria-label={t('settings.timeOfDay')}
                    aria-valuemin={CU_SLIDER_MIN_MINUTES}
                    aria-valuemax={CU_SLIDER_MAX_MINUTES}
                    aria-valuenow={timeOfDayMinutes}
                />
            </RangeTrackWithIcons>
        </div>
    );
};

export default CuTimeOfDaySlider;
