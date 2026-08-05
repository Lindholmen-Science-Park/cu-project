import { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { flushSync } from 'react-dom';
import { CUControlsSearchChipIntent, ControlsMenuCardId } from '../../types';
import { SEARCH_SUGGESTION_CHIPS } from '../../constants';
import { useVoiceSearch } from '../../hooks/useVoiceSearch';
import { beginViewTransition } from '../../../streaming/viewTransition';
import { npcPortraitIconUrl } from '@icons/npcPortraitIcons';
import { useChat, useAppUI, useNavigation, useEnvironment } from '../../../streaming/contexts';
import { useModalAccessibility } from '../../../streaming/hooks/useModalAccessibility';
import { useSeatSheetForeground } from '../../../streaming/hooks/useSeatSheetForeground';
import ControlsMenuHeader from './components/ControlsMenuHeader';
import ControlsMenuActions from './components/ControlsMenuActions';
import ControlsSearchPanel from './components/ControlsSearchPanel';
import ControlsSearchDock from './components/ControlsSearchDock';
import { useControlsMenuEscape } from './hooks/useControlsMenuEscape';
import { useExplorePressedFlash } from './hooks/useExplorePressedFlash';
import './styles/index.css';

interface ControlsMenuProps {
    onClose: () => void;
    onOpenBookmarks: () => void;
    onOpenVenueMap: () => void;
    onOpenSettings: () => void;
}

function ControlsMenu({
    onClose,
    onOpenBookmarks,
    onOpenVenueMap,
    onOpenSettings,
}: ControlsMenuProps) {
    const chat = useChat();
    const appUI = useAppUI();
    const nav = useNavigation();
    const env = useEnvironment();
    const isOverview = env.currentCamera === 'bird_eye';
    const onSearchChipNavigate = appUI.handleSearchChipNavigate;
    const onSendToAI = chat.handleSearchSendToAI;
    const hasActiveConversation = chat.conversation.hasConversation(chat.welcomeAvatarChatConfig.avatarId);
    const searchAssistantAvatarUrl = npcPortraitIconUrl(chat.welcomeAvatarChatConfig.avatarId);
    const onOpenAssistantChat = chat.handleOpenAssistantChat;
    const lastAIResponseText = chat.lastAIResponseText;
    const lastAIResponseIsError = chat.lastAIResponseIsError ?? false;
    const aiTyping = chat.avatarAgentTyping;
    const { t } = useTranslation();
    const [searchText, setSearchText] = useState('');
    const [isSearchOverlayOpen, setIsSearchOverlayOpen] = useState(false);
    /** Stays set after chip click until menu closes, another chip is chosen, or the seat sheet closes (seat intent). */
    const [activeSearchChipIntent, setActiveSearchChipIntent] = useState<CUControlsSearchChipIntent | null>(null);
    const prevSeatWidgetOpenRef = useRef(false);
    const [, setPressedCard] = useState<ControlsMenuCardId | null>(null);
    const { explorePressedFlash, flashExplorePressed } = useExplorePressedFlash();
    const searchInputRef = useRef<HTMLInputElement>(null);
    const dialogRef = useRef<HTMLDivElement>(null);

    const voiceSearch = useVoiceSearch(setSearchText);

    const seatSheetForeground = useSeatSheetForeground();
    useModalAccessibility(dialogRef, { enabled: !seatSheetForeground });

    const closeMenu = useCallback(() => {
        setSearchText('');
        setIsSearchOverlayOpen(false);
        setActiveSearchChipIntent(null);
        setPressedCard(null);
        onClose();
    }, [onClose]);

    const closeSearchOverlay = useCallback(() => {
        setIsSearchOverlayOpen(false);
    }, []);

    useControlsMenuEscape(isSearchOverlayOpen, closeMenu, closeSearchOverlay);

    // Clear filter text when leaving search view
    useEffect(() => {
        if (!isSearchOverlayOpen) setSearchText('');
    }, [isSearchOverlayOpen]);

    // Stop voice recognition when search overlay closes
    useEffect(() => {
        if (!isSearchOverlayOpen) voiceSearch.cleanup();
    }, [isSearchOverlayOpen, voiceSearch]);

    const filteredChips = useMemo(() => {
        const q = searchText.trim().toLowerCase();
        if (!q) return SEARCH_SUGGESTION_CHIPS;
        return SEARCH_SUGGESTION_CHIPS.filter((c) => t(c.labelKey).toLowerCase().includes(q));
    }, [searchText, t]);

    // First-person "Find my seat" keeps the search overlay open behind the seat
    // sheet; dismiss it when the sheet closes (teleport, X, or nav arrival).
    useEffect(() => {
        const open = nav.seatWidgetOpen;
        if (
            activeSearchChipIntent === 'seat' &&
            prevSeatWidgetOpenRef.current &&
            !open
        ) {
            closeMenu();
        }
        prevSeatWidgetOpenRef.current = open;
    }, [nav.seatWidgetOpen, activeSearchChipIntent, closeMenu]);

    const handleSearchChipClick = (chipLabelKey: string, intent: CUControlsSearchChipIntent) => {
        if (!onSearchChipNavigate) {
            setSearchText(t(chipLabelKey));
            return;
        }
        // Do not mirror the chip label into `searchText` — pressed styling uses `activeSearchChipIntent` + filter match.
        setSearchText('');
        setPressedCard(null);
        setActiveSearchChipIntent(intent);
        if (intent === 'seat') {
            // First-person: keep search + frosted controls visible so the seat
            // bottom sheet stacks above (see SeatNavigateWidget.css z-index).
            // Bird-eye: close the search overlay so the bird-eye seat-directions
            // panel + map polyline are visible.
            if (env.currentCamera === 'bird_eye') {
                setIsSearchOverlayOpen(false);
                onClose();
            }
            onSearchChipNavigate(intent);
            return;
        }
        setIsSearchOverlayOpen(false);
        onClose();
        onSearchChipNavigate(intent);
    };

    const handleExploreClick = () => {
        flashExplorePressed();
        closeMenu();
    };

    const handleOverviewClick = () => {
        if (isOverview) {
            closeMenu();
            return;
        }
        if (appUI.sagaWelcomeOnboardingVisible) {
            appUI.dismissSagaWelcomeOnboarding();
        }
        beginViewTransition({
            target: 'birdEye',
            message: t('streaming.switchingOverview'),
            onFadeOutComplete: () => {
                env.handleCameraChange('bird_eye');
            },
        });
        closeMenu();
    };

    const handleVenueMapClick = () => {
        onOpenVenueMap();
        closeMenu();
    };

    const openSearchOverlay = useCallback(() => {
        setIsSearchOverlayOpen(true);
    }, []);

    const submitDockSearch = useCallback(() => {
        const q = searchText.trim();
        if (!q) return;
        voiceSearch.stop();
        if (!isSearchOverlayOpen) {
            flushSync(() => setIsSearchOverlayOpen(true));
        }
        onSendToAI?.(q);
        setSearchText('');
        queueMicrotask(() => searchInputRef.current?.blur());
    }, [searchText, voiceSearch, isSearchOverlayOpen, onSendToAI]);

    return (
        <div
            ref={dialogRef}
            id="cu-controls-menu-dialog"
            className={`cu-controls-menu-frost${isSearchOverlayOpen ? ' cu-controls-menu-frost--search' : ''}`}
            role="dialog"
            aria-modal="true"
            aria-label={isSearchOverlayOpen ? t('common.search') : t('controls.controls')}
            aria-hidden={seatSheetForeground ? true : undefined}
            inert={seatSheetForeground ? true : undefined}
            onClick={closeMenu}
        >
            <ControlsMenuHeader
                isSearchOverlayOpen={isSearchOverlayOpen}
                onCloseMenu={closeMenu}
                onCloseSearchOverlay={closeSearchOverlay}
            />

            {!isSearchOverlayOpen && (
                <ControlsMenuActions
                    explorePressedFlash={explorePressedFlash}
                    isOverview={isOverview}
                    onExploreClick={handleExploreClick}
                    onOverviewClick={handleOverviewClick}
                    onOpenBookmarks={onOpenBookmarks}
                    onOpenVenueMap={handleVenueMapClick}
                    onOpenSettings={onOpenSettings}
                />
            )}

            {isSearchOverlayOpen && (
                <ControlsSearchPanel
                    showAssistant={hasActiveConversation || aiTyping}
                    avatarUrl={searchAssistantAvatarUrl}
                    aiTyping={aiTyping}
                    lastAIResponseText={lastAIResponseText}
                    lastAIResponseIsError={lastAIResponseIsError}
                    onOpenAssistantChat={onOpenAssistantChat}
                    chips={filteredChips}
                    searchText={searchText}
                    activeSearchChipIntent={activeSearchChipIntent}
                    onChipClick={handleSearchChipClick}
                />
            )}

            <ControlsSearchDock
                searchInputRef={searchInputRef}
                searchText={searchText}
                isSearchOverlayOpen={isSearchOverlayOpen}
                voiceSearch={voiceSearch}
                onSearchTextChange={setSearchText}
                onOpenSearchOverlay={openSearchOverlay}
                onSubmitSearch={submitDockSearch}
            />
        </div>
    );
}

export default ControlsMenu;
