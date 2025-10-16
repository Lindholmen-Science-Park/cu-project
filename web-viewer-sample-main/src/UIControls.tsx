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
}

const UIControls: React.FC<UIControlsProps> = ({ 
    currentCamera, 
    onCameraChange,
    currentPhysics,
    onPhysicsChange,
    isVisible 
}) => {
    const [isMenuOpen, setIsMenuOpen] = useState(false);
    const [isPhysicsLoading, setIsPhysicsLoading] = useState(false);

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
            </div>
        </div>
    );
};

export default UIControls;
