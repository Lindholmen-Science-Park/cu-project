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

interface EnvironmentalLightWidgetProps {
    isVisible: boolean;
    timeOfDay: number;
    onTimeOfDayChange?: (time: number) => void;
    dayOfYear: number;
    onDayOfYearChange?: (day: number) => void;
    onClose: () => void;
}

const EnvironmentalLightWidget: React.FC<EnvironmentalLightWidgetProps> = ({
    isVisible,
    timeOfDay,
    onTimeOfDayChange,
    dayOfYear,
    onDayOfYearChange,
    onClose
}) => {
    if (!isVisible) {
        return null;
    }

    return (
        <div className="environmental-light-widget">
            <div className="environmental-light-header">
                <h3 className="environmental-light-title">🌤️ Environmental Light Settings</h3>
                <button 
                    className="environmental-light-close"
                    onClick={onClose}
                    title="Close Environmental Light Settings"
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
                            max="24"
                            step="0.1"
                            value={timeOfDay}
                            onChange={(e) => onTimeOfDayChange && onTimeOfDayChange(parseFloat(e.target.value))}
                            className="sky-slider"
                        />
                        <div className="sky-display">
                            <span className="sky-value">{timeOfDay.toFixed(1)}h</span>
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
            </div>
        </div>
    );
};

export default EnvironmentalLightWidget;
