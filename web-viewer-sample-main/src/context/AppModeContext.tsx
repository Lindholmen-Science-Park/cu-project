import React, {
    createContext,
    useContext,
    useState,
    useCallback,
    useEffect,
    type ReactNode,
} from 'react';

export type AppMode = 'dev' | 'cu';

const LEGACY_SHOW_DISABLED_CMS_EVENTS_KEY = 'goteverse.dev.showDisabledCmsEvents';

interface AppModeContextValue {
    mode: AppMode;
    setMode: (mode: AppMode) => void;
    /** Dev session only — resets on page reload; not persisted across launches. */
    showDisabledCmsEvents: boolean;
    setShowDisabledCmsEvents: (next: boolean) => void;
    /** Dev session only — Kit sim FPS HUD; resets on reload. */
    showKitFpsOverlay: boolean;
    setShowKitFpsOverlay: (next: boolean) => void;
}

const AppModeContext = createContext<AppModeContextValue>({
    mode: 'cu',
    setMode: () => {},
    showDisabledCmsEvents: false,
    setShowDisabledCmsEvents: () => {},
    showKitFpsOverlay: false,
    setShowKitFpsOverlay: () => {},
});

export const AppModeProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
    const [mode, setModeState] = useState<AppMode>('cu');
    const [showDisabledCmsEvents, setShowDisabledCmsEventsState] = useState(false);
    const [showKitFpsOverlay, setShowKitFpsOverlayState] = useState(false);

    useEffect(() => {
        if (typeof window === 'undefined') return;
        try {
            window.localStorage.removeItem(LEGACY_SHOW_DISABLED_CMS_EVENTS_KEY);
        } catch {
            /* ignore */
        }
    }, []);

    const setMode = useCallback((next: AppMode) => {
        setModeState(next);
    }, []);

    const setShowDisabledCmsEvents = useCallback((next: boolean) => {
        setShowDisabledCmsEventsState(next);
    }, []);

    const setShowKitFpsOverlay = useCallback((next: boolean) => {
        setShowKitFpsOverlayState(next);
    }, []);

    return (
        <AppModeContext.Provider
            value={{
                mode,
                setMode,
                showDisabledCmsEvents,
                setShowDisabledCmsEvents,
                showKitFpsOverlay,
                setShowKitFpsOverlay,
            }}
        >
            {children}
        </AppModeContext.Provider>
    );
};

export const useAppMode = () => {
    const {
        mode,
        setMode,
        showDisabledCmsEvents,
        setShowDisabledCmsEvents,
        showKitFpsOverlay,
        setShowKitFpsOverlay,
    } = useContext(AppModeContext);
    return {
        mode,
        setMode,
        showDisabledCmsEvents,
        setShowDisabledCmsEvents,
        showKitFpsOverlay,
        setShowKitFpsOverlay,
    };
};
