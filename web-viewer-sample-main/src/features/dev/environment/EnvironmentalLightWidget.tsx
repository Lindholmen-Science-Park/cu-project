/*
 * SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
 * SPDX-License-Identifier: LicenseRef-NvidiaProprietary
 *
 * NVIDIA CORPORATION, its affiliates and licensors retain all intellectual
 * property and proprietary rights in and to this material, related
 * documentation and any modifications thereto. Any use, reproduction,
 * disclosure or distribution of this material and related documentation
 * without an express license agreement from NVIDIA CORPORATION or
 * its affiliates is strictly prohibited.
 */

import React from 'react';
import './EnvironmentalLightWidget.css';

const WEATHER_PRESET_OPTIONS = [
    { value: 'clearSky', label: 'Clear Sky' },
    { value: 'partlyCloudy', label: 'Partly Cloudy' },
    { value: 'cloudy', label: 'Cloudy' },
    { value: 'overcast', label: 'Overcast' },
    { value: 'lightSnow', label: 'Light Snow' },
    { value: 'heavySnow', label: 'Heavy Snow' },
    { value: 'rainy', label: 'Rainy' },
    { value: 'darkStorm', label: 'Dark Storm' },
];

interface EnvironmentalLightWidgetProps {
    isVisible: boolean;
    timeOfDay: number;
    onTimeOfDayChange?: (time: number) => void;
    dayOfYear: number;
    onDayOfYearChange?: (day: number) => void;
    cloudCoverage: number;
    onCloudCoverageChange?: (coverage: number) => void;
    cumulusEnabled: boolean;
    onCumulusToggle?: () => void;
    weatherPreset: string;
    onWeatherPresetChange?: (preset: string) => void;
    onClose: () => void;
}

const EnvironmentalLightWidget: React.FC<EnvironmentalLightWidgetProps> = ({
    isVisible,
    timeOfDay,
    onTimeOfDayChange,
    dayOfYear,
    onDayOfYearChange,
    cloudCoverage,
    onCloudCoverageChange,
    cumulusEnabled,
    onCumulusToggle,
    weatherPreset,
    onWeatherPresetChange,
    onClose
}) => {
    if (!isVisible) {
        return null;
    }

    return (
        <div className="environmental-light-widget">
            <div className="environmental-light-header">
                <h3 className="environmental-light-title">🌤️ Dynamic Sky Settings</h3>
                <button 
                    className="environmental-light-close"
                    onClick={onClose}
                    title="Close Dynamic Sky Settings"
                >
                    ✕
                </button>
            </div>
            
            <div className="environmental-light-content">
                {/* Time of Day */}
                <div className="sky-control">
                    <label className="sky-label">Time of Day</label>
                    <div className="sky-slider-container">
                        <input
                            type="range"
                            min="0"
                            max="23"
                            step="1"
                            value={timeOfDay}
                            onChange={(e) => onTimeOfDayChange && onTimeOfDayChange(parseFloat(e.target.value))}
                            className="sky-slider"
                        />
                        <div className="sky-display">
                            <span className="sky-value">{Math.round(timeOfDay)}h</span>
                            <span className="sky-label-text">
                                {timeOfDay < 6 ? 'Night' :
                                 timeOfDay < 8 ? 'Dawn' :
                                 timeOfDay < 18 ? 'Day' :
                                 timeOfDay < 20 ? 'Dusk' : 'Night'}
                            </span>
                        </div>
                    </div>
                </div>

                {/* Day of Year */}
                <div className="sky-control">
                    <label className="sky-label">Day of Year</label>
                    <div className="sky-slider-container">
                        <input
                            type="range"
                            min="1"
                            max="365"
                            step="1"
                            value={dayOfYear}
                            onChange={(e) => onDayOfYearChange && onDayOfYearChange(parseInt(e.target.value))}
                            className="sky-slider"
                        />
                        <div className="sky-display">
                            <span className="sky-value">{dayOfYear}</span>
                            <span className="sky-label-text">
                                {dayOfYear < 80 ? 'Winter' :
                                 dayOfYear < 172 ? 'Spring' :
                                 dayOfYear < 266 ? 'Summer' :
                                 dayOfYear < 355 ? 'Fall' : 'Winter'}
                            </span>
                        </div>
                    </div>
                </div>

                <div className="sky-control-divider" />

                {/* Weather Preset */}
                <div className="sky-control">
                    <label className="sky-label">Weather Preset</label>
                    <select
                        className="sky-select"
                        value={weatherPreset}
                        onChange={(e) => onWeatherPresetChange && onWeatherPresetChange(e.target.value)}
                    >
                        {WEATHER_PRESET_OPTIONS.map(opt => (
                            <option key={opt.value} value={opt.value}>{opt.label}</option>
                        ))}
                    </select>
                </div>

                {/* Cloud Coverage */}
                <div className="sky-control">
                    <label className="sky-label">Cloud Coverage</label>
                    <div className="sky-slider-container">
                        <input
                            type="range"
                            min="0"
                            max="1"
                            step="0.01"
                            value={cloudCoverage}
                            onChange={(e) => onCloudCoverageChange && onCloudCoverageChange(parseFloat(e.target.value))}
                            className="sky-slider"
                        />
                        <div className="sky-display">
                            <span className="sky-value">{Math.round(cloudCoverage * 100)}%</span>
                            <span className="sky-label-text">
                                {cloudCoverage < 0.3 ? 'Blue Sky' :
                                 cloudCoverage < 0.6 ? 'Default' : 'Overcast'}
                            </span>
                        </div>
                    </div>
                </div>

                {/* Cumulus Clouds Toggle */}
                <div className="sky-control">
                    <label className="sky-toggle-row">
                        <span className="sky-label" style={{ marginBottom: 0 }}>Cumulus Clouds</span>
                        <input
                            type="checkbox"
                            checked={cumulusEnabled}
                            onChange={() => onCumulusToggle && onCumulusToggle()}
                            className="sky-checkbox"
                        />
                    </label>
                </div>
            </div>
        </div>
    );
};

export default EnvironmentalLightWidget;


