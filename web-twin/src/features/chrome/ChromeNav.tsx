import { useTranslation } from 'react-i18next';

import type { StageMode } from '../map/ModeStage';

type ChromeNavProps = {
  menuOpen: boolean;
  menuId: string;
  mode: StageMode;
  arenaChrome: boolean;
  onToggleMenu: () => void;
  onToggleView: () => void;
};

export function ChromeNav({
  menuOpen,
  menuId,
  mode,
  arenaChrome,
  onToggleMenu,
  onToggleView,
}: ChromeNavProps) {
  const { t } = useTranslation();
  const inVenue = mode === 'venue';
  const inWalk = mode === 'walk';
  const showVenue = arenaChrome && mode === 'map';
  const showOverview = inVenue || inWalk;
  const viewLabel = showVenue
    ? t('app.modeVenue')
    : showOverview
      ? t('controls.viewToggleOverview')
      : t('app.modeThirdPerson');
  const viewName = showVenue
    ? t('app.enterVenue')
    : showOverview
      ? t('controls.enterOverview')
      : t('app.enterThirdPerson');
  const viewAccessibleName = t('common.labelInName', { visible: viewLabel, name: viewName });

  return (
    <nav className="chrome-nav" aria-label={t('controls.appChromeNav')}>
      <button
        type="button"
        className={`chrome-hamburger${menuOpen ? ' is-open' : ''}`}
        onClick={onToggleMenu}
        title={t('controls.openControls')}
        aria-label={t('controls.openControls')}
        aria-expanded={menuOpen}
        aria-controls={menuId}
      >
        <span className="chrome-hamburger__bars" aria-hidden="true">
          <span />
          <span />
          <span />
        </span>
      </button>
      <button
        type="button"
        className={`chrome-view-toggle${showOverview || showVenue ? '' : ' chrome-view-toggle--third'}`}
        onClick={onToggleView}
        title={viewAccessibleName}
        aria-label={viewAccessibleName}
        aria-pressed={inWalk}
      >
        <span className="chrome-view-toggle__label" aria-hidden="true">
          {viewLabel}
        </span>
      </button>
    </nav>
  );
}
