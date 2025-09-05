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
import React, { useState, useEffect, useCallback, useRef } from 'react';
import AppStream from './AppStream';
import { AppProps } from './Window';
import StreamConfig from '../stream.config.json';

const StreamOnlyWindow: React.FC<AppProps> = (props) => {
    const [streamReady, setStreamReady] = useState(false);
    const [loadingText, setLoadingText] = useState(
        StreamConfig.source === "local" ? "Connecting to local stream..." : "Connecting to stream..."
    );
    const [appStreamKey, setAppStreamKey] = useState(Date.now());
    const timeoutRef = useRef<number | null>(null);

    // Handle stream started
    const handleStreamStarted = useCallback(() => {
        console.log("The streaming session has started!");
        
        // Clear the connection timeout
        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current);
            timeoutRef.current = null;
        }
        
        setStreamReady(true);
        setLoadingText("Stream connected!");
    }, []);

    // Handle custom events
    const handleCustomEvent = useCallback((event: any) => {
        console.log(event);
    }, []);

    // Handle stream focus
    const handleAppStreamFocus = useCallback(() => {
        console.log('User is interacting in streamed viewer');
    }, []);

    // Handle stream blur
    const handleAppStreamBlur = useCallback(() => {
        console.log('User is not interacting in streamed viewer');
    }, []);

    // Handle stream failed
    const handleStreamFailed = useCallback(() => {
        console.log('Stream connection failed');
        
        // Clear the existing timeout
        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current);
            timeoutRef.current = null;
        }
        
        setStreamReady(false);
        setLoadingText("Connection failed. Cleaning up...");
        
        // Call the parent cleanup function first
        if (props.onStreamFailed) {
            props.onStreamFailed();
        }
        
        // Wait a bit for cleanup, then show retry option
        setTimeout(() => {
            setLoadingText("Connection failed. Click retry to try again.");
        }, 1000);
    }, [props]);

    // Manual retry connection
    const retryConnection = useCallback(() => {
        console.log('Manual retry connection');
        
        // Clear any existing timeout
        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current);
            timeoutRef.current = null;
        }
        
        // Reset state and restart connection with new key to force remount
        setStreamReady(false);
        setLoadingText(StreamConfig.source === "local" ? "Retrying connection to local stream..." : "Retrying connection to stream...");
        setAppStreamKey(prev => prev + 1);
        
        // Set a new timeout
        timeoutRef.current = window.setTimeout(() => {
            setLoadingText("Connection timeout. Please check if the stream server is running.");
        }, 10000);
    }, []);

    // Setup timeout on mount
    useEffect(() => {
        timeoutRef.current = window.setTimeout(() => {
            if (!streamReady) {
                setLoadingText("Connection timeout. Please check if the stream server is running.");
            }
        }, 10000);

        // Cleanup on unmount
        return () => {
            if (timeoutRef.current) {
                clearTimeout(timeoutRef.current);
                timeoutRef.current = null;
            }
        };
    }, [streamReady]);

    return (
        <div
            style={{
                position: 'absolute',
                top: 0,
                left: 0,
                right: 0,
                bottom: 0,
                padding: 0,
                margin: 0
            }}
        >
            {/* Loading indicator */}
            {!streamReady && (
                <div style={{
                    position: 'absolute',
                    top: 0,
                    left: 0,
                    right: 0,
                    bottom: 0,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'center',
                    alignItems: 'center',
                    backgroundColor: '#1a1a1a',
                    color: '#ffffff',
                    zIndex: 1000
                }}>
                    <div style={{
                        width: '50px',
                        height: '50px',
                        border: '4px solid #333',
                        borderTop: '4px solid #76b900',
                        borderRadius: '50%',
                        animation: 'spin 1s linear infinite',
                        marginBottom: '20px'
                    }}></div>
                    <div style={{
                        fontSize: '18px',
                        fontWeight: '500',
                        textAlign: 'center',
                        marginBottom: '20px'
                    }}>
                        {loadingText}
                    </div>
                    {(loadingText.includes('timeout') || loadingText.includes('failed')) && (
                        <button 
                            onClick={retryConnection}
                            style={{
                                padding: '10px 20px',
                                backgroundColor: '#76b900',
                                color: 'white',
                                border: 'none',
                                borderRadius: '4px',
                                fontSize: '16px',
                                cursor: 'pointer',
                                fontWeight: '500'
                            }}
                        >
                            Retry Connection
                        </button>
                    )}
                    <style>{`
                        @keyframes spin {
                            0% { transform: rotate(0deg); }
                            100% { transform: rotate(360deg); }
                        }
                    `}</style>
                </div>
            )}

            <div id="streamonly-wrapper" style={{
                width: '100%',
                height: '100%',
                visibility: streamReady ? 'visible' : 'hidden'
            }}>
                <AppStream
                    key={appStreamKey}
                    sessionId={StreamConfig.source === "local" ? "" : props.sessionId}
                    backendUrl={StreamConfig.source === "local" ? "" : props.backendUrl}
                    signalingserver={StreamConfig.source === "local" ? StreamConfig.local.server : props.signalingserver}
                    signalingport={StreamConfig.source === "local" ? StreamConfig.local.signalingPort : props.signalingport}
                    mediaserver={StreamConfig.source === "local" ? StreamConfig.local.server : props.mediaserver}
                    mediaport={StreamConfig.source === "local" ? (StreamConfig.local.mediaPort || 0) : props.mediaport}
                    accessToken={props.accessToken}
                    onStarted={handleStreamStarted}
                    onFocus={handleAppStreamFocus}
                    onBlur={handleAppStreamBlur}
                    style={{
                        width: '100%',
                        height: '100%',
                        padding: 0,
                        margin: 0
                    }}
                    onLoggedIn={(userId) => console.log(`User logged in: ${userId}`)}
                    handleCustomEvent={handleCustomEvent}
                    onStreamFailed={handleStreamFailed}
                />
            </div>
        </div>
    );
};

export default StreamOnlyWindow;
