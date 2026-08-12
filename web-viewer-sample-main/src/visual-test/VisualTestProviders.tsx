import React, { useRef } from 'react';
import { AppModeProvider } from '../context/AppModeContext';
import {
    StreamContext,
    EnvironmentProvider,
    NavigationProvider,
    ControlProvider,
    ChatProvider,
    AppUIProvider,
    CuUiPrefsProvider,
    SpatialSoundProvider,
    Video360Provider,
    VideoBookSettingsProvider,
    type StreamContextType,
} from '../features/streaming/contexts';
import { NavTourProvider } from '../features/cu/overlays/onboarding/navTour/NavTourContext';
import { BookmarkSaveProvider } from '../features/cu/bookmarks/BookmarkSaveContext';

const noop = () => {};

function createMockStreamValue(): StreamContextType {
    const sceneLoadingRef = { current: false };
    return {
        streamReady: true,
        loadingText: 'Visual test harness',
        setLoadingText: noop,
        appStreamKey: 0,
        sceneLoading: false,
        sceneLoadingRef,
        loadingPhase: { phase: 'ready', message: 'Ready' },
        setSceneLoading: noop,
        handleStreamStarted: noop,
        handleStreamFailed: noop,
        retryConnection: noop,
        handleRerequestSceneStatus: noop,
        handleSceneSwitch: noop,
        processSceneEvent: () => false,
    };
}

const VisualTestProviders: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const mockStreamRef = useRef<StreamContextType>(createMockStreamValue());

    return (
        <AppModeProvider>
            <StreamContext.Provider value={mockStreamRef.current}>
                <EnvironmentProvider>
                    <NavigationProvider>
                        <ControlProvider>
                            <SpatialSoundProvider>
                                <Video360Provider>
                                    <VideoBookSettingsProvider>
                                        <ChatProvider>
                                            <CuUiPrefsProvider>
                                                <AppUIProvider isViewer={false}>
                                                    <NavTourProvider>
                                                        <BookmarkSaveProvider>{children}</BookmarkSaveProvider>
                                                    </NavTourProvider>
                                                </AppUIProvider>
                                            </CuUiPrefsProvider>
                                        </ChatProvider>
                                    </VideoBookSettingsProvider>
                                </Video360Provider>
                            </SpatialSoundProvider>
                        </ControlProvider>
                    </NavigationProvider>
                </EnvironmentProvider>
            </StreamContext.Provider>
        </AppModeProvider>
    );
};

export default VisualTestProviders;
