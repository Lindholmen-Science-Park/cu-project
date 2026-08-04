/// <reference types="vite/client" />

declare module '*.svg?raw' {
    const content: string;
    export default content;
}

/** HTML `inert` (React 18 @types omit it; supported in browsers + React DOM). */
import 'react';

declare module 'react' {
    interface HTMLAttributes<T> {
        inert?: boolean;
    }
}
