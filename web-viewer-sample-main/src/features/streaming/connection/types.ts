export interface AppProps {
    sessionId: string;
    backendUrl: string;
    signalingserver: string;
    signalingport: number;
    mediaserver: string;
    mediaport: number;
    accessToken: string;
    userId?: string;
    onStreamFailed: () => void;
    isViewer?: boolean;
}
