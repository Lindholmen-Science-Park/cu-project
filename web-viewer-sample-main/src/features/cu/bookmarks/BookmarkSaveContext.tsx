import React, {
    createContext,
    useCallback,
    useContext,
    useEffect,
    useMemo,
    useRef,
    useState,
} from 'react';
import { useTranslation } from 'react-i18next';
import type { BookmarkEntry, BookmarkSaveInput } from './bookmarkTypes';
import { DEFAULT_BOOKMARK_LOCATION_NAME } from './bookmarkTypes';
import { addBookmark } from './bookmarkStorage';
import { captureStreamThumbnail } from './captureStreamThumbnail';
import { bookmarkKindForInput, getBookmarkSaveCoords, resolveBookmarkSaveCoords } from './bookmarkSavePose';
import SaveBookmarkModal from './SaveBookmarkModal';
import BookmarkSavedToast from './BookmarkSavedToast';

const SAVED_TOAST_MS = 3500;

export interface BookmarkSaveContextValue {
    saveModalOpen: boolean;
    pendingSaveInput: BookmarkSaveInput | null;
    savedToastVisible: boolean;
    saveInProgress: boolean;
    saveError: string | null;
    draftName: string;
    setDraftName: (name: string) => void;
    openSave: (input: BookmarkSaveInput) => void;
    closeSaveModal: () => void;
    confirmSave: () => void;
    saveCurrentViewBookmark: (name?: string) => boolean;
    dismissSavedToast: () => void;
}

const BookmarkSaveContext = createContext<BookmarkSaveContextValue | null>(null);

export function useBookmarkSave(): BookmarkSaveContextValue {
    const ctx = useContext(BookmarkSaveContext);
    if (!ctx) {
        throw new Error('useBookmarkSave must be used within BookmarkSaveProvider');
    }
    return ctx;
}

export const BookmarkSaveProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const { t } = useTranslation();
    const [saveModalOpen, setSaveModalOpen] = useState(false);
    const [pendingSaveInput, setPendingSaveInput] = useState<BookmarkSaveInput | null>(null);
    const [savedToastVisible, setSavedToastVisible] = useState(false);
    const [saveInProgress, setSaveInProgress] = useState(false);
    const [draftName, setDraftName] = useState('');
    const [saveError, setSaveError] = useState<string | null>(null);
    const pendingInputRef = useRef<BookmarkSaveInput | null>(null);
    const toastTimerRef = useRef<number | null>(null);

    const clearToastTimer = useCallback(() => {
        if (toastTimerRef.current != null) {
            window.clearTimeout(toastTimerRef.current);
            toastTimerRef.current = null;
        }
    }, []);

    const dismissSavedToast = useCallback(() => {
        clearToastTimer();
        setSavedToastVisible(false);
    }, [clearToastTimer]);

    const showSavedToast = useCallback(() => {
        clearToastTimer();
        setSavedToastVisible(true);
        toastTimerRef.current = window.setTimeout(() => {
            setSavedToastVisible(false);
            toastTimerRef.current = null;
        }, SAVED_TOAST_MS);
    }, [clearToastTimer]);

    const closeSaveModal = useCallback(() => {
        if (saveInProgress) return;
        setSaveModalOpen(false);
        setSaveError(null);
        pendingInputRef.current = null;
        setPendingSaveInput(null);
    }, [saveInProgress]);

    const openSave = useCallback((input: BookmarkSaveInput) => {
        pendingInputRef.current = input;
        setPendingSaveInput(input);
        setDraftName(input.defaultName.trim() || '');
        setSaveError(null);
        setSaveModalOpen(true);
    }, []);

    const confirmSave = useCallback(() => {
        const input = pendingInputRef.current;
        if (!input || saveInProgress) return;

        setSaveInProgress(true);
        setSaveError(null);

        const coords = resolveBookmarkSaveCoords(input);
        if (!coords) {
            setSaveInProgress(false);
            setSaveError(t('bookmarks.saveErrorNoLocation'));
            return;
        }

        const { worldPos, bodyRotX, bodyRotY, bodyRotZ, camRotX, camRotY } = coords;
        const kind = bookmarkKindForInput(input, worldPos);
        const trimmed = draftName.trim() || input.defaultName.trim() || t('bookmarks.unnamed');
        const thumbnailJpeg = captureStreamThumbnail();
        const locationName =
            input.locationName?.trim() || DEFAULT_BOOKMARK_LOCATION_NAME;
        const entry: BookmarkEntry = {
            id:
                typeof crypto !== 'undefined' && crypto.randomUUID
                    ? crypto.randomUUID()
                    : `bkm_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`,
            name: trimmed,
            createdAt: Date.now(),
            kind,
            locationName,
            thumbnailJpeg,
            worldPos,
            bodyRotX,
            bodyRotY,
            bodyRotZ,
            camRotX,
            camRotY,
            poiType: input.poiType,
            xformId: input.xformId,
            coinType: input.coinType,
            primPath: input.primPath,
            displayName: input.displayName,
            metadata: input.metadata,
        };

        let ok = addBookmark(entry);
        if (!ok && thumbnailJpeg) {
            ok = addBookmark({ ...entry, thumbnailJpeg: undefined });
        }
        setSaveInProgress(false);
        if (ok) {
            closeSaveModal();
            showSavedToast();
        } else {
            setSaveError(t('bookmarks.saveError'));
        }
    }, [saveInProgress, draftName, closeSaveModal, showSavedToast, t]);

    const saveCurrentViewBookmark = useCallback((name?: string): boolean => {
        const coords = getBookmarkSaveCoords();
        if (!coords) return false;

        const { worldPos, bodyRotX, bodyRotY, bodyRotZ, camRotX, camRotY } = coords;
        const thumbnailJpeg = captureStreamThumbnail();
        const trimmedName = name?.trim() || t('bookmarks.unnamed');
        const entry: BookmarkEntry = {
            id:
                typeof crypto !== 'undefined' && crypto.randomUUID
                    ? crypto.randomUUID()
                    : `bkm_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`,
            name: trimmedName,
            createdAt: Date.now(),
            kind: 'location',
            locationName: DEFAULT_BOOKMARK_LOCATION_NAME,
            thumbnailJpeg,
            worldPos,
            bodyRotX,
            bodyRotY,
            bodyRotZ,
            camRotX,
            camRotY,
        };

        let ok = addBookmark(entry);
        if (!ok && thumbnailJpeg) {
            ok = addBookmark({ ...entry, thumbnailJpeg: undefined });
        }
        return ok;
    }, [t]);

    useEffect(() => () => clearToastTimer(), [clearToastTimer]);

    const value = useMemo(
        (): BookmarkSaveContextValue => ({
            saveModalOpen,
            pendingSaveInput,
            savedToastVisible,
            saveInProgress,
            saveError,
            draftName,
            setDraftName: (name: string) => {
                setDraftName(name);
                setSaveError(null);
            },
            openSave,
            closeSaveModal,
            confirmSave,
            saveCurrentViewBookmark,
            dismissSavedToast,
        }),
        [
            saveModalOpen,
            pendingSaveInput,
            savedToastVisible,
            saveInProgress,
            saveError,
            draftName,
            openSave,
            closeSaveModal,
            confirmSave,
            saveCurrentViewBookmark,
            dismissSavedToast,
        ],
    );

    return (
        <BookmarkSaveContext.Provider value={value}>
            {children}
            <SaveBookmarkModal />
            <BookmarkSavedToast />
        </BookmarkSaveContext.Provider>
    );
};
