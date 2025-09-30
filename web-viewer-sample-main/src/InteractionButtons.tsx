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

import React, { useState, useEffect } from 'react';
import { AppStreamer } from '@nvidia/omniverse-webrtc-streaming-library';
import './InteractionButtons.css';

interface InteractionButtonsProps {
    isActive: boolean;
    onCustomEvent?: (event: any) => void;
}

const InteractionButtons: React.FC<InteractionButtonsProps> = ({ isActive, onCustomEvent }) => {
    const [showTestButton, setShowTestButton] = useState(false);
    const [interactionMessage, setInteractionMessage] = useState('');

    useEffect(() => {
        // Handle custom events from the USD scene
        const handleCustomEvent = (event: any) => {
            try {
                // Check if the event is wrapped in a payload (from Kit application)
                let actualEvent = event;
                if (event.event_type === 'playerInteractionEvent' && event.payload) {
                    actualEvent = event.payload;
                }
                
                if (actualEvent.event_type === 'player_interaction') {
                    if (actualEvent.action === 'entered_box') {
                        setShowTestButton(true);
                        setInteractionMessage(actualEvent.payload?.message || 'Player entered interaction area');
                    } else if (actualEvent.action === 'exited_box') {
                        setShowTestButton(false);
                        setInteractionMessage(actualEvent.payload?.message || 'Player exited interaction area');
                    }
                } else if (actualEvent.event_type === 'ui_interaction') {
                    if (actualEvent.action === 'test_button_clicked') {
                        setInteractionMessage(actualEvent.payload?.message || 'Test button was clicked!');
                    }
                }
            } catch (error) {
                console.error('Error handling custom event:', error);
            }
        };

        // Listen for custom events from AppStream
        const handleWindowEvent = (event: any) => {
            handleCustomEvent(event.detail);
        };

        // Set up both event handlers
        if (onCustomEvent) {
            onCustomEvent(handleCustomEvent);
        }
        
        // Listen for window custom events
        window.addEventListener('playerInteraction', handleWindowEvent);

        return () => {
            // Cleanup
            window.removeEventListener('playerInteraction', handleWindowEvent);
        };
    }, [onCustomEvent]);

    const handleTestButtonClick = () => {
        try {
            // Send message back to the USD scene
            const message = {
                event_type: 'ui_interaction',
                action: 'test_button_clicked',
                payload: {
                    message: 'Test button clicked from web UI',
                    timestamp: Date.now()
                }
            };
            
            AppStreamer.sendMessage(JSON.stringify(message));
            console.log('Test button clicked, message sent to USD scene');
        } catch (error) {
            console.error('Error sending test button click message:', error);
        }
    };

    if (!isActive || !showTestButton) {
        return null;
    }

    return (
        <div className="interaction-buttons-container">
            <div className="interaction-message">
                {interactionMessage}
            </div>
            <button 
                className="test-button"
                onClick={handleTestButtonClick}
            >
                Test Button
            </button>
        </div>
    );
};

export default InteractionButtons;