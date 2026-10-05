import { useState, useEffect, useLayoutEffect, useMemo, useRef, useCallback, type MouseEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { flushSync } from 'react-dom';
import { CUControlsSearchChipIntent, ControlsMenuCardId } from '../../types';
import { SEARCH_SUGGESTION_CHIPS, searchSuggestionFromChatActions } from './searchSuggestionChips';
import { seatFindPrefillFromPayload } from '../../../../services/aiChatActions';
import { useVoiceSearch } from '../../hooks/useVoiceSearch';
import { beginViewTransition } from '../../../streaming/viewTransition';
import { searchChatPortraitSrc } from '@icons/npcPortraitIcons';
import { useChat, useAppUI, useNavigation, useEnvironment } from '../../../streaming/contexts';
import { useModalAccessibility } from '../../../streaming/hooks/useModalAccessibility';
import { isVisualCaptureMode, visualCaptureParams } from '../../../../services/visualCapture';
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
    onRequestLeave: (event: MouseEvent<HTMLButtonElement>) => void;
    /** Leave confirmation is the foreground dialog — Escape must not also close this menu. */
    leaveDialogOpen: boolean;
    showLeaveButton?: boolean;
}

function ControlsMenu({
    onClose,
    onOpenBookmarks,
    onOpenVenueMap,
    onOpenSettings,
    onRequestLeave,
    leaveDialogOpen,
    showLeaveButton = true,
}: ControlsMenuProps) {
    const chat = useChat();
    const appUI = useAppUI();
    const nav = useNavigation();
    const env = useEnvironment();
    const isOverview = env.currentCamera === 'bird_eye';
    const onSearchChipNavigate = appUI.handleSearchChipNavigate;
    const onSendToAI = chat.handleSearchSendToAI;
    const hasActiveConversation = chat.conversation.hasConversation(chat.welcomeAvatarChatConfig.avatarId);
    const searchAssistantAvatarUrl = searchChatPortraitSrc(
        chat.welcomeAvatarChatConfig.avatarImage,
    );
    const openAssistantChat = chat.handleOpenAssistantChat;
    const lastAIResponseText = chat.lastAIResponseText;
    const lastAIResponseIsError = chat.lastAIResponseIsError ?? false;
    const aiTyping = chat.avatarAgentTyping;
    const { t, i18n } = useTranslation();
    const [searchText, setSearchText] = useState('');
    /**
     * Cards named by the Saga reply that arrived during this search visit.
     * Cleared when search closes so the next open shows every card again.
     */
    const [searchVisitSuggestion, setSearchVisitSuggestion] = useState<{
        intents: readonly CUControlsSearchChipIntent[];
        seatPayload: Record<string, unknown> | null;
    } | null>(null);
    const appliedSearchMessageRef = useRef<typeof chat.lastSearchAssistantMessage>(null);
    const lastSearchAssistantMessage = chat.lastSearchAssistantMessage;
    const [isSearchOverlayOpen, setIsSearchOverlayOpen] = useState(
        () =>
            isVisualCaptureMode() &&
            visualCaptureParams.view === 'controls-menu' &&
            visualCaptureParams.anchor === 'search',
    );
    /** Stays set after chip click until menu closes, another chip is chosen, or the matching sheet/list closes. */
    const [activeSearchChipIntent, setActiveSearchChipIntent] = useState<CUControlsSearchChipIntent | null>(null);
    const prevSeatWidgetOpenRef = useRef(false);
    const prevRestroomWidgetOpenRef = useRef(false);
    const prevQuietWidgetOpenRef = useRef(false);
    const [, setPressedCard] = useState<ControlsMenuCardId | null>(null);
    const { explorePressedFlash, flashExplorePressed } = useExplorePressedFlash();
    const searchInputRef = useRef<HTMLInputElement>(null);
    const dialogRef = useRef<HTMLDivElement>(null);

    const handleVoiceSearchText = useCallback((text: string) => {
        setSearchText(text);
        queueMicrotask(() => searchInputRef.current?.focus({ preventScroll: true }));
    }, []);
    const voiceSearch = useVoiceSearch(handleVoiceSearchText, i18n.language);
    const cleanupVoiceSearch = voiceSearch.cleanup;
    const handleOpenAssistantChat = useCallback(() => {
        cleanupVoiceSearch();
        openAssistantChat();
    }, [cleanupVoiceSearch, openAssistantChat]);

    const seatSheetForeground = useSeatSheetForeground();
    const searchChildForeground =
        seatSheetForeground || nav.restroomWidgetOpen || nav.quietZoneWidgetOpen;
    // Do not restore focus into Search when a child sheet takes over — iOS would
    // pop the software keyboard, then dismiss the sheet with it in one flash.
    useModalAccessibility(dialogRef, {
        enabled: !searchChildForeground,
        restoreFocus: !searchChildForeground,
    });

    useLayoutEffect(() => {
        if (!searchChildForeground) return;
        searchInputRef.current?.blur();
        const active = document.activeElement;
        if (active instanceof HTMLElement && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA')) {
            active.blur();
        }
    }, [searchChildForeground]);

    const closeMenu = useCallback(() => {
        setSearchText('');
        setIsSearchOverlayOpen(false);
        setActiveSearchChipIntent(null);
        setPressedCard(null);
        appUI.dismissOpenSheets();
        onClose();
    }, [onClose, appUI]);

    const closeSearchOverlay = useCallback(() => {
        // Clear chip intent first so the "child sheet closed → reopen search"
        // effects do not undo this back-navigation.
        setActiveSearchChipIntent(null);
        setIsSearchOverlayOpen(false);
        appUI.dismissOpenSheets();
    }, [appUI]);

    useControlsMenuEscape(isSearchOverlayOpen, closeMenu, closeSearchOverlay, leaveDialogOpen);

    // Clear filter text when leaving search view
    useEffect(() => {
        if (!isSearchOverlayOpen) setSearchText('');
    }, [isSearchOverlayOpen]);

    // A reply that arrives while search is open can narrow the cards to the
    // tool it names. Closing search consumes that reply so the next visit
    // shows every card, even though the conversation still has the message.
    useLayoutEffect(() => {
        if (!isSearchOverlayOpen) {
            setSearchVisitSuggestion(null);
            if (lastSearchAssistantMessage) {
                appliedSearchMessageRef.current = lastSearchAssistantMessage;
            }
            return;
        }
        if (!lastSearchAssistantMessage) return;
        if (lastSearchAssistantMessage === appliedSearchMessageRef.current) return;
        appliedSearchMessageRef.current = lastSearchAssistantMessage;
        setSearchVisitSuggestion(searchSuggestionFromChatActions(lastSearchAssistantMessage.chatActions));
    }, [isSearchOverlayOpen, lastSearchAssistantMessage]);

    // Stop voice recognition when search overlay closes
    useEffect(() => {
        if (!isSearchOverlayOpen) cleanupVoiceSearch();
    }, [cleanupVoiceSearch, isSearchOverlayOpen]);

    const filteredChips = useMemo(() => {
        const q = searchText.trim().toLowerCase();
        if (q) {
            return SEARCH_SUGGESTION_CHIPS.filter((c) => t(c.labelKey).toLowerCase().includes(q));
        }
        if (searchVisitSuggestion && searchVisitSuggestion.intents.length > 0) {
            const narrowed = SEARCH_SUGGESTION_CHIPS.filter((c) =>
                searchVisitSuggestion.intents.includes(c.intent),
            );
            if (narrowed.length > 0) return narrowed;
        }
        return SEARCH_SUGGESTION_CHIPS;
    }, [searchText, searchVisitSuggestion, t]);

    // Search chips keep the search overlay mounted behind seat / toilet / quiet.
    // When that child UI closes (sheet X / nav overlay X), return to the search card view.
    // Teleport and Explore use dismissSearchFlowForTeleport (closes this menu) so these effects do not reopen search.
    useEffect(() => {
        const open = nav.seatWidgetOpen;
        if (
            activeSearchChipIntent === 'seat' &&
            prevSeatWidgetOpenRef.current &&
            !open
        ) {
            setActiveSearchChipIntent(null);
            setIsSearchOverlayOpen(true);
        }
        prevSeatWidgetOpenRef.current = open;
    }, [nav.seatWidgetOpen, activeSearchChipIntent]);

    useEffect(() => {
        const open = nav.restroomWidgetOpen;
        if (
            activeSearchChipIntent === 'restroom' &&
            prevRestroomWidgetOpenRef.current &&
            !open
        ) {
            setActiveSearchChipIntent(null);
            setIsSearchOverlayOpen(true);
        }
        prevRestroomWidgetOpenRef.current = open;
    }, [nav.restroomWidgetOpen, activeSearchChipIntent]);

    useEffect(() => {
        const open = nav.quietZoneWidgetOpen;
        if (
            activeSearchChipIntent === 'quiet' &&
            prevQuietWidgetOpenRef.current &&
            !open
        ) {
            setActiveSearchChipIntent(null);
            setIsSearchOverlayOpen(true);
        }
        prevQuietWidgetOpenRef.current = open;
    }, [nav.quietZoneWidgetOpen, activeSearchChipIntent]);

    const handleSearchChipClick = (chipLabelKey: string, intent: CUControlsSearchChipIntent) => {
        // Dismiss the iOS search keyboard before the child sheet mounts.
        // Otherwise visual-viewport inset inflates the sheet under the tap and
        // the leftover click hits Close / the handlebar.
        searchInputRef.current?.blur();
        cleanupVoiceSearch();
        if (!onSearchChipNavigate) {
            setSearchText(t(chipLabelKey));
            return;
        }
        if (intent === 'seat' && searchVisitSuggestion?.seatPayload) {
            const prefill = seatFindPrefillFromPayload(searchVisitSuggestion.seatPayload);
            if (prefill) appUI.requestSeatFindPrefill(prefill);
        }
        // Do not mirror the chip label into `searchText` — pressed styling uses `activeSearchChipIntent` + filter match.
        setSearchText('');
        setPressedCard(null);
        setActiveSearchChipIntent(intent);
        if (intent === 'seat' || intent === 'restroom' || intent === 'quiet') {
            // First-person: keep search mounted underneath so closing the child UI
            // returns to the search card view.
            // Bird-eye: close the menu so map sheets / polylines stay interactive.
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
        cleanupVoiceSearch();
        if (!isSearchOverlayOpen) {
            flushSync(() => setIsSearchOverlayOpen(true));
        }
        setSearchVisitSuggestion(null);
        onSendToAI?.(q);
        setSearchText('');
        queueMicrotask(() => searchInputRef.current?.blur());
    }, [cleanupVoiceSearch, isSearchOverlayOpen, onSendToAI, searchText]);

    return (
        <div
            ref={dialogRef}
            id="cu-controls-menu-dialog"
            className={`cu-controls-menu-frost${isSearchOverlayOpen ? ' cu-controls-menu-frost--search' : ''}`}
            role="dialog"
            aria-modal="true"
            aria-label={isSearchOverlayOpen ? t('common.search') : t('controls.controls')}
            aria-hidden={searchChildForeground ? true : undefined}
            inert={searchChildForeground ? '' : undefined}
            onClick={closeMenu}
        >
            <ControlsMenuHeader
                isSearchOverlayOpen={isSearchOverlayOpen}
                onCloseMenu={closeMenu}
                onCloseSearchOverlay={closeSearchOverlay}
                onRequestLeave={onRequestLeave}
                showLeaveButton={showLeaveButton}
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
                    onOpenAssistantChat={handleOpenAssistantChat}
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
                searchChildForeground={searchChildForeground}
                voiceSearch={voiceSearch}
                onSearchTextChange={setSearchText}
                onOpenSearchOverlay={openSearchOverlay}
                onSubmitSearch={submitDockSearch}
            />
        </div>
    );
}

export default ControlsMenu;
