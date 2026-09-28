import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { useTranslation } from 'react-i18next';

import { useWebTwinState } from '../../app/WebTwinState';
import { usePrefs } from '../settings/PrefsContext';
import {
  filterCmsEventsForCuSelection,
  resolveEffectiveCmsEventId,
  type CmsEventListItem,
} from '../../services/cmsCatalog';
import { fetchCmsEvent, fetchCmsEventCatalog, resolvePinMediaUrl } from '../../services/cmsClient';
import { cuFirstPersonEntranceAnchor, parseCmsEntranceAnchor, type EntranceAnchor } from '../../services/cmsEntrance';
import { parseCmsEventRows, type CmsPin } from '../../services/cmsRows';
import { resolveCmsLocalizedString } from '../../services/cmsLocalized';

type CmsStatus = 'idle' | 'loading' | 'ready' | 'error';

type CmsContextValue = {
  catalog: CmsEventListItem[];
  selectedEventId: string | null;
  setSelectedEventId: (eventId: string | null) => void;
  pins: CmsPin[];
  entrance: EntranceAnchor;
  status: CmsStatus;
  errorMessage: string | null;
  eventLabel: (event: CmsEventListItem) => string;
};

const CmsContext = createContext<CmsContextValue | null>(null);

export function CmsProvider({ children }: { children: ReactNode }) {
  const { i18n } = useTranslation();
  const { env, eventId: deepLinkEventId } = useWebTwinState();
  const { prefs, setSelectedCmsEventId } = usePrefs();
  const [catalog, setCatalog] = useState<CmsEventListItem[]>([]);
  const [pins, setPins] = useState<CmsPin[]>([]);
  const [entrance, setEntrance] = useState<EntranceAnchor>(cuFirstPersonEntranceAnchor);
  const [status, setStatus] = useState<CmsStatus>('idle');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const selectedEventId = prefs.selectedCmsEventId;
  const preferredIdRef = useRef(deepLinkEventId || prefs.selectedCmsEventId);

  useEffect(() => {
    if (!env.cmsApiBaseUrl) {
      setCatalog([]);
      setPins([]);
      setEntrance(cuFirstPersonEntranceAnchor());
      setStatus('idle');
      return undefined;
    }
    let cancelled = false;
    setStatus('loading');
    setErrorMessage(null);
    void fetchCmsEventCatalog(env.cmsApiBaseUrl)
      .then((items) => {
        if (cancelled) return;
        const enabled = filterCmsEventsForCuSelection(items);
        setCatalog(enabled);
        const nextId = resolveEffectiveCmsEventId(enabled, preferredIdRef.current);
        if (nextId !== prefs.selectedCmsEventId) {
          setSelectedCmsEventId(nextId);
        }
        setStatus('ready');
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setCatalog([]);
        setPins([]);
        setEntrance(cuFirstPersonEntranceAnchor());
        setStatus('error');
        setErrorMessage(err instanceof Error ? err.message : 'CMS');
      });
    return () => {
      cancelled = true;
    };
  }, [env.cmsApiBaseUrl, setSelectedCmsEventId]);

  useEffect(() => {
    if (!env.cmsApiBaseUrl || !selectedEventId) {
      setPins([]);
      setEntrance(cuFirstPersonEntranceAnchor());
      return;
    }
    let cancelled = false;
    void fetchCmsEvent(env.cmsApiBaseUrl, selectedEventId)
      .then(async (event) => {
        if (cancelled) return;
        const parsed = parseCmsEventRows(event, i18n.language);
        const nextEntrance = parseCmsEntranceAnchor(event, i18n.language);
        const resolved = await Promise.all(
          parsed.map(async (pin) => {
            if (!pin.mediaUrl) return pin;
            const url = await resolvePinMediaUrl(env.cmsApiBaseUrl, pin.mediaUrl);
            return { ...pin, mediaUrl: url || pin.mediaUrl };
          }),
        );
        if (!cancelled) {
          setPins(resolved);
          setEntrance(nextEntrance);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setPins([]);
          setEntrance(cuFirstPersonEntranceAnchor());
        }
      });
    return () => {
      cancelled = true;
    };
  }, [env.cmsApiBaseUrl, selectedEventId, i18n.language]);

  const setSelectedEventId = useCallback(
    (eventId: string | null) => {
      setSelectedCmsEventId(eventId);
    },
    [setSelectedCmsEventId],
  );

  const eventLabel = useCallback(
    (event: CmsEventListItem) => resolveCmsLocalizedString(event.name, i18n.language) || event.id,
    [i18n.language],
  );

  const value = useMemo(
    () => ({
      catalog,
      selectedEventId,
      setSelectedEventId,
      pins,
      entrance,
      status,
      errorMessage,
      eventLabel,
    }),
    [catalog, selectedEventId, setSelectedEventId, pins, entrance, status, errorMessage, eventLabel],
  );

  return <CmsContext.Provider value={value}>{children}</CmsContext.Provider>;
}

export function useCms(): CmsContextValue {
  const value = useContext(CmsContext);
  if (!value) {
    throw new Error('useCms must be used inside CmsProvider');
  }
  return value;
}
