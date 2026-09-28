import { useEffect, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  formatGateCalibReport,
  IDENTITY_GATE_CALIB,
  type GateCalib,
  type GateCalibPivot,
} from '../../services/gateCalib';
import { nearestGateNodeForPose, GATE_GRAPH_LEGEND } from '../../services/gateGraph';
import {
  gateFloorBand,
  isGateGraphModel,
  worldYToRh2000,
  type GateDebugProbe,
  type GateFloorBand,
  type GateGraphModel,
  type GatePoint,
} from '../../services/gateWayfinding';
import { lonLatToUsdXz, headingDeltaDeg, usdXzHeadingDeg } from '../../services/worldToWgs84';
import type { PlayerPose, WalkingRoute } from './routeTypes';

type GateDebugPanelProps = {
  playerPose: PlayerPose;
  route: WalkingRoute | null;
  calib: GateCalib;
  onCalibChange: (calib: GateCalib) => void;
  model: GateGraphModel;
  onModelChange: (model: GateGraphModel) => void;
  showGraph: boolean;
  onShowGraphChange: (show: boolean) => void;
};

function fmt(value: number | undefined, digits: number): string {
  return Number.isFinite(value) ? Number(value).toFixed(digits) : '—';
}

function floorKey(band: GateFloorBand | null): string {
  return band ? `debug.gate.floor.${band}` : 'debug.gate.floor.unknown';
}

function Row({ label, value, warn = false }: { label: string; value: string; warn?: boolean }) {
  return (
    <div className={`gate-debug__row${warn ? ' gate-debug__row--warn' : ''}`}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function pointLine(
  t: (key: string, opts?: Record<string, unknown>) => string,
  point: GatePoint,
): string {
  const band = t(floorKey(gateFloorBand(point.rh2000)));
  return `${point.lon.toFixed(6)}, ${point.lat.toFixed(6)} · z=${fmt(point.rh2000, 2)} (${band})`;
}

function snapLine(
  t: (key: string, opts?: Record<string, unknown>) => string,
  probe: GateDebugProbe['resolveStart'],
): string {
  if (!probe) return t('debug.gate.noSnap');
  const dist = Number.isFinite(probe.distanceM) ? `${fmt(probe.distanceM, 1)} m` : '—';
  return `#${probe.node} · ${t('debug.gate.level')} ${fmt(probe.level, 0)} · ${dist}`;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function CalibSlider({
  id,
  label,
  value,
  min,
  max,
  step,
  unit,
  onChange,
}: {
  id: string;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit: string;
  onChange: (value: number) => void;
}) {
  const numberId = `${id}-num`;
  return (
    <div className="gate-debug__control">
      <div className="gate-debug__control-head">
        <label htmlFor={id}>{label}</label>
        <div className="gate-debug__control-value">
          <input
            id={numberId}
            className="gate-debug__number"
            type="number"
            min={min}
            max={max}
            step={step}
            value={value}
            aria-label={label}
            onChange={(event) => {
              const next = Number(event.target.value);
              if (!Number.isFinite(next)) return;
              onChange(clamp(next, min, max));
            }}
          />
          <span aria-hidden="true">{unit.trim()}</span>
        </div>
      </div>
      <input
        id={id}
        className="gate-debug__range"
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-valuetext={`${value} ${unit.trim()}`}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </div>
  );
}

export function GateDebugPanel({
  playerPose,
  route,
  calib,
  onCalibChange,
  model,
  onModelChange,
  showGraph,
  onShowGraphChange,
}: GateDebugPanelProps) {
  const { t } = useTranslation();
  const titleId = useId();
  const bodyId = useId();
  const yawId = useId();
  const eastId = useId();
  const northId = useId();
  const yId = useId();
  const pivotId = useId();
  const modelId = useId();
  const graphId = useId();
  const [open, setOpen] = useState(true);
  const [copyStatus, setCopyStatus] = useState('');
  const [nearest, setNearest] = useState<{ id: string; distanceM: number } | null>(null);
  const xz = lonLatToUsdXz(playerPose.lon, playerPose.lat);
  const playerY = playerPose.worldY;
  useEffect(() => {
    let cancelled = false;
    const playerWorld = {
      x: xz.x * 0.01,
      y: (Number.isFinite(playerY) ? Number(playerY) : 0) * 0.01,
      z: xz.z * 0.01,
    };
    const timer = window.setTimeout(() => {
      void nearestGateNodeForPose(model, playerWorld, calib, route).then((next) => {
        if (!cancelled) setNearest(next);
      });
    }, 80);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [calib, model, playerY, route, xz.x, xz.z]);
  const sentZ = worldYToRh2000(playerY);
  const sentBand = gateFloorBand(sentZ);
  const debug = route?.gateDebug;
  const gateFirstY = debug?.firstWorldYCm;
  const startJumpCm =
    Number.isFinite(playerY) && Number.isFinite(gateFirstY)
      ? Number(playerY) - Number(gateFirstY)
      : NaN;
  const jumpWarn = Number.isFinite(startJumpCm) && Math.abs(startJumpCm) >= 150;
  const destXz = debug ? lonLatToUsdXz(debug.requestDest.lon, debug.requestDest.lat) : null;
  const startXz = debug ? lonLatToUsdXz(debug.requestStart.lon, debug.requestStart.lat) : null;
  const lastCoord = route?.coordinates[route.coordinates.length - 1];
  const lastXz = lastCoord ? lonLatToUsdXz(lastCoord[0], lastCoord[1]) : null;
  const destGapM =
    destXz && lastXz
      ? Math.hypot((destXz.x - lastXz.x) * 0.01, (destXz.z - lastXz.z) * 0.01)
      : NaN;
  const twinHeading = startXz && destXz ? usdXzHeadingDeg(startXz, destXz) : Number.NaN;
  const pathFromCoord = route && route.coordinates.length > 2 ? route.coordinates[1] : route?.coordinates[0];
  const pathFromXz = pathFromCoord ? lonLatToUsdXz(pathFromCoord[0], pathFromCoord[1]) : null;
  const pathHeading = pathFromXz && lastXz ? usdXzHeadingDeg(pathFromXz, lastXz) : Number.NaN;
  const headingDelta =
    Number.isFinite(twinHeading) && Number.isFinite(pathHeading)
      ? headingDeltaDeg(twinHeading, pathHeading)
      : Number.NaN;
  const headingWarn = Number.isFinite(headingDelta) && Math.abs(headingDelta) >= 8;
  const destWarn = Number.isFinite(destGapM) && destGapM >= 3;
  const report = formatGateCalibReport(calib, {
    destGapM: Number.isFinite(destGapM) ? destGapM : undefined,
    headingDeltaDeg: Number.isFinite(headingDelta) ? headingDelta : undefined,
    startJumpCm: Number.isFinite(startJumpCm) ? startJumpCm : undefined,
    model,
    drawSource: debug?.drawSource,
    startNodeUsed: debug?.startNodeUsed,
    endNodeUsed: debug?.endNodeUsed,
  });

  const patch = (partial: Partial<GateCalib>) => onCalibChange({ ...calib, ...partial });

  const copyReport = async () => {
    try {
      await navigator.clipboard.writeText(report);
      setCopyStatus(t('debug.gate.copied'));
    } catch {
      setCopyStatus(t('debug.gate.copyFailed'));
    }
  };

  return (
    <aside className="gate-debug" aria-labelledby={titleId}>
      <div className="gate-debug__toolbar">
        <h2 id={titleId} className="gate-debug__title">
          {t('debug.gate.title')}
        </h2>
        <button
          type="button"
          className="text-button text-button--on-light gate-debug__toggle"
          aria-expanded={open}
          aria-controls={bodyId}
          onClick={() => setOpen((current) => !current)}
        >
          {open ? t('debug.gate.hide') : t('debug.gate.show')}
        </button>
      </div>
      <div id={bodyId} className="gate-debug__body" hidden={!open}>
        <section className="gate-debug__section">
          <h3>{t('debug.gate.calib')}</h3>
          <p className="gate-debug__hint">{t('debug.gate.calibHint')}</p>
          <div className="gate-debug__control">
            <label htmlFor={modelId}>{t('debug.gate.model')}</label>
            <select
              id={modelId}
              className="settings-select gate-debug__select"
              value={model}
              onChange={(event) => {
                const next = event.target.value;
                if (isGateGraphModel(next)) onModelChange(next);
              }}
            >
              <option value="enriched">{t('debug.gate.modelEnriched')}</option>
              <option value="original">{t('debug.gate.modelOriginal')}</option>
            </select>
          </div>
          <div className="gate-debug__check">
            <input
              id={graphId}
              type="checkbox"
              checked={showGraph}
              onChange={(event) => onShowGraphChange(event.target.checked)}
            />
            <label htmlFor={graphId}>{t('debug.gate.graphShow')}</label>
          </div>
          <ul className="gate-debug__legend" aria-label={t('debug.gate.graphLegend')}>
            {GATE_GRAPH_LEGEND.map((item) => (
              <li key={item.key}>
                <span className="gate-debug__swatch" style={{ background: item.color }} aria-hidden="true" />
                {t(`debug.gate.legend.${item.key}`)}
              </li>
            ))}
          </ul>
          <p className="gate-debug__hint">{t('debug.gate.graphHint')}</p>
          <div className="gate-debug__control">
            <label htmlFor={pivotId}>{t('debug.gate.pivot')}</label>
            <select
              id={pivotId}
              className="settings-select gate-debug__select"
              value={calib.pivot}
              onChange={(event) => patch({ pivot: event.target.value as GateCalibPivot })}
            >
              <option value="start">{t('debug.gate.pivotStart')}</option>
              <option value="venue">{t('debug.gate.pivotVenue')}</option>
              <option value="origin">{t('debug.gate.pivotOrigin')}</option>
            </select>
          </div>
          <CalibSlider
            id={yawId}
            label={t('debug.gate.yaw')}
            value={calib.yawCwDeg}
            min={-180}
            max={180}
            step={0.5}
            unit="°"
            onChange={(yawCwDeg) => patch({ yawCwDeg })}
          />
          <CalibSlider
            id={eastId}
            label={t('debug.gate.east')}
            value={calib.eastM}
            min={-40}
            max={40}
            step={0.1}
            unit=" m"
            onChange={(eastM) => patch({ eastM })}
          />
          <CalibSlider
            id={northId}
            label={t('debug.gate.north')}
            value={calib.northM}
            min={-40}
            max={40}
            step={0.1}
            unit=" m"
            onChange={(northM) => patch({ northM })}
          />
          <CalibSlider
            id={yId}
            label={t('debug.gate.liftY')}
            value={calib.yCm}
            min={-2000}
            max={2000}
            step={10}
            unit=" cm"
            onChange={(yCm) => patch({ yCm })}
          />
          <div className="gate-debug__actions">
            <button type="button" className="text-button text-button--on-light" onClick={() => onCalibChange(IDENTITY_GATE_CALIB)}>
              {t('debug.gate.reset')}
            </button>
            <button type="button" className="text-button text-button--on-light" onClick={() => void copyReport()}>
              {t('debug.gate.copy')}
            </button>
          </div>
          {copyStatus ? (
            <p className="gate-debug__copy-status" role="status" aria-live="polite">
              {copyStatus}
            </p>
          ) : null}
          <pre className="gate-debug__report">{report}</pre>
        </section>
        <section className="gate-debug__section">
          <h3>{t('debug.gate.you')}</h3>
          <dl>
            <Row label={t('debug.gate.lonLat')} value={`${fmt(playerPose.lon, 6)}, ${fmt(playerPose.lat, 6)}`} />
            <Row label={t('debug.gate.usdXz')} value={`${fmt(xz.x, 1)}, ${fmt(xz.z, 1)}`} />
            <Row
              label={t('debug.gate.worldY')}
              value={`${fmt(playerY, 1)} cm (${fmt(Number(playerY) * 0.01, 2)} m)`}
            />
            <Row label={t('debug.gate.wouldSendZ')} value={`${fmt(sentZ, 2)} (${t(floorKey(sentBand))})`} />
            <Row
              label={t('debug.gate.nearest')}
              value={nearest ? `#${nearest.id} · ${fmt(nearest.distanceM, 1)} m` : t('debug.gate.noSnap')}
            />
          </dl>
        </section>
        <section className="gate-debug__section">
          <h3>{t('debug.gate.expects')}</h3>
          {debug ? (
            <dl>
              <Row label={t('debug.gate.requestStart')} value={pointLine(t, debug.requestStart)} />
              <Row label={t('debug.gate.requestDest')} value={pointLine(t, debug.requestDest)} />
              <Row
                label={t('debug.gate.model')}
                value={t(debug.model === 'original' ? 'debug.gate.modelOriginal' : 'debug.gate.modelEnriched')}
              />
              <Row label={t('debug.gate.snapStart')} value={snapLine(t, debug.resolveStart)} />
              <Row label={t('debug.gate.snapDest')} value={snapLine(t, debug.resolveDest)} />
              <Row
                label={t('debug.gate.drawSource')}
                value={t(debug.drawSource === 'route' ? 'debug.gate.drawRoute' : 'debug.gate.drawShortest')}
              />
              <Row
                label={t('debug.gate.nodes')}
                value={`#${debug.startNodeUsed ?? '—'} → #${debug.endNodeUsed ?? '—'}`}
              />
              <Row
                label={t('debug.gate.pathFirst')}
                value={`${fmt(debug.firstRh2000, 2)} → ${fmt(debug.firstWorldYCm, 1)} cm (${t(
                  floorKey(gateFloorBand(debug.firstRh2000)),
                )})`}
              />
              <Row
                label={t('debug.gate.pathLast')}
                value={`${fmt(debug.lastRh2000, 2)} → ${fmt(debug.lastWorldYCm, 1)} cm (${t(
                  floorKey(gateFloorBand(debug.lastRh2000)),
                )})`}
              />
              <Row
                label={t('debug.gate.pathRange')}
                value={`${fmt(debug.rh2000Min, 2)} … ${fmt(debug.rh2000Max, 2)} · ${debug.waypointCount} wp`}
              />
              <Row
                label={t('debug.gate.startJump')}
                value={
                  Number.isFinite(startJumpCm)
                    ? t('debug.gate.startJumpValue', { cm: Math.round(startJumpCm) })
                    : '—'
                }
                warn={jumpWarn}
              />
              <Row
                label={t('debug.gate.destGap')}
                value={Number.isFinite(destGapM) ? `${fmt(destGapM, 1)} m` : '—'}
                warn={destWarn}
              />
              <Row
                label={t('debug.gate.heading')}
                value={
                  Number.isFinite(headingDelta)
                    ? t('debug.gate.headingValue', {
                        twin: fmt(twinHeading, 0),
                        path: fmt(pathHeading, 0),
                        delta: fmt(headingDelta, 0),
                      })
                    : '—'
                }
                warn={headingWarn}
              />
            </dl>
          ) : (
            <p className="gate-debug__empty">{t('debug.gate.noRoute')}</p>
          )}
        </section>
      </div>
    </aside>
  );
}
