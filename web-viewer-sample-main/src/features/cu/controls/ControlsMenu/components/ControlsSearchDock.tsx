import React, { RefObject } from 'react';
import { useTranslation } from 'react-i18next';
import { flushSync } from 'react-dom';
import { MainViewSearchIcon } from '../../main-icons/MainViewIcons';
import { MicButton } from '../../../../../components/mic/MicButton';
import {
    useVoiceSearch,
    type VoiceSearchErrorCode,
} from '../../../hooks/useVoiceSearch';

type VoiceSearchControls = ReturnType<typeof useVoiceSearch>;

type ControlsVoiceSearchErrorKey =
    | 'controls.voiceSearchServiceUnavailable'
    | 'controls.voiceSearchPermissionDenied'
    | 'controls.voiceSearchNoSpeech'
    | 'controls.voiceSearchBusy'
    | 'controls.voiceSearchRecordingUnsupported'
    | 'controls.voiceSearchFailed';

function controlsVoiceSearchErrorKeyForCode(code: VoiceSearchErrorCode): ControlsVoiceSearchErrorKey {
    switch (code) {
        case 'service_unavailable':
            return 'controls.voiceSearchServiceUnavailable';
        case 'permission_denied':
            return 'controls.voiceSearchPermissionDenied';
        case 'no_speech':
            return 'controls.voiceSearchNoSpeech';
        case 'busy':
            return 'controls.voiceSearchBusy';
        case 'recording_unsupported':
            return 'controls.voiceSearchRecordingUnsupported';
        case 'failed':
        default:
            return 'controls.voiceSearchFailed';
    }
}

interface ControlsSearchDockProps {
    searchInputRef: RefObject<HTMLInputElement>;
    searchText: string;
    isSearchOverlayOpen: boolean;
    /** True while Find my seat / toilet / quiet is in front — keep iOS from holding the search keyboard. */
    searchChildForeground?: boolean;
    voiceSearch: VoiceSearchControls;
    onSearchTextChange: (value: string) => void;
    onOpenSearchOverlay: () => void;
    onSubmitSearch: () => void;
}

const ControlsSearchDock: React.FC<ControlsSearchDockProps> = ({
    searchInputRef,
    searchText,
    isSearchOverlayOpen,
    searchChildForeground = false,
    voiceSearch,
    onSearchTextChange,
    onOpenSearchOverlay,
    onSubmitSearch,
}) => {
    const { t } = useTranslation();
    const dockSearchHasText = searchText.trim().length > 0;
    const voiceSearchRecording = voiceSearch.isListening;
    const voiceSearchTranscribing = voiceSearch.isTranscribing;
    const voiceSearchDisabled = voiceSearchTranscribing;
    const voiceSearchActive = voiceSearch.isStarting || voiceSearchRecording;
    const voiceSearchStatusActive = voiceSearchActive || voiceSearchTranscribing;
    const voiceSearchStatusText = voiceSearch.errorCode
        ? t(controlsVoiceSearchErrorKeyForCode(voiceSearch.errorCode))
        : voiceSearchTranscribing
            ? t('controls.voiceSearchTranscribing')
            : voiceSearch.isStarting
                ? t('controls.voiceSearchStarting')
                : voiceSearchRecording
                    ? t('common.recording')
                    : '';
    const voiceSearchButtonLabel = voiceSearchTranscribing
        ? t('controls.voiceSearchTranscribing')
        : voiceSearch.isStarting
            ? t('controls.voiceSearchStarting')
            : voiceSearchRecording
                ? t('controls.voiceSearchListening')
                : t('controls.voiceSearchHold');

    const handleDockSearchInputFocus = () => {
        if (isSearchOverlayOpen) return;
        flushSync(() => onOpenSearchOverlay());
        const el = searchInputRef.current;
        // Only re-focus if flushSync stole it — a second focus() on iOS re-shows
        // the keyboard and Find my seat then flashes closed with it.
        if (el && document.activeElement !== el) {
            el.focus({ preventScroll: true });
        }
    };

    const handleDockSendClick = (e: React.MouseEvent) => {
        e.stopPropagation();
        onSubmitSearch();
    };

    return (
        <div
            className="cu-controls-menu-search-dock"
            onClick={(e) => e.stopPropagation()}
        >
            <div className="cu-controls-menu-search-shell">
                <div className="cu-controls-menu-search-inner cu-controls-menu-search-inner--collapsed">
                    <form
                        className="cu-controls-menu-search-field-row"
                        role="search"
                        onClick={(e) => e.stopPropagation()}
                        onSubmit={(e) => {
                            e.preventDefault();
                            if (searchText.trim()) onSubmitSearch();
                        }}
                    >
                        <MainViewSearchIcon
                            className="cu-controls-menu-search-edge-icon"
                            aria-hidden
                        />
                        <input
                            ref={searchInputRef}
                            id="cu-controls-search-filter-input"
                            name="cu-controls-search"
                            type="search"
                            className="cu-controls-menu-search-filter-input"
                            placeholder={t('controls.searchPlaceholder')}
                            aria-label={t('controls.searchPlaceholder')}
                            autoComplete="search"
                            autoCorrect="off"
                            autoCapitalize="none"
                            spellCheck={false}
                            value={searchText}
                            readOnly={searchChildForeground}
                            onChange={(e) => onSearchTextChange(e.target.value)}
                            onFocus={handleDockSearchInputFocus}
                            onClick={(e) => e.stopPropagation()}
                            onKeyDown={(e) => {
                                if (e.key === 'Enter') {
                                    e.preventDefault();
                                    if (searchText.trim()) onSubmitSearch();
                                }
                            }}
                        />
                    </form>
                    {voiceSearchStatusText && !voiceSearch.errorCode && voiceSearchStatusActive ? (
                        <div
                            className={`cu-controls-menu-search-voice-status cu-controls-menu-search-voice-status--active cu-controls-menu-search-voice-status--inline${
                                voiceSearchTranscribing ? ' cu-controls-menu-search-voice-status--processing' : ''
                            }`}
                            role="status"
                            aria-live="polite"
                        >
                            {voiceSearchStatusText}
                        </div>
                    ) : null}
                </div>
                {dockSearchHasText && !voiceSearch.isActive ? (
                    <button
                        type="button"
                        className="cu-controls-menu-search-edge-btn cu-controls-menu-search-send-btn"
                        title={t('common.send')}
                        aria-label={t('controls.sendSearch')}
                        onMouseDown={(e) => {
                            e.preventDefault();
                        }}
                        onClick={handleDockSendClick}
                    >
                        <svg
                            className="cu-controls-menu-search-send-icon"
                            viewBox="0 0 23 23"
                            fill="none"
                            xmlns="http://www.w3.org/2000/svg"
                            aria-hidden
                        >
                            <path
                                d="M21.563 11.4905C21.5636 11.7466 21.4958 11.9983 21.3666 12.2194C21.2374 12.4406 21.0515 12.6232 20.828 12.7483L5.74112 21.3744C5.52462 21.4972 5.2802 21.5621 5.03134 21.5631C4.80204 21.5619 4.57637 21.5058 4.37316 21.3996C4.16994 21.2934 3.99509 21.1401 3.86319 20.9525C3.73128 20.765 3.64616 20.5486 3.61493 20.3214C3.5837 20.0942 3.60726 19.8629 3.68365 19.6467L6.10949 12.4635C6.1332 12.3933 6.17804 12.3321 6.23787 12.2884C6.29771 12.2446 6.3696 12.2204 6.44371 12.2191H12.9378C13.0363 12.2194 13.1338 12.1993 13.2243 12.1603C13.3148 12.1212 13.3962 12.0639 13.4636 11.9921C13.531 11.9202 13.5829 11.8352 13.6161 11.7425C13.6493 11.6497 13.6631 11.5511 13.6565 11.4528C13.6402 11.2679 13.5547 11.0961 13.4171 10.9716C13.2795 10.8472 13.0999 10.7793 12.9144 10.7816H6.44551C6.37032 10.7816 6.29703 10.758 6.23594 10.7142C6.17485 10.6704 6.12906 10.6085 6.105 10.5372L3.67916 3.35495C3.5826 3.07966 3.5721 2.7815 3.64903 2.5001C3.72596 2.21869 3.88669 1.96735 4.10987 1.77946C4.33305 1.59158 4.60812 1.47604 4.89852 1.44821C5.18892 1.42037 5.48092 1.48156 5.73573 1.62363L20.8298 10.2389C21.052 10.3638 21.237 10.5455 21.3658 10.7655C21.4946 10.9854 21.5627 11.2356 21.563 11.4905Z"
                                fill="currentColor"
                            />
                        </svg>
                    </button>
                ) : (
                    <MicButton
                        className="cu-controls-menu-search-mic"
                        title={voiceSearchButtonLabel}
                        aria-label={voiceSearchButtonLabel}
                        pressed={voiceSearchActive}
                        activeIcon={voiceSearchActive ? 'stop' : undefined}
                        disabled={voiceSearchDisabled}
                        onMouseDown={(e) => {
                            e.preventDefault();
                        }}
                        onClick={(e) => {
                            e.preventDefault();
                            e.stopPropagation();
                            if (voiceSearchDisabled) return;
                            if (!isSearchOverlayOpen) {
                                flushSync(() => onOpenSearchOverlay());
                            }
                            voiceSearch.toggle();
                        }}
                    />
                )}
                {voiceSearchStatusText && (voiceSearch.errorCode || !voiceSearchStatusActive) ? (
                    <div
                        className={`cu-controls-menu-search-voice-status${
                            voiceSearch.errorCode ? ' cu-controls-menu-search-voice-status--error' : ''
                        }${
                            !voiceSearch.errorCode && voiceSearchStatusActive
                                ? ' cu-controls-menu-search-voice-status--active'
                                : ''
                        }${
                            voiceSearchTranscribing ? ' cu-controls-menu-search-voice-status--processing' : ''
                        }`}
                        role={voiceSearch.errorCode ? 'alert' : 'status'}
                        aria-live="polite"
                    >
                        {voiceSearchStatusText}
                    </div>
                ) : null}
            </div>
        </div>
    );
};

export default ControlsSearchDock;
