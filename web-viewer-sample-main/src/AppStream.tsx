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
import React, { useState, useEffect, useRef } from 'react';
import { AppStreamer, StreamEvent, StreamProps, DirectConfig, GFNConfig, StreamType } from '@nvidia/omniverse-webrtc-streaming-library';
import StreamConfig from '../stream.config.json';
// REMOVED: import MovementControls from './MovementControls';  // No longer needed - AppStreamer handles input automatically
import InteractionButtons from './InteractionButtons';
import ChatWidget from './ChatWidget';


interface AppStreamProps {
    sessionId: string
    backendUrl: string
    signalingserver: string
    signalingport: number
    mediaserver: string
    mediaport: number
    accessToken: string
    style?: React.CSSProperties;
    onStarted: () => void;
    onStreamFailed: () => void;
    onLoggedIn: (userId: string) => void;
    handleCustomEvent: (event: any) => void;
}

const AppStream: React.FC<AppStreamProps> = ({
    sessionId,
    backendUrl,
    signalingserver,
    signalingport,
    mediaserver,
    mediaport,
    accessToken,
    style = {},
    onStarted,
    onStreamFailed,
    onLoggedIn,
    handleCustomEvent
}) => {
    const [streamReady, setStreamReady] = useState(false);
    const connectionIdRef = useRef<string>(`conn_${Date.now()}_${Math.random()}`);

    useEffect(() => {
        // Generate a new unique connection ID for this attempt
        const currentConnectionId = `conn_${Date.now()}_${Math.random()}`;
        connectionIdRef.current = currentConnectionId;
        
        // Reset stream ready state when connection parameters change
        setStreamReady(false);
        
        // Terminate any existing connection first
        AppStreamer.terminate();
        
        // Wait a bit for termination to complete with exponential backoff
        const connectWithDelay = async (retryCount = 0) => {
            const delay = Math.min(1000 * Math.pow(2, retryCount), 5000); // Exponential backoff, max 5s
            await new Promise(resolve => setTimeout(resolve, delay));
            
            // Check if this is still the current connection attempt
            if (connectionIdRef.current !== currentConnectionId) {
                return;
            }
            
            // Always attempt connection on effect run
            let streamProps: StreamProps;
            let streamConfig: DirectConfig | GFNConfig;
            let streamSource: StreamType.DIRECT | StreamType.GFN;

            if (StreamConfig.source === 'gfn') {
                    streamSource = StreamType.GFN;
                    streamConfig = {
                        //@ts-ignore
                        GFN             : GFN,
                        catalogClientId : StreamConfig.gfn.catalogClientId,
                        clientId        : StreamConfig.gfn.clientId,
                        cmsId           : StreamConfig.gfn.cmsId,
                        onUpdate        : (message: StreamEvent) => onUpdate(message),
                        onStart         : (message: StreamEvent) => onStart(message),
                        onCustomEvent   : (message: any) => onCustomEvent(message)
                    }
            }

            else if (StreamConfig.source === 'local') {
                streamSource = StreamType.DIRECT;
                streamConfig = {
                    videoElementId: 'remote-video',
                    audioElementId: 'remote-audio',
                    authenticate: true,
                    maxReconnects: 3, // Increased for better reliability in game-like environment
                    signalingServer: StreamConfig.local.server,
                    signalingPort: StreamConfig.local.signalingPort,
                    mediaServer: StreamConfig.local.server,
                    ...(StreamConfig.local.mediaPort != null && { mediaPort: StreamConfig.local.mediaPort }),
                    nativeTouchEvents: true,
                    width: 1920,
                    height: 1080,
                    fps: 60,
                    // Input capture handled via click handler (pointer/keyboard lock)
                    onUpdate: (message: StreamEvent) => onUpdate(message),
                    onStart: (message: StreamEvent) => onStart(message),
                    onCustomEvent: (message: any) => onCustomEvent(message),
                    onStop: (message: StreamEvent) => { 
                        // Only log important stop events
                        if ((message as any).type === 'error' || (message as any).action === 'stop') {
                            console.log('Stream stopped:', message);
                        }
                    },
                    onTerminate: (message: StreamEvent) => { 
                        // Only log important terminate events
                        if ((message as any).type === 'error' || (message as any).action === 'terminate') {
                            console.log('Stream terminated:', message);
                        }
                    }
                };
            }
                
            else if (StreamConfig.source === 'stream') {
                streamSource =  StreamType.DIRECT;
                streamConfig = {
                    signalingServer: signalingserver,
                    signalingPort: signalingport,
                    mediaServer: mediaserver,
                    mediaPort: mediaport,
                    backendUrl: backendUrl,
                    sessionId: sessionId,
                    autoLaunch: true,
                    cursor: 'free',
                    mic: false,
                    videoElementId: 'remote-video',
                    audioElementId: 'remote-audio',
                    authenticate: false,
                    maxReconnects: 3, // Increased for better reliability in game-like environment
                    nativeTouchEvents: true,
                    width: 1920,
                    height: 1080,
                    fps: 60, // Increased FPS for better game-like experience
                    // Input capture handled via click handler (pointer/keyboard lock)
                    onUpdate: (message: StreamEvent) => onUpdate(message),
                    onStart: (message: StreamEvent) => onStart(message),
                    onCustomEvent: (message: any) => onCustomEvent(message),
                    onStop: (message: StreamEvent) => { 
                        // Only log important stop events
                        if ((message as any).type === 'error' || (message as any).action === 'stop') {
                            console.log('Stream stopped:', message);
                        }
                    },
                    onTerminate: (message: StreamEvent) => { 
                        // Only log important terminate events
                        if ((message as any).type === 'error' || (message as any).action === 'terminate') {
                            console.log('Stream terminated:', message);
                        }
                    },
                };
            }
                
            else {
                console.error(`Unknown stream source: ${StreamConfig.source}`);
                return;
            }

            try {
                streamProps = {streamConfig, streamSource}
                AppStreamer.connect(streamProps)
                .then((result: StreamEvent) => {
                    // Only process if this is still the current connection
                    if (connectionIdRef.current === currentConnectionId) {
                        console.info('Connection successful:', result);
                    }
                })
                .catch((error: StreamEvent) => {
                    // Only process if this is still the current connection
                    if (connectionIdRef.current === currentConnectionId) {
                        console.error('Connection failed:', error);
                    }
                });
            }
            catch (error) {
                console.error('Connection setup error:', error);
            }
        };
        
        // Start the delayed connection
        connectWithDelay();

        // Cleanup function to disconnect when component unmounts or dependencies change
        return () => {
            // Mark this connection as cancelled
            if (connectionIdRef.current === currentConnectionId) {
                connectionIdRef.current = `cancelled_${currentConnectionId}`;
            }
            AppStreamer.terminate();
        };
    }, [sessionId, backendUrl, signalingserver, signalingport, mediaserver, mediaport, accessToken]);

    useEffect(() => {
        if (!streamReady) return;
        // GFN player extras
        const gfnPlayer = document.getElementById("gfn-stream-player-video") as HTMLVideoElement | null;
        if (gfnPlayer) {
            gfnPlayer.tabIndex = -1;
            gfnPlayer.playsInline = true;
            gfnPlayer.muted = true;
            gfnPlayer.play().catch(() => {});
        }
        // Ensure the direct video element can receive focus for keyboard events
        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (video) {
            try { (video as any).tabIndex = 0; } catch {}
            try { video.focus(); } catch {}
        }
    }, [streamReady]);

    // No pointer/keyboard lock; inputs remain free for desktop/mobile

    const onStart = (message: any) => {
        if (message.action === 'start' && message.status === 'success' && !streamReady) {
            console.info('streamReady - AppStreamer will handle input automatically');
            setStreamReady(true);
            // Make AppStreamer globally available for camera switching
            (window as any).AppStreamer = AppStreamer;
            onStarted();
        }

        if (message.status === "error" && StreamConfig.source === "stream")
        {
            console.log(message.info);
            alert(message.info);
            onStreamFailed();
            return;
        }
    }

    const onUpdate = (message: any) => {
        try {
            if (message.action === 'authUser' && message.status === 'success') {
                onLoggedIn(message.info);
            }
        } catch (error) {
            console.error(message);
        }
    }

    const onCustomEvent = (message: any) => {
        try {
            console.log('onCustomEvent received:', message);
        } catch {}
        // Handle only non-input events (weather, interactions, etc.)
        // Movement is handled automatically by AppStreamer → WebRTC → carb.input
        try {
            handleCustomEvent(message);
        } catch {}
        
        // Handle pickResult messages (click coordinates)
        try {
            let parsedMessage = message;
            // Try to unwrap nested message structures
            if (message && typeof (message as any).data === 'string') {
                try {
                    parsedMessage = JSON.parse((message as any).data);
                } catch {}
            } else if (message && message.event_type === 'customEvent' && typeof (message as any).payload?.data === 'string') {
                try {
                    parsedMessage = JSON.parse((message as any).payload.data);
                } catch {}
            }
            
            if (parsedMessage?.event_type === 'pickResult' && parsedMessage?.payload?.world) {
                const { x, y, z } = parsedMessage.payload.world;
                console.log(`📍 Click coordinates: (${x.toFixed(3)}, ${y.toFixed(3)}, ${z.toFixed(3)})`);
            }
        } catch {}
        
        // Also dispatch a custom event for InteractionButtons to listen to
        let detail = message;
        try {
            // If the stream library passed a raw envelope with a data string, parse it
            if (message && typeof (message as any).data === 'string') {
                try {
                    const inner = JSON.parse((message as any).data);
                    if (inner && (inner.event_type || inner.payload)) {
                        detail = inner;
                    }
                } catch {}
            } else if (message && message.event_type === 'customEvent' && typeof (message as any).payload?.data === 'string') {
                // Some builds wrap under payload.data
                try {
                    const inner2 = JSON.parse((message as any).payload.data);
                    if (inner2 && (inner2.event_type || inner2.payload)) {
                        detail = inner2;
                    }
                } catch {}
            }
        } catch {}
        const customEvent = new CustomEvent('playerInteraction', { detail });
        window.dispatchEvent(customEvent);
    }

    // Send custom messages (weather, interactions) via WebRTC data channel
    const sendCustomMessage = (eventType: string, payload: any) => {
        try {
            const message = {
                event_type: eventType,
                payload: payload
            };
            AppStreamer.sendMessage(JSON.stringify(message));
        } catch (error) {
            console.warn('Failed to send custom message:', error);
        }
    };

    // Make sendCustomMessage available globally for other components
    useEffect(() => {
        if (streamReady) {
            (window as any).sendCustomMessage = sendCustomMessage;
        }
    }, [streamReady]);

    // Add click handler for coordinate picking
    useEffect(() => {
        if (!streamReady) return;

        const video = document.getElementById('remote-video') as HTMLVideoElement | null;
        if (!video) return;

        const handleClick = (evt: MouseEvent) => {
            // Only handle left clicks
            if (evt.button !== 0) return;

            const rect = video.getBoundingClientRect();
            const videoW = (video as HTMLVideoElement).videoWidth || 1920;
            const videoH = (video as HTMLVideoElement).videoHeight || 1080;
            const elementAspect = rect.width / rect.height;
            const videoAspect = videoW / videoH;

            let contentLeft = rect.left;
            let contentTop = rect.top;
            let contentWidth = rect.width;
            let contentHeight = rect.height;

            // With objectFit: 'contain', the video is letterboxed to fit
            if (elementAspect > videoAspect) {
                // Bars left/right
                contentWidth = rect.height * videoAspect;
                contentLeft = rect.left + (rect.width - contentWidth) / 2;
            } else if (elementAspect < videoAspect) {
                // Bars top/bottom
                contentHeight = rect.width / videoAspect;
                contentTop = rect.top + (rect.height - contentHeight) / 2;
            }

            const xInContent = Math.min(Math.max(evt.clientX - contentLeft, 0), contentWidth);
            const yInContent = Math.min(Math.max(evt.clientY - contentTop, 0), contentHeight);

            // Convert pixels → NDC in [-1, +1]; note Y is flipped
            const ndcX = (xInContent / contentWidth) * 2 - 1;
            const ndcY = 1 - (yInContent / contentHeight) * 2;

            const message = {
                event_type: "pickRequest",
                payload: { ndcX, ndcY }
            };
            
            try {
                AppStreamer.sendMessage(JSON.stringify(message));
                console.log(`🖱️ Click sent: NDC (${ndcX.toFixed(3)}, ${ndcY.toFixed(3)})`);
            } catch (error) {
                console.warn('Failed to send pick request:', error);
            }
        };

        video.addEventListener('click', handleClick);

        return () => {
            video.removeEventListener('click', handleClick);
        };
    }, [streamReady]);


    const source = StreamConfig.source;

    if (source === 'gfn') {
        return (
            <div
                id="view"
                style={{
                    backgroundColor: streamReady ? 'white': '#dddddd',
                    display: 'flex', justifyContent: 'space-between',
                    height: "100%",
                    width: "100%",
                    ...style
                }}
            />
        );
    } else if (source === 'local' || source === 'stream') {
        return (
            <div
                key={'stream-canvas'}
                id={'main-div'}
                style={{
                    backgroundColor: streamReady ? 'white': '#dddddd',
                    visibility: streamReady ? 'visible' : 'hidden',
                    ...style
                }}
            >
                <video
                    key={'video-canvas'}
                    id={'remote-video'}
                    style={{
                        position: 'absolute',
                        left: 0,
                        top: 0,
                        width: '100%',
                        height: '100%',
                        objectFit: 'contain',
                        objectPosition: 'center'
                    }}
                    tabIndex={-1}
                    playsInline muted
                    autoPlay
                />
                <audio id="remote-audio" muted></audio>
                <h3 style={{ visibility: 'hidden' }} id="message-display">...</h3>
                
                {/* REMOVED: MovementControls - AppStreamer handles input automatically */}
                
                <InteractionButtons
                    isActive={streamReady}
                    onCustomEvent={handleCustomEvent}
                />
                <ChatWidget isActive={streamReady} />
            </div>
        );
    }

    return null;
};

// Static methods for backward compatibility
(AppStream as any).sendMessage = (message: any) => {
    AppStreamer.sendMessage(message);
};

(AppStream as any).stop = () => {
    AppStreamer.stop();
    (AppStreamer as any)._stream = null; // Accessing a private member
};

export default AppStream;
