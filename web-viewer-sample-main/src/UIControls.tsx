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

import React, { useState } from 'react';
import './UIControls.css';

export type CameraType = 'first_person' | 'bird_eye';
export type PhysicsState = 'disabled' | 'enabled';

interface UIControlsProps {
    currentCamera: CameraType;
    onCameraChange: (cameraType: CameraType) => void;
    currentPhysics: PhysicsState;
    onPhysicsChange: (physicsState: PhysicsState) => void;
    isVisible: boolean;
    showWeather: boolean;
    onWeatherToggle: () => void;
    fogIntensity: number;
    onFogIntensityChange: (intensity: number) => void;
    onSpeedChange?: (speed: number) => void;
    // Sky controls
    timeOfDay: number;
    onTimeOfDayChange?: (time: number) => void;
    dayOfYear: number;
    onDayOfYearChange?: (day: number) => void;
}

const UIControls: React.FC<UIControlsProps> = ({ 
    currentCamera, 
    onCameraChange,
    currentPhysics,
    onPhysicsChange,
    isVisible,
    showWeather,
    onWeatherToggle,
    fogIntensity,
    onFogIntensityChange,
    onSpeedChange,
    timeOfDay,
    onTimeOfDayChange,
    dayOfYear,
    onDayOfYearChange
}) => {
    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const [isPhysicsLoading, setIsPhysicsLoading] = useState(false);
    const [movementSpeed, setMovementSpeed] = useState(1.0); // Default speed multiplier

    const handlePhysicsToggle = async () => {
        if (isPhysicsLoading) return;
        
        setIsPhysicsLoading(true);
        
        try {
            const newState = currentPhysics === 'disabled' ? 'enabled' : 'disabled';
            await onPhysicsChange(newState);
        } finally {
            setIsPhysicsLoading(false);
        }
    };

    const toggleMenu = () => {
        setIsMenuOpen(!isMenuOpen);
    };

    const handleCameraChange = (cameraType: CameraType) => {
        onCameraChange(cameraType);
        setIsMenuOpen(false); // Close menu after selection
    };

    const handlePhysicsChange = async () => {
        await handlePhysicsToggle();
        setIsMenuOpen(false); // Close menu after action
    };

    const handleSpeedChange = (newSpeed: number) => {
        setMovementSpeed(newSpeed);
        if (onSpeedChange) {
            onSpeedChange(newSpeed);
        }
    };

    if (!isVisible) {
        return null;
    }

    return (
        <div className="ui-controls">
            {/* Hamburger Menu Button */}
            <button 
                className={`hamburger-menu ${isMenuOpen ? 'open' : ''}`}
                onClick={toggleMenu}
                title="Open Controls"
            >
                <span></span>
                <span></span>
                <span></span>
            </button>

            {/* Controls Menu Overlay */}
            {isMenuOpen && (
                <div className="controls-menu-overlay" onClick={() => setIsMenuOpen(false)}>
                    <div className="controls-menu" onClick={(e) => e.stopPropagation()}>
                        {/* Camera Controls */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title">Camera View</h3>
                            <div className="controls-menu-buttons">
                                <button
                                    className={`controls-menu-button ${currentCamera === 'first_person' ? 'active' : ''}`}
                                    onClick={() => handleCameraChange('first_person')}
                                >
                                    <div className="controls-button-icon">👤</div>
                                    <span>First Person</span>
                                </button>
                                
                                <button
                                    className={`controls-menu-button ${currentCamera === 'bird_eye' ? 'active' : ''}`}
                                    onClick={() => handleCameraChange('bird_eye')}
                                >
                                    <div className="controls-button-icon">🦅</div>
                                    <span>Bird's Eye</span>
                                </button>
                            </div>
                        </div>

                        {/* Physics Controls */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title physics-title">Physics</h3>
                            <div className="controls-menu-buttons">
                                <button
                                    className={`controls-menu-button physics-button ${currentPhysics === 'enabled' ? 'active' : ''} ${isPhysicsLoading ? 'loading' : ''}`}
                                    onClick={handlePhysicsChange}
                                    disabled={isPhysicsLoading}
                                >
                                    <div className="controls-button-icon">
                                        {isPhysicsLoading ? '⏳' : (currentPhysics === 'enabled' ? '🛑' : '▶️')}
                                    </div>
                                    <span>
                                        {isPhysicsLoading ? 'Loading...' : (currentPhysics === 'enabled' ? 'Stop Physics' : 'Start Physics')}
                                    </span>
                                </button>
                            </div>
                        </div>

                        {/* Weather Controls */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title weather-title">Weather</h3>
                            <div className="controls-menu-buttons">
                                <button
                                    className={`controls-menu-button weather-button ${showWeather ? 'active' : ''}`}
                                    onClick={() => {
                                        onWeatherToggle();
                                        setIsMenuOpen(false);
                                    }}
                                >
                                    <div className="controls-button-icon">
                                        {showWeather ? '🌤️' : '☀️'}
                                    </div>
                                    <span>
                                        {showWeather ? 'Hide Weather' : 'Show Weather'}
                                    </span>
                                </button>
                            </div>
                        </div>

                        {/* Fog Controls - Only visible when weather is enabled */}
                        {showWeather && (
                            <div className="controls-menu-section">
                                <h3 className="controls-menu-title fog-title">Simple Fog</h3>
                                <div className="controls-menu-buttons">
                                    <div className="fog-control">
                                        <div className="fog-slider-container">
                                            <input
                                                type="range"
                                                min="0"
                                                max="1"
                                                step="0.1"
                                                value={fogIntensity}
                                                onChange={(e) => onFogIntensityChange(parseFloat(e.target.value))}
                                                className="fog-slider"
                                            />
                                            <div className="fog-display">
                                                <span className="fog-value">{fogIntensity.toFixed(1)}</span>
                                                <span className="fog-label">
                                                    {fogIntensity === 0 ? 'Disabled' :
                                                     fogIntensity < 0.3 ? 'Light' :
                                                     fogIntensity < 0.6 ? 'Medium' :
                                                     fogIntensity < 0.8 ? 'Heavy' : 'Dense'}
                                                </span>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        )}

                        {/* Movement Speed Controls */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title speed-title">Movement Speed</h3>
                            <div className="controls-menu-buttons">
                                <div className="speed-control">
                                    <div className="speed-slider-container">
                                        <input
                                            type="range"
                                            min="0.1"
                                            max="10.0"
                                            step="0.1"
                                            value={movementSpeed}
                                            onChange={(e) => handleSpeedChange(parseFloat(e.target.value))}
                                            className="speed-slider"
                                        />
                                        <div className="speed-display">
                                            <span className="speed-value">{movementSpeed.toFixed(1)}x</span>
                                            <span className="speed-label">
                                                {movementSpeed < 0.5 ? 'Very Slow' :
                                                 movementSpeed < 1.0 ? 'Slow' :
                                                 movementSpeed < 2.0 ? 'Normal' :
                                                 movementSpeed < 3.0 ? 'Fast' :
                                                 movementSpeed < 5.0 ? 'Very Fast' :
                                                 movementSpeed < 7.0 ? 'Extreme' : 'Ludicrous'}
                                            </span>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>

                        {/* Sky Controls */}
                        <div className="controls-menu-section">
                            <h3 className="controls-menu-title sky-title">🌤️ Dynamic Sky</h3>
                            <div className="controls-menu-buttons">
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
                    </div>
                </div>
            )}

            {/* Quick Status Indicator */}
            <div className="quick-status">
                <div className="status-item">
                    <span className="status-icon">👤</span>
                    <span className="status-text">{currentCamera === 'first_person' ? '1st Person' : 'Bird Eye'}</span>
                </div>
                <div className="status-item">
                    <span className="status-icon">{currentPhysics === 'enabled' ? '🛑' : '▶️'}</span>
                    <span className="status-text">{currentPhysics === 'enabled' ? 'Physics On' : 'Physics Off'}</span>
                </div>
                {showWeather && (
                    <div className="status-item">
                        <span className="status-icon">🌤️</span>
                        <span className="status-text">Weather On</span>
                    </div>
                )}
                {showWeather && fogIntensity > 0 && (
                    <div className="status-item">
                        <span className="status-icon">🌫️</span>
                        <span className="status-text">Fog {fogIntensity.toFixed(1)}</span>
                    </div>
                )}
            </div>
        </div>
    );
};

export default UIControls;
