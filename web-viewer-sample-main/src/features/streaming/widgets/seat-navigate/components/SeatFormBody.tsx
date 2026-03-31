import React from 'react';
import { RouteMeasure } from '../../../streamConstants';
import SignpostIcon from '../icons/SignpostIcon';
import RouteMeasureDisplay from './RouteMeasureDisplay';

interface SeatFormBodyProps {
    isCu: boolean;
    isWheelchair: boolean;
    section: string;
    row: string;
    seat: string;
    onSectionChange: (raw: string) => void;
    onRowChange: (raw: string) => void;
    onSeatChange: (raw: string) => void;
    onEnterSubmit: () => void;
    disabled: boolean;
    seatInputError: boolean;
    seatStatusText: string;
    activeSeatRouteId: string | null;
    hasValidRoute: boolean;
    isComplete: boolean;
    onGetDirectionsOrStop: () => void;
    onTeleport?: () => void;
    actionsBusy: boolean;
    routeMeasure?: RouteMeasure;
    hasMeasure: boolean;
    hideRouteMeasureInPanel: boolean;
    onRefreshRouteMeasure?: () => void;
    onArmCooldown: () => void;
}

const SeatFormBody: React.FC<SeatFormBodyProps> = ({
    isCu,
    isWheelchair,
    section,
    row,
    seat,
    onSectionChange,
    onRowChange,
    onSeatChange,
    onEnterSubmit,
    disabled,
    seatInputError,
    seatStatusText,
    activeSeatRouteId,
    hasValidRoute,
    isComplete,
    onGetDirectionsOrStop,
    onTeleport,
    actionsBusy,
    routeMeasure,
    hasMeasure,
    hideRouteMeasureInPanel,
    onRefreshRouteMeasure,
    onArmCooldown,
}) => {
    const bodyClass = isCu ? 'cu-seat-panel__body' : 'seat-panel-default__body';
    const fieldsRowClass = isCu ? 'cu-seat-panel__row' : 'seat-panel-default__row';
    const fieldWrapClass = isCu ? 'cu-seat-panel__field' : 'seat-panel-default__field';

    const handleKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter') onEnterSubmit();
    };

    return (
        <div className={bodyClass}>
            <div className={fieldsRowClass}>
                <div
                    className={
                        isCu
                            ? `cu-seat-panel__field${seatInputError ? ' cu-seat-panel__field--error' : ''}`
                            : fieldWrapClass
                    }
                >
                    <div className={isCu ? 'cu-seat-panel__field-label' : 'seat-panel-default__field-label'}>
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
                        onKeyDown={handleKeyDown}
                        disabled={disabled}
                        className={isCu ? `cu-seat-panel__input${seatInputError ? ' cu-seat-panel__input--error' : ''}` : 'seat-panel-default__input'}
                    />
                </div>
                {!isWheelchair && (
                    <div className={fieldWrapClass}>
                        <div className={isCu ? 'cu-seat-panel__field-label' : 'seat-panel-default__field-label'}>
                            Row
                        </div>
                        <input
                            type="text"
                            inputMode="numeric"
                            pattern="[0-9]*"
                            placeholder="ex: 8"
                            value={row}
                            onChange={(e) => onRowChange(e.target.value)}
                            onKeyDown={handleKeyDown}
                            disabled={disabled}
                            className={isCu ? 'cu-seat-panel__input' : 'seat-panel-default__input'}
                        />
                    </div>
                )}
                <div
                    className={
                        isCu
                            ? `cu-seat-panel__field${seatInputError ? ' cu-seat-panel__field--error' : ''}`
                            : fieldWrapClass
                    }
                >
                    <div className={isCu ? 'cu-seat-panel__field-label' : 'seat-panel-default__field-label'}>
                        Seat
                        {isCu && seatInputError ? <span className="cu-seat-panel__field-error-mark" aria-hidden="true">!</span> : null}
                    </div>
                    <input
                        type="text"
                        inputMode={isWheelchair ? 'text' : 'numeric'}
                        pattern={isWheelchair ? undefined : '[0-9]*'}
                        placeholder={isWheelchair ? 'ex: R1' : 'ex: 14'}
                        value={seat}
                        onChange={(e) => onSeatChange(e.target.value)}
                        onKeyDown={handleKeyDown}
                        disabled={disabled}
                        className={isCu ? `cu-seat-panel__input${seatInputError ? ' cu-seat-panel__input--error' : ''}` : 'seat-panel-default__input'}
                    />
                </div>
            </div>

            {isCu && activeSeatRouteId && activeSeatRouteId.includes(':') && (
                <div className="cu-seat-panel__status cu-seat-panel__status--error cu-seat-panel__status--inline">
                    {seatStatusText}
                </div>
            )}

            <div className={isCu ? 'cu-seat-panel__btn-row' : 'seat-panel-default__btn-row'}>
                <button
                    type="button"
                    onClick={onGetDirectionsOrStop}
                    disabled={(!hasValidRoute && !isComplete) || actionsBusy}
                    className={
                        isCu
                            ? `cu-seat-panel__btn ${hasValidRoute ? 'cu-seat-panel__btn--stop' : 'cu-seat-panel__btn--primary'}`
                            : `seat-panel-default__btn ${hasValidRoute ? 'seat-panel-default__btn--stop' : 'seat-panel-default__btn--go'}`
                    }
                >
                    {isCu && !hasValidRoute ? <SignpostIcon /> : null}
                    <span className={isCu ? 'cu-seat-panel__btn-label' : undefined}>
                        {hasValidRoute ? 'Stop' : 'Get directions'}
                    </span>
                </button>
                {onTeleport && (
                    <button
                        type="button"
                        onClick={onTeleport}
                        disabled={!isComplete || actionsBusy}
                        className={isCu ? 'cu-seat-panel__btn cu-seat-panel__btn--teleport' : 'seat-panel-default__btn seat-panel-default__btn--teleport'}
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
                            : `seat-panel-default__status${activeSeatRouteId.includes(':') ? ' seat-panel-default__status--error' : ''}`
                    }
                >
                    {seatStatusText}
                </div>
            )}

            {hasMeasure && !hideRouteMeasureInPanel && routeMeasure && (
                <RouteMeasureDisplay
                    isCu={isCu}
                    routeMeasure={routeMeasure}
                    onRefresh={onRefreshRouteMeasure}
                    refreshDisabled={actionsBusy}
                    onArmCooldown={onArmCooldown}
                />
            )}
        </div>
    );
};

export default SeatFormBody;
