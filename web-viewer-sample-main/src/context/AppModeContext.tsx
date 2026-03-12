import React, { createContext, useContext, useState, type ReactNode } from 'react';

export type AppMode = 'dev' | 'cu';

interface AppModeContextValue {
    mode: AppMode;
}

const AppModeContext = createContext<AppModeContextValue>({ mode: 'cu' });

function resolveMode(): AppMode {
    const param = new URLSearchParams(window.location.search).get('mode');
    if (param === 'dev') return 'dev';
    return 'cu';
}

export const AppModeProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
    const [mode] = useState<AppMode>(resolveMode);

    return (
        <AppModeContext.Provider value={{ mode }}>
            {children}
        </AppModeContext.Provider>
    );
};

export const useAppMode = (): AppMode => useContext(AppModeContext).mode;
