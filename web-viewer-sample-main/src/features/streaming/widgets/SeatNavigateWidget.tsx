import React, { useState, useEffect, useRef, useCallback } from 'react';
import { PRESET_COST_VALUE, RouteMeasure } from '../streamConstants';
import './SeatNavigateWidget.css';
import cuSeatPanelCloseSvg from './cu-seat-panel-close.svg';
import modeWalkIcon from './PersonSimpleWalk.svg';
import modeWheelchairIcon from './Wheelchair.svg';

/** CU Find my seat: lyhyt yhteinen jäähdytys (välilehtien / navmesh-vaihdon tuntuinen) — estää tuplaklikit */
const CU_SEAT_ACTION_COOLDOWN_MS = 700;
let lastSeatDraft: { section: string; row: string; seat: string } = { section: '', row: '', seat: '' };
const SEAT_DRAFT_STORAGE_KEY = 'cuSeatPanelDraft';

const loadSeatDraft = (): { section: string; row: string; seat: string } => {
    if (typeof window === 'undefined') return lastSeatDraft;
    try {
        const raw = window.localStorage.getItem(SEAT_DRAFT_STORAGE_KEY);
        if (!raw) return lastSeatDraft;
        const parsed = JSON.parse(raw) as Partial<{ section: string; row: string; seat: string }>;
        const next = {
            section: typeof parsed.section === 'string' ? parsed.section : '',
            row: typeof parsed.row === 'string' ? parsed.row : '',
            seat: typeof parsed.seat === 'string' ? parsed.seat : '',
        };
        lastSeatDraft = next;
        return next;
    } catch {
        return lastSeatDraft;
    }
};

/** Figma 5706-9118 — Signpost (Get directions); asset: figma-export-icons/Signpost.svg */
function CuSeatSignpostIcon() {
    return (
        <svg
            className="cu-seat-panel__signpost-icon"
            width={20}
            height={20}
            viewBox="0 0 20 20"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden={true}
        >
            <path
                fill="currentColor"
                d="M19.2188 9.16797L16.5883 12.0859C16.4711 12.2162 16.3279 12.3204 16.1678 12.3917C16.0078 12.463 15.8346 12.4999 15.6594 12.5H10.625V17.5C10.625 17.6658 10.5592 17.8247 10.4419 17.9419C10.3247 18.0592 10.1658 18.125 10 18.125C9.83424 18.125 9.67527 18.0592 9.55806 17.9419C9.44085 17.8247 9.375 17.6658 9.375 17.5V12.5H3.125C2.79348 12.5 2.47554 12.3683 2.24112 12.1339C2.0067 11.8995 1.875 11.5815 1.875 11.25V6.25C1.875 5.91848 2.0067 5.60054 2.24112 5.36612C2.47554 5.1317 2.79348 5 3.125 5H9.375V2.5C9.375 2.33424 9.44085 2.17527 9.55806 2.05806C9.67527 1.94085 9.83424 1.875 10 1.875C10.1658 1.875 10.3247 1.94085 10.4419 2.05806C10.5592 2.17527 10.625 2.33424 10.625 2.5V5H15.6594C15.8346 5.00006 16.0078 5.03696 16.1678 5.10829C16.3279 5.17962 16.4711 5.2838 16.5883 5.41406L19.2188 8.33203C19.322 8.44678 19.3791 8.59566 19.3791 8.75C19.3791 8.90434 19.322 9.05322 19.2188 9.16797Z"
            />
        </svg>
    );
}

export interface SeatQuery {
    section: string;
    row: string;
    seat: string;
    useWaypoints?: boolean;
}

interface SeatNavigateWidgetProps {
    onClose: () => void;
    onSeatNavigate: (query: SeatQuery) => void;
    /** Kun lomake ei vastaa reittiä tai kentät tyhjennetään — pysäytä reitti (videon overlay pois) */
    onSeatRouteDismiss?: () => void;
    activeSeatRouteId: string | null;
    movingToSeatId: string | null;
    onSeatMoveStart: () => void;
    onSeatMoveStop: () => void;
    onSeatTeleport?: (query: SeatQuery) => void;
    accessibilityMode: 'wheelchair' | 'walking';
    routeMeasure?: RouteMeasure;
    routeMeasureEnabled: boolean;
    onRefreshRouteMeasure?: () => void;
    avoidCrowds: boolean;
    avoidNoise: boolean;
    onAvoidCrowdsToggle: () => void;
    onAvoidNoiseToggle: () => void;
    /** CU mode: Figma APRIL DEMO panel (node 5706-9094) — light card, Lexend, Lemon CTAs */
    variant?: 'default' | 'cu';
    /** CU: Figma 5851-2437 / 5851-2443 — Standard / Wheelchair tekstivälilehdet (navmesh-tila) */
    onNavmeshModeChange?: (mode: 'walking' | 'wheelchair') => void;
    /** Navmesh uudelleenlaskenta — välilehdet pois päältä */
    navmeshBaking?: boolean;
    /** Kun streamin Play-overlay näkyy — piilota mittarivi + ↻ paneelissa (tiedot ylhäällä videossa) */
    hideRouteMeasureInPanel?: boolean;
    /** CU: ulkoinen "avaa paneeli varmasti näkyviin" -signaali */
    forceExpandSignal?: number;
    /** Parent-level draft persistence so close/open keeps values reliably. */
    initialDraft?: { section: string; row: string; seat: string };
    onDraftChange?: (draft: { section: string; row: string; seat: string }) => void;
}

const SeatNavigateWidget: React.FC<SeatNavigateWidgetProps> = ({
    onClose, onSeatNavigate, onSeatRouteDismiss, activeSeatRouteId, movingToSeatId,
    onSeatMoveStart, onSeatMoveStop, onSeatTeleport, accessibilityMode,
    routeMeasure, routeMeasureEnabled,
    onRefreshRouteMeasure, avoidCrowds, avoidNoise, onAvoidCrowdsToggle, onAvoidNoiseToggle,
    variant = 'default',
    onNavmeshModeChange,
    navmeshBaking = false,
    hideRouteMeasureInPanel = false,
    forceExpandSignal = 0,
    initialDraft,
    onDraftChange,
}) => {
    const isCu = variant === 'cu';
    /** CU-välilehdet: yksi valittu kerrallaan, päivittyy heti klikistä */
    const [cuTabMode, setCuTabMode] = useState<'walking' | 'wheelchair'>(accessibilityMode);
    /** CU: lukitse paneelin sisältö heti moden vaihdosta kunnes navmesh-paistin valmis (tai timeout) */
    const [cuModeSwitchBusy, setCuModeSwitchBusy] = useState(false);
    const cuModeSwitchSawBakingRef = useRef(false);
    useEffect(() => {
        setCuTabMode(accessibilityMode);
    }, [accessibilityMode]);

    useEffect(() => {
        if (!isCu) return;
        if (!cuModeSwitchBusy) return;
        if (navmeshBaking) cuModeSwitchSawBakingRef.current = true;
        if (cuModeSwitchSawBakingRef.current && !navmeshBaking) {
            setCuModeSwitchBusy(false);
            cuModeSwitchSawBakingRef.current = false;
        }
    }, [isCu, navmeshBaking, cuModeSwitchBusy]);

    useEffect(() => {
        if (!cuModeSwitchBusy) return;
        const id = window.setTimeout(() => {
            setCuModeSwitchBusy(false);
            cuModeSwitchSawBakingRef.current = false;
        }, 12000);
        return () => window.clearTimeout(id);
    }, [cuModeSwitchBusy]);

    const [cuSeatBtnCooldown, setCuSeatBtnCooldown] = useState(false);
    const cuSeatBtnCooldownTimerRef = useRef<number | null>(null);
    useEffect(() => () => {
        if (cuSeatBtnCooldownTimerRef.current != null) {
            window.clearTimeout(cuSeatBtnCooldownTimerRef.current);
        }
    }, []);

    const [pos, setPos] = useState({ x: 80, y: 180 });
    const [dragging, setDragging] = useState(false);
    const [section, setSection] = useState(() => initialDraft?.section ?? loadSeatDraft().section);
    const [row, setRow] = useState(() => initialDraft?.row ?? loadSeatDraft().row);
    const [seat, setSeat] = useState(() => initialDraft?.seat ?? loadSeatDraft().seat);
    const [useWaypoints, setUseWaypoints] = useState(true);
    const dragStartRef = useRef({ mouseX: 0, mouseY: 0, posX: 0, posY: 0 });
    /** CU bottom sheet: suljetaan vasta kun ulosliuku on valmis */
    const [sheetExiting, setSheetExiting] = useState(false);
    const sheetExitDoneRef = useRef(false);
    /** Sisääntuloanimaatio valmis → kahva + vedä alas */
    const [sheetEnterDone, setSheetEnterDone] = useState(false);
    const [handlePullPx, setHandlePullPx] = useState(0);
    const handlePullPxRef = useRef(0);
    const handlePullDraggingRef = useRef(false);
    const handlePullStartYRef = useRef(0);
    const sheetShellRef = useRef<HTMLDivElement>(null);
    const handlebarHitRef = useRef<HTMLDivElement>(null);
    /** Kahva: peek = vain handlebar-hit -rivin korkeus (mittaus DOM) */
    const [sheetCollapsed, setSheetCollapsed] = useState(false);
    const [collapsedOffsetPx, setCollapsedOffsetPx] = useState(0);
    const [peekPullPx, setPeekPullPx] = useState(0);
    const peekPullPxRef = useRef(0);
    const handleDragStartedCollapsedRef = useRef(false);
    const pointerTravelMaxRef = useRef(0);
    const [shellPointerActive, setShellPointerActive] = useState(false);

    const HANDLE_TAP_MAX_PX = 10;
    /** Pieni veto → jää peek-tilaan */
    const HANDLE_PEEK_PULL_PX = 44;
    /** Jos kahvaa ei vielä mitattu */
    const HANDLEBAR_PEEK_FALLBACK_PX = 52;
    /** Max veto peek-asemaa pidemmälle (rubber band); tästä lähellä päästä = sulku */
    const HANDLE_PEEK_OVERSCROLL_PX = 40;
    /** Laajenna peekistä: vedä ylös vähintään näin */
    const HANDLE_EXPAND_PEEK_UP_PX = 48;

    const getSheetShellHeight = () => sheetShellRef.current?.offsetHeight ?? 420;

    const getHandlebarPeekHeight = () => {
        const el = handlebarHitRef.current;
        const rectH = el?.getBoundingClientRect().height;
        const oh = el?.offsetHeight;
        const h = rectH && rectH > 0 ? rectH : oh && oh > 0 ? oh : 0;
        return h > 0 ? h : HANDLEBAR_PEEK_FALLBACK_PX;
    };

    /** translateY peek-tilaan: näkyviin jää vain kahva-alue */
    const computePeekCollapseOffset = () => {
        const shellH = getSheetShellHeight();
        const handleH = getHandlebarPeekHeight();
        return Math.max(48, shellH - handleH);
    };

    /** Avattuna: max veto = sama peek + overscroll (kahva pysyy aina tavoitettavissa) */
    const computeMaxExpandedDragPull = () => computePeekCollapseOffset() + HANDLE_PEEK_OVERSCROLL_PX;

    const expandCuSheetFromPeek = useCallback(() => {
        setSheetCollapsed(false);
        setCollapsedOffsetPx(0);
        setPeekPullPx(0);
        peekPullPxRef.current = 0;
    }, []);

    const collapseCuSheetToPeek = useCallback(() => {
        requestAnimationFrame(() => {
            const off = computePeekCollapseOffset();
            setCollapsedOffsetPx(off);
            setSheetCollapsed(true);
            setPeekPullPx(0);
            peekPullPxRef.current = 0;
        });
    }, []);

    /** CU + välilehdet: käytä cuTabMode jotta yksi klikki päivittää rivin (WC) ja valinnan yhtä aikaa */
    const meshModeForForm = isCu && onNavmeshModeChange ? cuTabMode : accessibilityMode;
    const isWheelchair = meshModeForForm === 'wheelchair';

    const selectCuNavmeshTab = (mode: 'walking' | 'wheelchair') => {
        if (!onNavmeshModeChange || navmeshBaking || cuModeSwitchBusy) return;
        if (cuTabMode === mode) return;
        // By foot ↔ Wheelchair: tyhjennä istuintiedot (eri navmesh; vanhat kentät eivät päde)
        setSection('');
        setRow('');
        setSeat('');
        lastSeatDraft = { section: '', row: '', seat: '' };
        if (typeof window !== 'undefined') {
            try {
                window.localStorage.setItem(SEAT_DRAFT_STORAGE_KEY, JSON.stringify(lastSeatDraft));
            } catch {
                /* quota / private mode */
            }
        }
        onDraftChange?.({ section: '', row: '', seat: '' });
        onSeatRouteDismiss?.();
        setCuTabMode(mode);
        cuModeSwitchSawBakingRef.current = false;
        setCuModeSwitchBusy(true);
        onNavmeshModeChange(mode);
    };

    const cuInteractLocked = isCu && !!onNavmeshModeChange && (navmeshBaking || cuModeSwitchBusy);

    const armCuSeatBtnCooldown = useCallback(() => {
        if (!isCu) return;
        if (cuSeatBtnCooldownTimerRef.current != null) {
            window.clearTimeout(cuSeatBtnCooldownTimerRef.current);
        }
        setCuSeatBtnCooldown(true);
        cuSeatBtnCooldownTimerRef.current = window.setTimeout(() => {
            setCuSeatBtnCooldown(false);
            cuSeatBtnCooldownTimerRef.current = null;
        }, CU_SEAT_ACTION_COOLDOWN_MS);
    }, [isCu]);

    const cuSeatActionsBusy = isCu && cuSeatBtnCooldown;
    const effectiveRow = isWheelchair ? 'WC' : row.trim();
    const isComplete = section.trim() !== '' && effectiveRow !== '' && seat.trim() !== '';

    /** Tyhjä lomake / reitti ei vastaa kenttiä → pysäytä reitti (videon reititin) */
    useEffect(() => {
        if (!activeSeatRouteId || !onSeatRouteDismiss) return;
        const formKey = `${section.trim()}-${effectiveRow}-${seat.trim()}`;
        if (!activeSeatRouteId.includes(':')) {
            if (!isComplete || formKey !== activeSeatRouteId) {
                onSeatRouteDismiss();
            }
            return;
        }
        // Error state: keep panel + error visible unless user clears fields.
        if (!isComplete) {
            onSeatRouteDismiss();
        }
    }, [section, row, seat, effectiveRow, isComplete, activeSeatRouteId, onSeatRouteDismiss]);

    const buildQuery = (): SeatQuery => ({
        section: section.trim(),
        row: effectiveRow,
        seat: seat.trim(),
        useWaypoints,
    });

    /** Section: vain kirjaimet (Unicode); Row / Seat: vain numerot */
    const onSectionChange = (raw: string) => {
        setSection(raw.replace(/[^\p{L}]/gu, ''));
    };
    const onDigitsOnlyChange = (raw: string, setter: (v: string) => void) => {
        setter(raw.replace(/\D/g, ''));
    };

    // Keep current draft across unmount/remount (e.g. closing/reopening panel).
    useEffect(() => {
        lastSeatDraft = { section, row, seat };
        if (typeof window === 'undefined') return;
        try {
            window.localStorage.setItem(SEAT_DRAFT_STORAGE_KEY, JSON.stringify(lastSeatDraft));
        } catch {
            // Ignore quota/privacy mode write failures.
        }
    }, [section, row, seat]);

    useEffect(() => {
        onDraftChange?.({ section, row, seat });
    }, [section, row, seat, onDraftChange]);

    useEffect(() => {
        if (!dragging) return;
        const onMove = (e: PointerEvent) => {
            const { mouseX, mouseY, posX, posY } = dragStartRef.current;
            setPos({ x: posX + (e.clientX - mouseX), y: posY + (e.clientY - mouseY) });
        };
        const onUp = () => setDragging(false);
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
        window.addEventListener('pointercancel', onUp);
        return () => { window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', onUp); window.removeEventListener('pointercancel', onUp); };
    }, [dragging]);

    const requestCloseCu = useCallback(() => {
        if (sheetExiting) return;
        expandCuSheetFromPeek();
        if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            onClose();
            return;
        }
        sheetExitDoneRef.current = false;
        setSheetExiting(true);
    }, [sheetExiting, onClose, expandCuSheetFromPeek]);

    useEffect(() => {
        if (!sheetExiting) return;
        const t = window.setTimeout(() => {
            if (!sheetExitDoneRef.current) {
                sheetExitDoneRef.current = true;
                onClose();
            }
        }, 520);
        return () => window.clearTimeout(t);
    }, [sheetExiting, onClose]);

    /** Ei sisääntuloanimaatiota (reduced motion) → kahva heti käyttöön */
    useEffect(() => {
        if (!isCu) return;
        if (typeof window === 'undefined') return;
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            setSheetEnterDone(true);
        }
    }, [isCu]);

    /** Varmuus jos animationEnd ei laukea (selaimet) */
    useEffect(() => {
        if (!isCu) return;
        if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
            return;
        }
        const t = window.setTimeout(() => {
            setSheetEnterDone((prev) => prev || true);
        }, 520);
        return () => window.clearTimeout(t);
    }, [isCu]);

    /** Hakuchip (Find my seat): avaa paneeli näkyviin riippumatta nykytilasta. */
    useEffect(() => {
        if (!isCu || forceExpandSignal <= 0 || sheetExiting) return;
        expandCuSheetFromPeek();
    }, [isCu, forceExpandSignal, sheetExiting, expandCuSheetFromPeek]);

    const onSheetShellAnimationEnd = (e: React.AnimationEvent<HTMLDivElement>) => {
        if (e.target !== e.currentTarget) return;
        const name = e.animationName || '';
        if (name.includes('cu-seat-sheet-in')) {
            setSheetEnterDone(true);
            return;
        }
        if (sheetExiting && name.includes('cu-seat-sheet-out') && !sheetExitDoneRef.current) {
            sheetExitDoneRef.current = true;
            onClose();
        }
    };

    const onHandlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
        if (!sheetEnterDone || sheetExiting) return;
        e.preventDefault();
        handlePullDraggingRef.current = true;
        setShellPointerActive(true);
        handlePullStartYRef.current = e.clientY;
        handleDragStartedCollapsedRef.current = sheetCollapsed;
        pointerTravelMaxRef.current = 0;
        handlePullPxRef.current = 0;
        setHandlePullPx(0);
        peekPullPxRef.current = 0;
        setPeekPullPx(0);
        e.currentTarget.setPointerCapture(e.pointerId);
    };

    const onHandlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
        if (!handlePullDraggingRef.current || sheetExiting) return;
        const dy = e.clientY - handlePullStartYRef.current;
        pointerTravelMaxRef.current = Math.max(pointerTravelMaxRef.current, Math.abs(dy));
        if (handleDragStartedCollapsedRef.current) {
            const capUp = -collapsedOffsetPx;
            const next = Math.max(capUp, Math.min(0, dy));
            peekPullPxRef.current = next;
            setPeekPullPx(next);
        } else {
            const maxPull = computeMaxExpandedDragPull();
            const next = Math.max(0, Math.min(maxPull, dy));
            handlePullPxRef.current = next;
            setHandlePullPx(next);
        }
    };

    const finishHandlePull = (e: React.PointerEvent<HTMLDivElement>) => {
        if (!handlePullDraggingRef.current) return;
        handlePullDraggingRef.current = false;
        setShellPointerActive(false);
        const travel = pointerTravelMaxRef.current;
        const pullExpanded = handlePullPxRef.current;
        const pullPeek = peekPullPxRef.current;
        handlePullPxRef.current = 0;
        setHandlePullPx(0);
        peekPullPxRef.current = 0;
        setPeekPullPx(0);
        try {
            e.currentTarget.releasePointerCapture(e.pointerId);
        } catch {
            /* ignore */
        }

        const isTap = travel < HANDLE_TAP_MAX_PX;
        if (isTap) {
            if (sheetCollapsed) {
                expandCuSheetFromPeek();
            } else {
                collapseCuSheetToPeek();
            }
            return;
        }

        if (handleDragStartedCollapsedRef.current) {
            if (pullPeek <= -HANDLE_EXPAND_PEEK_UP_PX) {
                expandCuSheetFromPeek();
            }
            return;
        }

        const maxDrag = computeMaxExpandedDragPull();
        /** Vain lähellä max-vetoa suljetaan — ei vahingossa, kahva pysyy tavoitettavissa */
        const closeIfPullPast = maxDrag - Math.max(12, HANDLE_PEEK_OVERSCROLL_PX / 2);

        if (pullExpanded >= closeIfPullPast) {
            requestCloseCu();
        } else if (pullExpanded >= HANDLE_PEEK_PULL_PX) {
            collapseCuSheetToPeek();
        }
    };

    const onHandlePointerCancel = (e: React.PointerEvent<HTMLDivElement>) => {
        handlePullDraggingRef.current = false;
        setShellPointerActive(false);
        handlePullPxRef.current = 0;
        setHandlePullPx(0);
        peekPullPxRef.current = 0;
        setPeekPullPx(0);
        try {
            e.currentTarget.releasePointerCapture(e.pointerId);
        } catch {
            /* ignore */
        }
    };

    const onHandleKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
        if (!sheetEnterDone || sheetExiting) return;
        if (e.key !== 'Enter' && e.key !== ' ') return;
        e.preventDefault();
        if (sheetCollapsed) expandCuSheetFromPeek();
        else collapseCuSheetToPeek();
    };

    const onHeaderPointerDown = (e: React.PointerEvent) => {
        if (isCu) return;
        if ((e.target as HTMLElement).closest('button') || (e.target as HTMLElement).closest('input')) return;
        (e.target as HTMLElement).setPointerCapture(e.pointerId);
        dragStartRef.current = { mouseX: e.clientX, mouseY: e.clientY, posX: pos.x, posY: pos.y };
        setDragging(true);
    };

    const handleGo = () => {
        if (!isComplete) return;
        if (isCu) armCuSeatBtnCooldown();
        onSeatNavigate(buildQuery());
    };

    const fmt = (n: number) => (n < 10 ? n.toFixed(1) : Math.round(n).toString());
    const isMoving = !!movingToSeatId;
    const hasValidRoute = activeSeatRouteId && !activeSeatRouteId.includes(':');

    const hasMeasure = hasValidRoute && routeMeasureEnabled && routeMeasure?.success && (routeMeasure.distanceMetersBase > 0 || (routeMeasure.distanceMetersActual ?? 0) > 0);
    const hasAnyDelta = hasMeasure && (
        ((routeMeasure?.distanceMetersCrowdDelta ?? 0) > 0.05 || (routeMeasure?.estimatedTimeSecondsCrowdDelta ?? 0) > 0.05) ||
        ((routeMeasure?.distanceMetersSoundDelta ?? 0) > 0.05 || (routeMeasure?.estimatedTimeSecondsSoundDelta ?? 0) > 0.05)
    );
    const hasCrowdDelta = (routeMeasure?.distanceMetersCrowdDelta ?? 0) > 0.05 || (routeMeasure?.estimatedTimeSecondsCrowdDelta ?? 0) > 0.05;
    const hasSoundDelta = (routeMeasure?.distanceMetersSoundDelta ?? 0) > 0.05 || (routeMeasure?.estimatedTimeSecondsSoundDelta ?? 0) > 0.05;

    useEffect(() => {
        // In CU mode collapse only after route success is actually confirmed,
        // not right after request dispatch (prevents disappearing panel on errors).
        if (!isCu) return;
        if (!hasValidRoute) return;
        const routeConfirmed = Boolean(routeMeasure?.success) || Boolean(movingToSeatId);
        if (!routeConfirmed) return;
        collapseCuSheetToPeek();
    }, [isCu, hasValidRoute, routeMeasure?.success, movingToSeatId, collapseCuSheetToPeek]);

    const inputStyle: React.CSSProperties = {
        width: '100%', padding: '8px 10px', borderRadius: 6,
        border: '1px solid rgba(255,255,255,0.2)', background: 'rgba(0,0,0,0.3)',
        color: '#fff', fontSize: '0.9rem', boxSizing: 'border-box',
    };
    const labelStyle: React.CSSProperties = {
        fontSize: 11, color: 'rgba(255,255,255,0.6)', marginBottom: 3, fontWeight: 600,
    };

    const bodyClass = isCu ? 'cu-seat-panel__body' : undefined;
    const bodyPad: React.CSSProperties = isCu ? {} : { padding: '12px' };

    const fieldsRowClass = isCu ? 'cu-seat-panel__row' : undefined;
    const fieldsRowStyle: React.CSSProperties = isCu ? {} : { display: 'flex', gap: 8, marginBottom: 8 };

    const fieldWrapClass = isCu ? 'cu-seat-panel__field' : undefined;
    const fieldWrapStyle: React.CSSProperties = isCu ? {} : { flex: 1, minWidth: 0 };
    const seatInputError =
        !!activeSeatRouteId &&
        (activeSeatRouteId.startsWith('not_found:') ||
            activeSeatRouteId.startsWith('not_available:') ||
            activeSeatRouteId.startsWith('unreachable:'));
    const seatStatusText = !activeSeatRouteId
        ? ''
        : activeSeatRouteId.startsWith('not_found:')
          ? `Seat ${activeSeatRouteId.replace('not_found:', '')} does not exist`
          : activeSeatRouteId.startsWith('not_available:')
            ? `Seat ${activeSeatRouteId.replace('not_available:', '')} is not available`
            : activeSeatRouteId.startsWith('unreachable:')
              ? isWheelchair
                  ? `Seat ${activeSeatRouteId.replace('unreachable:', '')} is not available`
                  : `Seat ${activeSeatRouteId.replace('unreachable:', '')} is unreachable — no walkable path found`
              : activeSeatRouteId.includes(':')
                ? 'Seat is not available'
              : `Route to seat ${activeSeatRouteId}`;

    const bodyContent = (
                <div className={bodyClass} style={bodyPad}>
                    <div className={fieldsRowClass} style={fieldsRowStyle}>
                        <div
                            className={isCu ? `cu-seat-panel__field${seatInputError ? ' cu-seat-panel__field--error' : ''}` : fieldWrapClass}
                            style={fieldWrapStyle}
                        >
                            <div className={isCu ? 'cu-seat-panel__field-label' : undefined} style={isCu ? undefined : labelStyle}>
                                Section
                                {isCu && seatInputError ? <span className="cu-seat-panel__field-error-mark" aria-hidden="true">!</span> : null}
                            </div>
                            <input
                                type="text"
                                inputMode="text"
                                autoCapitalize="none"
                                autoCorrect="off"
                                spellCheck={false}
                                autoComplete="off"
                                name="cu-seat-section"
                                placeholder="ex: L"
                                value={section}
                                onChange={(e) => onSectionChange(e.target.value)}
                                onKeyDown={(e) => {
                                    if (e.key === 'Enter') handleGo();
                                }}
                                disabled={!!cuInteractLocked}
                                className={isCu ? `cu-seat-panel__input${seatInputError ? ' cu-seat-panel__input--error' : ''}` : undefined}
                                style={isCu ? undefined : inputStyle}
                            />
                        </div>
                        {!isWheelchair && (
                            <div className={fieldWrapClass} style={fieldWrapStyle}>
                                <div className={isCu ? 'cu-seat-panel__field-label' : undefined} style={isCu ? undefined : labelStyle}>
                                    Row
                                </div>
                                <input
                                    type="text"
                                    inputMode="numeric"
                                    pattern="[0-9]*"
                                    placeholder="ex: 8"
                                    value={row}
                                    onChange={(e) => onDigitsOnlyChange(e.target.value, setRow)}
                                    onKeyDown={(e) => {
                                        if (e.key === 'Enter') handleGo();
                                    }}
                                    disabled={!!cuInteractLocked}
                                    className={isCu ? 'cu-seat-panel__input' : undefined}
                                    style={isCu ? undefined : inputStyle}
                                />
                            </div>
                        )}
                        <div
                            className={isCu ? `cu-seat-panel__field${seatInputError ? ' cu-seat-panel__field--error' : ''}` : fieldWrapClass}
                            style={fieldWrapStyle}
                        >
                            <div className={isCu ? 'cu-seat-panel__field-label' : undefined} style={isCu ? undefined : labelStyle}>
                                Seat
                                {isCu && seatInputError ? <span className="cu-seat-panel__field-error-mark" aria-hidden="true">!</span> : null}
                            </div>
                            <input
                                type="text"
                                inputMode={isWheelchair ? 'text' : 'numeric'}
                                pattern={isWheelchair ? undefined : '[0-9]*'}
                                placeholder={isWheelchair ? 'ex: R1' : 'ex: 14'}
                                value={seat}
                                onChange={(e) => {
                                    if (isWheelchair) {
                                        setSeat(e.target.value.replace(/\s/g, ''));
                                    } else {
                                        onDigitsOnlyChange(e.target.value, setSeat);
                                    }
                                }}
                                onKeyDown={(e) => {
                                    if (e.key === 'Enter') handleGo();
                                }}
                                disabled={!!cuInteractLocked}
                                className={isCu ? `cu-seat-panel__input${seatInputError ? ' cu-seat-panel__input--error' : ''}` : undefined}
                                style={isCu ? undefined : inputStyle}
                            />
                        </div>
                    </div>
                    {isCu && activeSeatRouteId && activeSeatRouteId.includes(':') && (
                        <div className="cu-seat-panel__status cu-seat-panel__status--error cu-seat-panel__status--inline">
                            {seatStatusText}
                        </div>
                    )}
                    <div className={isCu ? 'cu-seat-panel__btn-row' : undefined} style={isCu ? undefined : { display: 'flex', gap: 8, marginBottom: 8 }}>
                        <button
                            type="button"
                            onClick={() => {
                                if (hasValidRoute) {
                                    if (isCu) armCuSeatBtnCooldown();
                                    onSeatNavigate(buildQuery());
                                } else {
                                    handleGo();
                                }
                            }}
                            disabled={(!hasValidRoute && !isComplete) || cuSeatActionsBusy || !!cuInteractLocked}
                            className={
                                isCu
                                    ? `cu-seat-panel__btn ${hasValidRoute ? 'cu-seat-panel__btn--stop' : 'cu-seat-panel__btn--primary'}`
                                    : undefined
                            }
                            style={
                                isCu
                                    ? undefined
                                    : {
                                          flex: 1,
                                          padding: '8px 14px',
                                          borderRadius: 6,
                                          fontWeight: 600,
                                          fontSize: 13,
                                          border: '1px solid rgba(255,255,255,0.3)',
                                          background: hasValidRoute
                                              ? 'rgba(244,67,54,0.4)'
                                              : isComplete
                                                ? 'rgba(76,175,80,0.4)'
                                                : 'rgba(76,175,80,0.15)',
                                          color: hasValidRoute || isComplete ? '#fff' : 'rgba(255,255,255,0.4)',
                                          cursor: hasValidRoute || isComplete ? 'pointer' : 'default',
                                      }
                            }
                        >
                            {isCu && !hasValidRoute ? <CuSeatSignpostIcon /> : null}
                            <span className={isCu ? 'cu-seat-panel__btn-label' : undefined}>
                                {hasValidRoute ? 'Stop' : 'Get directions'}
                            </span>
                        </button>
                        {onSeatTeleport && (
                            <button
                                type="button"
                                onClick={() => {
                                    if (!isComplete) return;
                                    if (isCu) armCuSeatBtnCooldown();
                                    onSeatTeleport(buildQuery());
                                }}
                                disabled={!isComplete || cuSeatActionsBusy || !!cuInteractLocked}
                                className={isCu ? 'cu-seat-panel__btn cu-seat-panel__btn--teleport' : undefined}
                                style={
                                    isCu
                                        ? undefined
                                        : {
                                              flex: 1,
                                              padding: '8px 14px',
                                              borderRadius: 6,
                                              fontWeight: 600,
                                              fontSize: 13,
                                              border: '1px solid rgba(156,39,176,0.5)',
                                              background: isComplete ? 'rgba(156,39,176,0.4)' : 'rgba(156,39,176,0.15)',
                                              color: isComplete ? '#fff' : 'rgba(255,255,255,0.4)',
                                              cursor: isComplete ? 'pointer' : 'default',
                                          }
                                }
                                title="Teleport directly to this seat"
                            >
                                {isCu ? (
                                    <span className="cu-seat-panel__btn-label">Teleport me there</span>
                                ) : (
                                    'Teleport me there'
                                )}
                            </button>
                        )}
                    </div>
                    {activeSeatRouteId && (!isCu || !seatInputError) && (
                        <div
                            className={
                                isCu
                                    ? `cu-seat-panel__status${activeSeatRouteId.includes(':') ? ' cu-seat-panel__status--error' : ''}`
                                    : undefined
                            }
                            style={
                                isCu
                                    ? undefined
                                    : {
                                          fontSize: '0.8rem',
                                          color: activeSeatRouteId.includes(':') ? '#ff6b6b' : 'rgba(255,255,255,0.8)',
                                          marginBottom: 6,
                                      }
                            }
                        >
                            {seatStatusText}
                        </div>
                    )}
                    {hasMeasure && !hideRouteMeasureInPanel && (
                        <div
                            className={isCu ? 'cu-seat-panel__measure' : undefined}
                            style={
                                isCu
                                    ? undefined
                                    : { fontSize: '0.8rem', color: 'rgba(255,255,255,0.7)', marginBottom: 4 }
                            }
                        >
                            <div className={isCu ? 'cu-seat-panel__measure-row' : undefined} style={isCu ? undefined : { display: 'flex', alignItems: 'center', gap: 6 }}>
                                <span>
                                    {fmt(routeMeasure!.distanceMetersBase)} m {'\u00B7'} ~{fmt(routeMeasure!.estimatedTimeSecondsBase)} s
                                </span>
                                {onRefreshRouteMeasure && (
                                    <button
                                        type="button"
                                        onClick={() => {
                                            if (isCu) armCuSeatBtnCooldown();
                                            onRefreshRouteMeasure();
                                        }}
                                        disabled={cuSeatActionsBusy || !!cuInteractLocked}
                                        className={isCu ? 'cu-seat-panel__icon-btn' : undefined}
                                        style={
                                            isCu
                                                ? undefined
                                                : {
                                                      background: 'none',
                                                      border: 'none',
                                                      color: 'rgba(255,255,255,0.7)',
                                                      cursor: 'pointer',
                                                      fontSize: 14,
                                                  }
                                        }
                                        title="Recalculate"
                                    >
                                        {'\u21BB'}
                                    </button>
                                )}
                            </div>
                            {hasAnyDelta && (
                                <div
                                    style={
                                        isCu
                                            ? { fontSize: 12, color: 'rgba(53, 26, 132, 0.5)', marginTop: 4 }
                                            : { fontSize: '0.75rem', color: 'rgba(255,255,255,0.5)', marginTop: 2 }
                                    }
                                >
                                    (
                                    {[
                                        hasCrowdDelta
                                            ? `crowd: +${fmt(routeMeasure!.distanceMetersCrowdDelta!)} m, +${fmt(routeMeasure!.estimatedTimeSecondsCrowdDelta!)} s`
                                            : null,
                                        hasSoundDelta
                                            ? `sound: +${fmt(routeMeasure!.distanceMetersSoundDelta!)} m, +${fmt(routeMeasure!.estimatedTimeSecondsSoundDelta!)} s`
                                            : null,
                                    ]
                                        .filter(Boolean)
                                        .join(', ')}
                                    )
                                </div>
                            )}
                        </div>
                    )}
                    {!isCu && (
                        <>
                            <label
                                style={{
                                    display: 'flex',
                                    alignItems: 'center',
                                    gap: 6,
                                    marginTop: 6,
                                    marginBottom: 4,
                                    cursor: 'pointer',
                                    fontSize: 11,
                                    color: 'rgba(255,255,255,0.6)',
                                }}
                            >
                                <input
                                    type="checkbox"
                                    checked={useWaypoints}
                                    onChange={() => setUseWaypoints(!useWaypoints)}
                                    style={{ accentColor: '#4caf50' }}
                                />
                                Use corridor waypoints
                            </label>
                            <div
                                style={{
                                    display: 'flex',
                                    gap: 6,
                                    marginBottom: hasValidRoute ? 4 : 0,
                                    marginTop: 4,
                                }}
                            >
                                <button
                                    type="button"
                                    onClick={onAvoidCrowdsToggle}
                                    style={{
                                        flex: 1,
                                        padding: '5px 8px',
                                        borderRadius: 6,
                                        fontSize: 11,
                                        fontWeight: 600,
                                        cursor: 'pointer',
                                        border: avoidCrowds ? '1px solid rgba(255,152,0,0.6)' : '1px solid rgba(255,255,255,0.2)',
                                        background: avoidCrowds ? 'rgba(255,152,0,0.25)' : 'rgba(255,255,255,0.08)',
                                        color: avoidCrowds ? '#ffcc80' : 'rgba(255,255,255,0.6)',
                                    }}
                                    title={
                                        avoidCrowds
                                            ? 'Disable crowd avoidance (reset camera area costs to 1)'
                                            : `Enable crowd avoidance (set camera area costs to ${PRESET_COST_VALUE})`
                                    }
                                >
                                    {avoidCrowds ? '\u2713 Avoid crowds' : 'Avoid crowds'}
                                </button>
                                <button
                                    type="button"
                                    onClick={onAvoidNoiseToggle}
                                    style={{
                                        flex: 1,
                                        padding: '5px 8px',
                                        borderRadius: 6,
                                        fontSize: 11,
                                        fontWeight: 600,
                                        cursor: 'pointer',
                                        border: avoidNoise ? '1px solid rgba(33,150,243,0.6)' : '1px solid rgba(255,255,255,0.2)',
                                        background: avoidNoise ? 'rgba(33,150,243,0.25)' : 'rgba(255,255,255,0.08)',
                                        color: avoidNoise ? '#90caf9' : 'rgba(255,255,255,0.6)',
                                    }}
                                    title={
                                        avoidNoise
                                            ? 'Disable noise avoidance (reset sound area costs to 1)'
                                            : `Enable noise avoidance (set sound area costs to ${PRESET_COST_VALUE})`
                                    }
                                >
                                    {avoidNoise ? '\u2713 Avoid noise' : 'Avoid noise'}
                                </button>
                            </div>
                        </>
                    )}
                    {hasValidRoute && !isCu && (
                        <button
                            type="button"
                            onClick={() => {
                                if (isCu) armCuSeatBtnCooldown();
                                if (isMoving) onSeatMoveStop();
                                else onSeatMoveStart();
                            }}
                            disabled={cuSeatActionsBusy || !!cuInteractLocked}
                            className={
                                isCu
                                    ? `cu-seat-panel__move-btn ${isMoving ? 'cu-seat-panel__move-btn--stop' : 'cu-seat-panel__move-btn--go'}`
                                    : undefined
                            }
                            style={
                                isCu
                                    ? undefined
                                    : {
                                          marginTop: 8,
                                          width: '100%',
                                          padding: '8px 12px',
                                          borderRadius: 8,
                                          border: 'none',
                                          cursor: 'pointer',
                                          fontSize: 13,
                                          fontWeight: 600,
                                          color: '#fff',
                                          background: isMoving ? 'rgba(244,67,54,0.7)' : 'rgba(76,175,80,0.7)',
                                      }
                            }
                        >
                            {isMoving ? '\u23F9 Stop moving' : `\uD83D\uDEB6 Move to seat ${activeSeatRouteId}`}
                        </button>
                    )}
                </div>
    );

    if (isCu) {
        const reduceMotion =
            typeof window !== 'undefined' &&
            window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        /** Älä ylikirjoita CSS sisääntuloanimaatiota ennen kuin se on valmis (tai reduced motion). */
        const cuSheetShellTY = sheetCollapsed ? collapsedOffsetPx + peekPullPx : handlePullPx;
        const cuSheetShellStyle: React.CSSProperties | undefined =
            sheetExiting
                ? undefined
                : sheetEnterDone || reduceMotion
                  ? {
                        transform: `translate3d(0, ${cuSheetShellTY}px, 0)`,
                        transition:
                            shellPointerActive || reduceMotion
                                ? 'none'
                                : 'transform 0.32s cubic-bezier(0.32, 0.72, 0, 1)',
                    }
                  : undefined;

        return (
            <div
                className={`cu-seat-panel__dock${sheetExiting ? ' cu-seat-panel__dock--exiting' : ''}`}
                aria-label="Find my seat"
            >
                <div
                    ref={sheetShellRef}
                    className={`cu-seat-panel__sheet-shell${sheetExiting ? ' cu-seat-panel__sheet-shell--exiting' : ''}`}
                    style={cuSheetShellStyle}
                    onAnimationEnd={onSheetShellAnimationEnd}
                >
                    <div
                        className={`cu-seat-panel__card cu-seat-panel__card--sheet${onNavmeshModeChange ? ' cu-seat-panel__card--with-navmesh-tabs' : ''}`}
                    >
                        <div
                            ref={handlebarHitRef}
                            className={`cu-seat-panel__handlebar-hit${sheetEnterDone ? '' : ' cu-seat-panel__handlebar-hit--inactive'}`}
                            role="button"
                            tabIndex={sheetEnterDone ? 0 : -1}
                            aria-expanded={!sheetCollapsed}
                            aria-label={sheetCollapsed ? 'Laajenna paneeli' : 'Pienennä paneeli alareunaan'}
                            onPointerDown={onHandlePointerDown}
                            onPointerMove={onHandlePointerMove}
                            onPointerUp={finishHandlePull}
                            onPointerCancel={onHandlePointerCancel}
                            onKeyDown={onHandleKeyDown}
                        >
                            <span className="cu-seat-panel__handlebar-pill" aria-hidden="true" />
                        </div>
                        <div className="cu-seat-panel__header">
                            <h2 className="cu-seat-panel__title">Find my seat</h2>
                            <button
                                type="button"
                                onClick={requestCloseCu}
                                className="cu-seat-panel__close"
                                aria-label="Close"
                            >
                                <img
                                    src={cuSeatPanelCloseSvg}
                                    alt=""
                                    className="cu-seat-panel__close-icon"
                                    width={23}
                                    height={23}
                                    draggable={false}
                                />
                            </button>
                        </div>
                        {onNavmeshModeChange && (
                            <div
                                className="cu-seat-panel__mode-tabs"
                                role="tablist"
                                aria-label="Navigation view mode"
                                aria-busy={navmeshBaking || cuModeSwitchBusy}
                            >
                                <button
                                    type="button"
                                    role="tab"
                                    id="cu-seat-mode-standard"
                                    aria-selected={cuTabMode === 'walking'}
                                    disabled={navmeshBaking || cuModeSwitchBusy}
                                    aria-disabled={navmeshBaking || cuModeSwitchBusy}
                                    className={`cu-seat-panel__mode-tab${cuTabMode === 'walking' ? ' cu-seat-panel__mode-tab--active' : ''}`}
                                    onClick={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        selectCuNavmeshTab('walking');
                                    }}
                                >
                                    <img
                                        src={modeWalkIcon}
                                        alt=""
                                        className="cu-seat-panel__mode-tab-icon"
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        aria-hidden={true}
                                    />
                                    By foot
                                </button>
                                <button
                                    type="button"
                                    role="tab"
                                    id="cu-seat-mode-wheelchair"
                                    aria-selected={cuTabMode === 'wheelchair'}
                                    disabled={navmeshBaking || cuModeSwitchBusy}
                                    aria-disabled={navmeshBaking || cuModeSwitchBusy}
                                    className={`cu-seat-panel__mode-tab${cuTabMode === 'wheelchair' ? ' cu-seat-panel__mode-tab--active' : ''}`}
                                    onClick={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        selectCuNavmeshTab('wheelchair');
                                    }}
                                >
                                    <img
                                        src={modeWheelchairIcon}
                                        alt=""
                                        className="cu-seat-panel__mode-tab-icon"
                                        width={20}
                                        height={20}
                                        draggable={false}
                                        aria-hidden={true}
                                    />
                                    Wheelchair
                                </button>
                            </div>
                        )}
                        <div
                            className={`cu-seat-panel__body-wrap${cuInteractLocked ? ' cu-seat-panel__body-wrap--locked' : ''}`}
                            aria-disabled={cuInteractLocked ? true : undefined}
                        >
                            {bodyContent}
                        </div>
                    </div>
                </div>
            </div>
        );
    }

    return (
        <div
            style={{
                position: 'absolute',
                left: pos.x,
                top: pos.y,
                zIndex: 1100,
                width: 320,
            }}
        >
            <div
                style={{
                    background: 'rgba(0,0,0,0.75)',
                    borderRadius: 10,
                    color: '#fff',
                    fontSize: 13,
                    backdropFilter: 'blur(12px)',
                    border: '1px solid rgba(255,255,255,0.2)',
                    boxShadow: '0 4px 20px rgba(0,0,0,0.4)',
                    overflow: 'hidden',
                }}
            >
                <div
                    role="button"
                    tabIndex={0}
                    onPointerDown={onHeaderPointerDown}
                    style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '10px 12px',
                        borderBottom: '1px solid rgba(255,255,255,0.1)',
                        cursor: dragging ? 'grabbing' : 'grab',
                        userSelect: 'none',
                        touchAction: 'none',
                    }}
                    title="Drag to move"
                >
                    <strong>Find my seat</strong>
                    <button
                        type="button"
                        onClick={onClose}
                        style={{
                            background: 'none',
                            border: 'none',
                            color: 'rgba(255,255,255,0.7)',
                            cursor: 'pointer',
                            fontSize: 18,
                            padding: '0 4px',
                        }}
                    >
                        {'\u00D7'}
                    </button>
                </div>
                {bodyContent}
            </div>
        </div>
    );
};

export default SeatNavigateWidget;
