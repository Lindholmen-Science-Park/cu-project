import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { SETTINGS_LANGUAGES } from '../../constants';
import ExportSettingsModal from '../ExportSettingsModal';
import { useModalAccessibility } from '../../../streaming/hooks/useModalAccessibility';
import { useSeatSheetForeground } from '../../../streaming/hooks/useSeatSheetForeground';
import { useCuUiPrefs } from '../../../streaming/contexts';
import SettingsHeader from './components/SettingsHeader';
import SettingsExportFooter from './components/SettingsExportFooter';
import GeneralSection from './sections/GeneralSection';
import World3dSection from './sections/World3dSection';
import { useSettingsAnchorScroll } from './hooks/useSettingsAnchorScroll';
import { useSettingsThemeSync } from './hooks/useSettingsThemeSync';
import { isVisualCaptureMode, visualCaptureParams } from '../../../../services/visualCapture';
import './styles/index.css';

interface SettingsPanelProps {
    onClose: () => void;
    onBackToMenu: () => void;
    onSwitchToDevMode: () => void;
}

const SettingsPanel: React.FC<SettingsPanelProps> = ({ onClose, onBackToMenu, onSwitchToDevMode }) => {
    const { t, i18n } = useTranslation();
    const uiPrefs = useCuUiPrefs();
    const [exportOpen, setExportOpen] = useState(
        () => isVisualCaptureMode() && visualCaptureParams.view === 'export-share',
    );

    const {
        settingsLightMode,
        settingsLanguageId,
        prefs,
        setThemeLightMode,
        setLanguage,
        setTextSizePct,
        setFullScreenNarration,
        setNarrateByDefault,
        setEnvironmentSoundEnabled,
        setSoundEffectsEnabled,
        setEnvVolume,
    } = uiPrefs;

    const dialogRef = useRef<HTMLDivElement>(null);
    const seatSheetForeground = useSeatSheetForeground();
    const settingsBackgroundInert = seatSheetForeground || exportOpen;
    useModalAccessibility(dialogRef, { enabled: !settingsBackgroundInert });

    const {
        activeAnchor,
        scrollRef,
        generalSectionRef,
        world3dSectionRef,
        generalPillRef,
        world3dPillRef,
        scrollToAnchor,
        onSettingsAnchorNavKeyDown,
    } = useSettingsAnchorScroll();

    useSettingsThemeSync(settingsLightMode, prefs.textSizePct);

    useEffect(() => {
        const onKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                if (exportOpen) setExportOpen(false);
                else onClose();
            }
        };
        window.addEventListener('keydown', onKeyDown);
        return () => window.removeEventListener('keydown', onKeyDown);
    }, [onClose, exportOpen]);

    const handleLanguageChange = useCallback(
        (id: typeof settingsLanguageId) => {
            setLanguage(id, { confirm: true });
        },
        [setLanguage],
    );

    const languageCode =
        SETTINGS_LANGUAGES.find((o) => o.id === settingsLanguageId)?.i18nCode ?? i18n.language.split('-')[0];

    const useDarkFrost = !settingsLightMode;

    return (
        <>
            <div
                ref={dialogRef}
                id="cu-settings-dialog"
                className={`cu-settings-frost${useDarkFrost ? ' cu-settings-frost--dark' : ''}${
                    activeAnchor === 'world3d' ? ' cu-settings-frost--world3d-tab' : ''
                } cu-settings-frost--scroll`}
                role="dialog"
                aria-modal={exportOpen ? undefined : true}
                aria-labelledby="cu-settings-panel-title"
                aria-label={t('settings.title')}
                aria-hidden={settingsBackgroundInert ? true : undefined}
                inert={settingsBackgroundInert ? '' : undefined}
                onClick={onClose}
            >
                <div className="cu-settings-scroll-stage" onClick={(e) => e.stopPropagation()}>
                    <div ref={scrollRef} className="cu-settings-frost-body">
                        <SettingsHeader
                            onBackToMenu={onBackToMenu}
                            activeAnchor={activeAnchor}
                            generalPillRef={generalPillRef}
                            world3dPillRef={world3dPillRef}
                            onScrollToAnchor={scrollToAnchor}
                            onAnchorNavKeyDown={onSettingsAnchorNavKeyDown}
                        />
                        <div className="cu-settings-stack">
                            <GeneralSection
                                sectionRef={generalSectionRef}
                                settingsLightMode={settingsLightMode}
                                settingsLanguageId={settingsLanguageId}
                                textSizePct={prefs.textSizePct}
                                fullScreenNarration={prefs.fullScreenNarration}
                                narrateTextByDefault={prefs.narrateTextByDefault}
                                environmentSoundEnabled={prefs.environmentSoundEnabled}
                                soundEffectsEnabled={prefs.soundEffectsEnabled}
                                envVolume={prefs.envVolume}
                                onThemeChange={setThemeLightMode}
                                onLanguageChange={handleLanguageChange}
                                onTextSizeChange={setTextSizePct}
                                onFullScreenNarrationChange={setFullScreenNarration}
                                onNarrateByDefaultChange={setNarrateByDefault}
                                onEnvironmentSoundChange={setEnvironmentSoundEnabled}
                                onSoundEffectsChange={setSoundEffectsEnabled}
                                onEnvVolumeChange={setEnvVolume}
                                onSwitchToDevMode={onSwitchToDevMode}
                            />
                            <World3dSection sectionRef={world3dSectionRef} />
                        </div>
                    </div>

                    <SettingsExportFooter onOpenExport={() => setExportOpen(true)} />
                </div>
            </div>

            {exportOpen ? (
                <ExportSettingsModal languageCode={languageCode} onClose={() => setExportOpen(false)} />
            ) : null}
        </>
    );
};

export default SettingsPanel;
