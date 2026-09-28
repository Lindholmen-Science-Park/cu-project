import React, { useId, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import CuCameraHeightSlider from '../../../cu/controls/CuCameraHeightSlider';
import CuTimeOfDaySlider from '../../../cu/controls/CuTimeOfDaySlider';
import EventDropdown from '../../../cu/controls/EventDropdown';
import LanguageDropdown from '../../../cu/controls/LanguageDropdown';
import '../../../cu/controls/PeoplePanel.css';
import SettingsTextSizeSlider from '../../../cu/controls/SettingsPanel/components/SettingsTextSizeSlider';
import SettingsVolumeSlider from '../../../cu/controls/SettingsPanel/components/SettingsVolumeSlider';
import '../../../cu/controls/SettingsPanel/styles/sliders.css';
import {
    applyCuLanguageChange,
    settingsLanguageIdForAiLang,
    settingsLanguageIdForI18nCode,
} from '../../../../services/applyCuLanguageChange';
import {
    displayedCameraHeightM,
    eyeHeightMForDisplayedCamera,
    snapTimeOfDayMinutes,
} from '../../../../services/aiChatAppContext';
import {
    actionSetting,
    currentSettingValue,
    findKind,
    seatFindPrefillFromPayload,
    isProposalTargetValid,
    proposalLabels,
    settingValuesEqual,
    type AiChatActionEntry,
    type AiChatSetting,
    type AiChatSettingSnapshot,
} from '../../../../services/aiChatActions';
import { aiLanguageFor } from '../../../../services/aiLanguage';
import { useShowDisabledCmsEvents } from '../../../../services/devPrefs/showDisabledCmsEvents';
import { writeCmsEventSelectionPreference } from '../../../../services/userPrefs/userPrefsStorage';
import { useAppUI, useChat, useControl, useCuUiPrefs, useEnvironment } from '../../contexts';
import { sendMessage } from '../../messaging';
import { findCmsEventById, getSelectableCmsEvents } from '../../utils/cmsEventCatalog';
import { resolveCmsLocalizedString } from '../../utils/cmsLocalizedString';
import { beginViewTransition } from '../../viewTransition';
import './AiChatActionBlock.css';

interface AiChatActionBlockProps {
    messageIndex: number;
    entries: AiChatActionEntry[];
    superseded: ReadonlySet<string>;
    labelId: string;
}

const AiChatActionBlock: React.FC<AiChatActionBlockProps> = ({
    messageIndex,
    entries,
    superseded,
    labelId,
}) => {
    const { t, i18n } = useTranslation();
    const chat = useChat();
    const ctrl = useControl();
    const env = useEnvironment();
    const prefs = useCuUiPrefs();
    const appUI = useAppUI();
    const config = ctrl.avatarChatConfig;
    const [showDisabledCmsEvents] = useShowDisabledCmsEvents();

    const eventIds = useMemo(
        () => new Set(getSelectableCmsEvents(ctrl.cmsEvents).map((event) => event.id)),
        [ctrl.cmsEvents],
    );

    const snapshot: AiChatSettingSnapshot = {
        envVolume: prefs.prefs.envVolume,
        textSizePct: prefs.prefs.textSizePct,
        cameraHeight: displayedCameraHeightM(env.cameraHeight),
        timeOfDayMinutes: snapTimeOfDayMinutes(env.timeOfDayMinutes),
        peopleVisible: ctrl.peopleVisible,
        appLanguage: aiLanguageFor(i18n.language),
        selectedEventId: ctrl.selectedCmsEventId,
    };

    const markApplied = (index: number) => {
        if (!config) return;
        const next = entries.map((entry, entryIndex) => (
            entryIndex === index ? { ...entry, status: 'applied' as const } : entry
        ));
        chat.conversation.updateMessage(config.avatarId, messageIndex, { chatActions: next });
    };

    const applySetting = (setting: AiChatSetting, to: unknown): boolean => {
        if (!isProposalTargetValid(setting, to, eventIds)) return false;
        if (setting === 'envVolume') {
            prefs.setEnvVolume(Number(to));
            return true;
        }
        if (setting === 'textSizePct') {
            prefs.setTextSizePct(Number(to));
            return true;
        }
        if (setting === 'timeOfDayMinutes') {
            env.applyTimeOfDay(Number(to));
            return true;
        }
        if (setting === 'cameraHeight') {
            const eye = eyeHeightMForDisplayedCamera(Number(to));
            if (eye == null) return false;
            env.handleCameraHeightChange(eye);
            return true;
        }
        if (setting === 'peopleVisible') {
            ctrl.applyPeopleVisible(to === true);
            return true;
        }
        if (setting === 'app_language') {
            const id = settingsLanguageIdForAiLang(String(to));
            if (!id) return false;
            applyCuLanguageChange(id, i18n, { confirm: true });
            return true;
        }
        if (setting !== 'selected_event_id') return false;
        const eventId = String(to);
        writeCmsEventSelectionPreference(eventId, ctrl.cmsEvents, {
            persist: !showDisabledCmsEvents,
        });
        beginViewTransition({
            message: t('streaming.changingEvent'),
            onFadeOutComplete: () => {
                try {
                    sendMessage('cmsEventSelect', { cmsEventId: eventId });
                } catch {
                    /* stream not ready */
                }
            },
        });
        return true;
    };

    const eventLabelFor = (id: unknown): string => {
        const event = findCmsEventById(ctrl.cmsEvents, String(id || ''));
        if (!event) return '';
        return resolveCmsLocalizedString(event.name, i18n.language) || event.id;
    };

    const openFind = (kind: 'seat' | 'toilet' | 'quietArea', payload: Record<string, unknown>) => {
        if (kind === 'seat') {
            const prefill = seatFindPrefillFromPayload(payload);
            if (prefill) appUI.requestSeatFindPrefill(prefill);
            appUI.handleSearchChipNavigate('seat');
        } else if (kind === 'toilet') appUI.handleSearchChipNavigate('restroom');
        else appUI.handleSearchChipNavigate('quiet');
        chat.handleChatClose();
    };

    return (
        <div role="group" aria-labelledby={labelId} className="avatar-chat-actions avatar-chat-actions--in-bubble">
            {entries.map((entry, index) => {
                if (entry.action === 'propose_find') {
                    const kind = findKind(entry);
                    if (!kind) return null;
                    const label = kind === 'seat'
                        ? t('search.findSeat')
                        : kind === 'toilet'
                            ? t('search.findToilet')
                            : t('search.findQuietArea');
                    return (
                        <button
                            key={`find-${kind}-${index}`}
                            type="button"
                            className="avatar-chat-lang-confirm-btn avatar-chat-setting-btn"
                            onClick={() => openFind(kind, entry.payload)}
                        >
                            <span className="avatar-chat-lang-confirm-btn__label">{label}</span>
                        </button>
                    );
                }

                const setting = actionSetting(entry);
                if (!setting) return null;
                if (entry.action === 'show_setting_control') {
                    if (superseded.has(setting)) return null;
                    return (
                        <div key={`control-${setting}-${index}`} className="avatar-chat-setting-control">
                            <SettingControl setting={setting} />
                        </div>
                    );
                }

                const applied = entry.status === 'applied';
                const live = currentSettingValue(setting, snapshot);
                const fromMatches = 'from' in entry.payload
                    && settingValuesEqual(setting, entry.payload.from, live);
                const targetOk = isProposalTargetValid(setting, entry.payload.to, eventIds);
                const stale = !applied && (superseded.has(setting) || !fromMatches || !targetOk);
                const labels = proposalLabels(t, setting, entry.payload.to, eventLabelFor(entry.payload.to));
                if (!labels) return null;
                return (
                    <button
                        key={`set-${setting}-${index}`}
                        type="button"
                        className={`avatar-chat-lang-confirm-btn avatar-chat-setting-btn${
                            applied ? ' avatar-chat-lang-confirm-btn--chosen' : ''
                        }`}
                        aria-describedby={labelId}
                        aria-pressed={applied}
                        disabled={applied || stale}
                        onClick={() => {
                            if (applied || stale) return;
                            if (!applySetting(setting, entry.payload.to)) return;
                            markApplied(index);
                        }}
                    >
                        <span className="avatar-chat-lang-confirm-btn__label">
                            {applied ? labels.receipt : labels.button}
                        </span>
                    </button>
                );
            })}
        </div>
    );
};

function SettingControl({ setting }: { setting: AiChatSetting }) {
    const { t, i18n } = useTranslation();
    const ctrl = useControl();
    const prefs = useCuUiPrefs();
    const crowdLabelId = useId();
    if (setting === 'timeOfDayMinutes') return <CuTimeOfDaySlider variant="quick" />;
    if (setting === 'cameraHeight') return <CuCameraHeightSlider variant="quick" />;
    if (setting === 'selected_event_id') return <EventDropdown />;
    if (setting === 'envVolume') {
        return (
            <SettingsVolumeSlider
                value={prefs.prefs.envVolume}
                disabled={!prefs.prefs.environmentSoundEnabled}
                onChange={prefs.setEnvVolume}
            />
        );
    }
    if (setting === 'textSizePct') {
        return (
            <SettingsTextSizeSlider
                value={prefs.prefs.textSizePct}
                onChange={prefs.setTextSizePct}
            />
        );
    }
    if (setting === 'app_language') {
        const currentId = settingsLanguageIdForI18nCode(i18n.language);
        return (
            <LanguageDropdown
                variant="chat"
                value={currentId}
                onChange={(id) => {
                    if (id === currentId) return;
                    applyCuLanguageChange(id, i18n, { confirm: true });
                }}
            />
        );
    }
    return (
        <div className="cu-display-crowd-box" role="group" aria-labelledby={crowdLabelId}>
            <span className="cu-weather-sublabel cu-display-crowd-heading" id={crowdLabelId}>
                {t('settings.displayCrowd')}
            </span>
            <div className="cu-display-crowd-toggle-wrap">
                <span className="cu-display-crowd-state" aria-hidden>
                    {ctrl.peopleVisible ? t('common.on') : t('common.off')}
                </span>
                <button
                    type="button"
                    className={`cu-display-crowd-switch avatar-chat-crowd-switch${
                        ctrl.peopleVisible ? ' cu-display-crowd-switch--on' : ''
                    }`}
                    role="switch"
                    aria-checked={ctrl.peopleVisible}
                    aria-labelledby={crowdLabelId}
                    onClick={() => ctrl.applyPeopleVisible(!ctrl.peopleVisible)}
                >
                    <span className="cu-display-crowd-thumb" />
                </button>
            </div>
        </div>
    );
}

export default AiChatActionBlock;
