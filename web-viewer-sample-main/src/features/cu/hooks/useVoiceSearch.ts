import { useMemo } from 'react';
import {
    useGatewaySttRecorder,
    type GatewaySttRecorderErrorCode,
} from '../../../services/useGatewaySttRecorder';

export type VoiceSearchErrorCode = GatewaySttRecorderErrorCode;

export function useVoiceSearch(
    onTextUpdate: (text: string) => void,
    uiLanguage: string | undefined | null,
) {
    const recorder = useGatewaySttRecorder({
        context: 'search',
        uiLanguage,
        onTranscript: onTextUpdate,
    });

    return useMemo(() => ({
        ...recorder,
        isListening: recorder.isRecording,
    }), [recorder]);
}
