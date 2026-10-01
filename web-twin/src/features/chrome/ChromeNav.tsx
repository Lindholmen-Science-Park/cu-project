import { useTranslation } from 'react-i18next';

import type { StageMode } from '../map/ModeStage';
import type { VenueCameraMode } from '../venue/VenueView';

type ChromeNavProps = {
  menuOpen: boolean;
  menuId: string;
  mode: StageMode;
  arenaChrome: boolean;
  venueCamera: VenueCameraMode;
  outdoorWalk: boolean;
  onToggleMenu: () => void;
  onToggleView: () => void;
};

export function ChromeNav({
  menuOpen,
  menuId,
  mode,
  arenaChrome,
  venueCamera,
  outdoorWalk,
  onToggleMenu,
  onToggleView,
}: ChromeNavProps) {
  const { t } = useTranslation();
  const inVenue = mode === 'venue';
  const inWalk = mode === 'walk';
  const venueFirstPerson = inVenue && venueCamera === 'firstPerson';
  const showVenue = arenaChrome && mode === 'map';

  let viewLabel: string;
  let viewName: string;
  let pressed = false;
  let thirdClass = false;
  if (inVenue) {
    if (venueFirstPerson) {
      viewLabel = t('app.modeThirdPerson');
      viewName = t('app.enterThirdPerson');
      pressed = true;
      thirdClass = true;
    } else {
      viewLabel = t('app.modeWalk');
      viewName = t('app.enterWalk');
    }
  } else if (showVenue) {
    viewLabel = t('app.modeVenue');
    viewName = t('app.enterVenue');
  } else if (inWalk) {
    viewLabel = t('controls.viewToggleOverview');
    viewName = t('controls.enterOverview');
    pressed = true;
  } else {
    viewLabel = t('app.modeThirdPerson');
    viewName = t('app.enterThirdPerson');
    thirdClass = true;
  }
  const showViewToggle = outdoorWalk || inVenue || showVenue || inWalk;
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
      {showViewToggle ? (
        <button
          type="button"
          className={`chrome-view-toggle${thirdClass ? ' chrome-view-toggle--third' : ''}`}
          onClick={onToggleView}
          title={viewAccessibleName}
          aria-label={viewAccessibleName}
          aria-pressed={pressed}
        >
          <span className="chrome-view-toggle__label" aria-hidden="true">
            {viewLabel}
          </span>
        </button>
      ) : null}
    </nav>
  );
}
