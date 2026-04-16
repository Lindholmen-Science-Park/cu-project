import React, { useCallback, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useEnvironment, useNavigation } from '../contexts';
import { beginViewTransition, subscribeViewTransitionKitReady } from '../viewTransition';
import arrowLeftUrl from './directions-icons/arrow-left.svg';
import closeUrl from './directions-icons/close.svg';
import personWalkUrl from './directions-icons/person-walk.svg';
import wheelchairUrl from './directions-icons/wheelchair.svg';
import gearUrl from './directions-icons/gear.svg';
import userLocationUrl from './directions-icons/user-location.svg';
import flagPennantUrl from './directions-icons/flag-pennant.svg';
import swapVertUrl from './directions-icons/swap-vert.svg';
import navigationUrl from './directions-icons/navigation.svg';
import './MapMarkerDirectionsPanel.css';

/**
 * Map-marker POI “Get directions” — route preview on the map + Directions sheet (before Start navigation).
 */
const MapMarkerDirectionsPanel: React.FC = () => {
    const { t } = useTranslation();
    const env = useEnvironment();
    const nav = useNavigation();
    const pendingStartRef = useRef(false);

    const preview = nav.mapMarkerDirectionsPreview;
    const visible = !!preview && !nav.movingToRestroomId;

    const destinationLabel = preview?.displayLabel || nav.restroomRouteDisplayLabel || t('search.findToilet');
    const [travelMode, setTravelMode] = useState<'foot' | 'wheelchair'>('foot');
    const [swapped, setSwapped] = useState(false);

    const dismiss = useCallback(() => {
        nav.clearRestroomRouteState();
    }, [nav]);

    const onStartNavigation = useCallback(() => {
        const startMove = () => {
            pendingStartRef.current = false;
            nav.handleRestroomMoveStart();
        };

        if (env.currentCamera === 'bird_eye') {
            pendingStartRef.current = true;
            const unsub = subscribeViewTransitionKitReady(() => {
                unsub();
                if (!pendingStartRef.current) return;
                pendingStartRef.current = false;
                startMove();
            });
            beginViewTransition({
                message: t('streaming.enteringFirstPerson'),
                onFadeOutComplete: () => {
                    env.handleCameraChange('first_person');
                },
            });
            return;
        }

        startMove();
    }, [env, nav, t]);

    const toggleSwap = useCallback(() => {
        setSwapped((s) => !s);
    }, []);

    if (!visible) return null;

    const startText = t('search.directionsCurrentPosition');
    const endText = destinationLabel;
    const topLabel = swapped ? endText : startText;
    const bottomLabel = swapped ? startText : endText;
    const topIcon = swapped ? flagPennantUrl : userLocationUrl;
    const bottomIcon = swapped ? userLocationUrl : flagPennantUrl;

    return (
        <div
            className="map-marker-directions"
            role="dialog"
            aria-modal="true"
            aria-labelledby="map-marker-directions-title"
        >
            <button
                type="button"
                className="map-marker-directions__backdrop"
                aria-label={t('people.closePanel')}
                onClick={dismiss}
            />
            <div className="map-marker-directions__sheet">
                <div className="map-marker-directions__handle" aria-hidden />
                <div className="map-marker-directions__toolbar">
                    <button
                        type="button"
                        className="map-marker-directions__icon-btn"
                        onClick={dismiss}
                        aria-label={t('search.directionsBack')}
                    >
                        <img src={arrowLeftUrl} alt="" width={23} height={23} draggable={false} />
                    </button>
                    <h2 id="map-marker-directions-title" className="map-marker-directions__title">
                        {t('search.directionsTitle')}
                    </h2>
                    <button
                        type="button"
                        className="map-marker-directions__icon-btn"
                        onClick={dismiss}
                        aria-label={t('people.closePanel')}
                    >
                        <img src={closeUrl} alt="" width={23} height={23} draggable={false} />
                    </button>
                </div>

                <div className="map-marker-directions__card">
                    <div className="map-marker-directions__tabs">
                        <div className="map-marker-directions__tabs-travel">
                            <button
                                type="button"
                                className={`map-marker-directions__tab${travelMode === 'foot' ? ' map-marker-directions__tab--active' : ''}`}
                                onClick={() => setTravelMode('foot')}
                            >
                                <img src={personWalkUrl} alt="" width={20} height={20} draggable={false} />
                                <span>{t('search.directionsByFoot')}</span>
                            </button>
                            <button
                                type="button"
                                className={`map-marker-directions__tab${travelMode === 'wheelchair' ? ' map-marker-directions__tab--active' : ''}`}
                                onClick={() => setTravelMode('wheelchair')}
                            >
                                <img src={wheelchairUrl} alt="" width={20} height={20} draggable={false} />
                                <span>{t('search.directionsWheelchair')}</span>
                            </button>
                        </div>
                        <button
                            type="button"
                            className="map-marker-directions__tab map-marker-directions__tab--settings"
                            aria-label={t('search.directionsSettings')}
                        >
                            <img src={gearUrl} alt="" width={16} height={16} draggable={false} />
                        </button>
                    </div>

                    <div className="map-marker-directions__route-block">
                        <div className="map-marker-directions__route-col" aria-hidden>
                            <img
                                className="map-marker-directions__route-icon"
                                src={topIcon}
                                alt=""
                                width={22}
                                height={22}
                                draggable={false}
                            />
                            <div className="map-marker-directions__route-dots">
                                <span className="map-marker-directions__route-dot" />
                                <span className="map-marker-directions__route-dot" />
                                <span className="map-marker-directions__route-dot" />
                                <span className="map-marker-directions__route-dot" />
                            </div>
                            <img
                                className="map-marker-directions__route-icon"
                                src={bottomIcon}
                                alt=""
                                width={22}
                                height={22}
                                draggable={false}
                            />
                        </div>
                        <div className="map-marker-directions__route-inputs">
                            <div className="map-marker-directions__route-inputs-inner">
                                <div className="map-marker-directions__field">
                                    <span className="map-marker-directions__field-text">{topLabel}</span>
                                </div>
                                <div className="map-marker-directions__field">
                                    <span className="map-marker-directions__field-text">{bottomLabel}</span>
                                </div>
                            </div>
                        </div>
                        <button
                            type="button"
                            className="map-marker-directions__swap"
                            onClick={toggleSwap}
                            aria-label={t('search.directionsSwapStartEnd')}
                        >
                            <img
                                src={swapVertUrl}
                                alt=""
                                className="map-marker-directions__swap-icon"
                                draggable={false}
                            />
                        </button>
                    </div>

                    <button type="button" className="map-marker-directions__start-btn" onClick={onStartNavigation}>
                        <img src={navigationUrl} alt="" width={22} height={22} draggable={false} />
                        <span className="map-marker-directions__start-btn-label">{t('search.directionsStartNavigation')}</span>
                    </button>
                </div>
            </div>
        </div>
    );
};

export default MapMarkerDirectionsPanel;
