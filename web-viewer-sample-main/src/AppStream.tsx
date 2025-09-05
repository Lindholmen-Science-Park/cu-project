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
    onFocus: () => void;
    onBlur: () => void;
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
    handleCustomEvent,
    onFocus,
    onBlur
}) => {
    const [streamReady, setStreamReady] = useState(false);
    const requestedRef = useRef(false);

    useEffect(() => {
        // Reset stream ready state when connection parameters change
        setStreamReady(false);
        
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
                maxReconnects: 20,
                signalingServer: StreamConfig.local.server,
                signalingPort: StreamConfig.local.signalingPort,
                mediaServer: StreamConfig.local.server,
                ...(StreamConfig.local.mediaPort != null && { mediaPort: StreamConfig.local.mediaPort }),
                nativeTouchEvents: true,
                width: 1920,
                height: 1080,
                fps: 60,
                onUpdate: (message: StreamEvent) => onUpdate(message),
                onStart: (message: StreamEvent) => onStart(message),
                onCustomEvent: (message: any) => onCustomEvent(message),
                onStop: (message: StreamEvent) => { console.log(message) },
                onTerminate: (message: StreamEvent) => { console.log(message) }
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
                maxReconnects: 20,
                nativeTouchEvents: true,
                width: 1920,
                height: 1080,
                fps: 60,
                onUpdate: (message: StreamEvent) => onUpdate(message),
                onStart: (message: StreamEvent) => onStart(message),
                onCustomEvent: (message: any) => onCustomEvent(message),
                onStop: (message: StreamEvent) => { console.log(message) },
                onTerminate: (message: StreamEvent) => { console.log(message) },
            };
        }
            
        else {
            console.error(`Unknown stream source: ${StreamConfig.source}`);
            return
        }

        try {
            streamProps = {streamConfig, streamSource}
            AppStreamer.connect(streamProps)
            .then((result: StreamEvent) => {
                console.info(result);
            })
            .catch((error: StreamEvent) => {
                console.error(error);
            });
        }
        catch (error) {
            console.error(error);
        }

        // Cleanup function to disconnect when component unmounts or dependencies change
        return () => {
            console.log('Cleaning up stream connection...');
            AppStreamer.terminate();
        };
    }, [sessionId, backendUrl, signalingserver, signalingport, mediaserver, mediaport, accessToken]);

    useEffect(() => {
        if (streamReady) {
            const player = document.getElementById("gfn-stream-player-video") as HTMLVideoElement;
            if (player) {
                player.tabIndex = -1;
                player.playsInline = true;
                player.muted = true;
                player.play();
            }
        }
    }, [streamReady]);

    const onStart = (message: any) => {
        if (message.action === 'start' && message.status === 'success' && !streamReady) {
            console.info('streamReady');
            setStreamReady(true);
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
        handleCustomEvent(message);
    }

    const onStop = (message: any) => {
        console.info('Stream stopped', message);
    }

    const onTerminate = (message: any) => {
        console.info('Stream terminated', message);
    }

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
                        left: 0,
                        top: 0,
                        width: '100%',
                        height: '100%',
                    }}
                    tabIndex={-1}
                    playsInline muted
                    autoPlay
                />
                <audio id="remote-audio" muted></audio>
                <h3 style={{ visibility: 'hidden' }} id="message-display">...</h3>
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
