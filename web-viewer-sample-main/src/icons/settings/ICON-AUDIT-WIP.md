# CU settings icon audit — work in progress

> **Delete this file** when all planned Figma icon passes are complete and folded into a permanent topic doc (or dropped if no longer needed).

Tracks which CU **settings-related** icons are already aligned to Figma vs still outstanding, so the next design-QA pass does not redo work. Canonical wiring lives in `features/cu/controls/settings-icons/SettingsIcons.tsx`.

**Visual QA:** `visual-ui.bat capture --view … --region …` — see `scripts/visual-ui/harness-views.json` and `.cursor/rules/topics/visual-ui-capture.mdc`.

---

## Wiring pattern (use for new icons)

| Rule | Detail |
|------|--------|
| Asset root | `web-viewer-sample-main/src/icons/settings/` (or `@icons/weather-season/` for time-of-day) |
| Render helper | `SettingsSvgFromRaw` in `SettingsIcons.tsx` — injects raw SVG, `currentColor`, container size from TS constants |
| Default container | `SETTINGS_ICON_CONTAINER_PX` = **24×24** |
| Exceptions | Documented below (font size, checkbox, chevrons, footer export, etc.) |

---

## Shared icons (reuse — do not re-export for each panel)

These are **already wired once** and used in multiple places:

| Component | Asset(s) | Used in |
|-----------|----------|---------|
| `PanelCloseIcon` | `cross.svg` | Settings header close, Export share modal close, other panels via `PanelCloseButton` |
| `SettingsLangCaretIcon` | `caret_down.svg` / `caret_up.svg` | Language dropdown, **Export expiry dropdown** (same caret) |
| `SettingsGlobeIcon` | `globe_language.svg` | Language dropdown (General) |
| `SettingsSliderEndIcons` + `SettingsIconAssets.track254` | `camera_height_*.svg`, `sun-horizon.svg`, `moon-stars.svg`, `track-254.svg` | **Settings → 3D World** sliders **and** People panel (quick settings) |
| `SettingsThemeMoonIcon` / `SettingsThemeCloudSunIcon` | `theme_moon.svg`, `theme_sun.svg` | General theme switch only |
| `ExportShareTitleIcon` vs footer `<img>` | `export_glyph.svg` (purple) vs `export_icon.svg` (lemon CTA) | Modal title vs General/Export footer button — **two different assets** |

---

## Done — Figma-aligned (settings scope)

### Export share modal (`--view export-share`)

| UI element | Asset / component | Container |
|------------|-------------------|-----------|
| Modal title glyph | `export_glyph.svg` → `ExportShareTitleIcon` | 24×24 |
| Close | `cross.svg` → `PanelCloseIcon` | 24×24 |
| Share channel buttons (SMS, WhatsApp, email, Messenger, copy) | `icon_text_message.svg`, `icon_whatsapp.svg`, `icon_email.svg`, `icon_messenger.svg`, `icon_copy_link.svg` | 24×24 |
| Include bookmarks checkbox | `box_unchecked.svg`, `checked_box.svg` | **32×32** |
| Expiry dropdown clock | `icon_clock.svg` | 24×24 |
| Expiry caret | `SettingsLangCaretIcon` (shared) | 24×16 |

### General settings (`--view settings --region general`)

| UI element | Asset / component | Container | Notes |
|------------|-------------------|-----------|-------|
| Section title (General tab) | `gear_icon.svg` → `SettingsSectionGearIcon` | 24×24 | |
| Hamburger / menu | `menu_bars.svg` → `SettingsMenuListIcon` | `<img>` | |
| Theme switch icons | `theme_moon.svg`, `theme_sun.svg` | 24×24 | Was 20px before audit |
| Language globe | `globe_language.svg` | 24×24 | |
| Language caret | `caret_down` / `caret_up` | 24×16 | |
| Font size slider Aa ends | `font_size_small.svg`, `font_size_big.svg` | **30×30** | 24×24 SVG artboard inside; slider/dot row alignment fixed in `sliders.css` |
| Font size track dots | inline `SettingsEnvTrackDotIcon` | 8×8 | Not a file asset |
| Environment volume slider ends | `volume_mute.svg`, `volume_on.svg` | 24×24 | |
| AI chat delete history | `icon_trashcan.svg` → `SettingsDeleteChatIcon` | 24×24 | |
| About expand chevron | `caret_down.svg` → `SettingsAboutChevronIcon` | 24×16 | |
| Compact OFF/ON toggles (narration, etc.) | `slider-switch.svg` | CSS background | Not via `SettingsSvgFromRaw` — see `switches.css` |
| Export settings footer CTA | `export_icon.svg` | `<img>` in `SettingsExportFooter` | Lemon icon; **not** `export_glyph` |

### 3D World settings (`--view settings --region world3d`)

| UI element | Asset / component | Container | Notes |
|------------|-------------------|-----------|-------|
| Section title (3D World tab) | inline `SettingsSectionCubeIcon` | 24×24 | **No file asset yet** — hand-drawn stroke cube in TS |
| Time-of-day slider ends | `sun-horizon.svg`, `moon-stars.svg` (`@icons/weather-season/`) | 24×24 | Shared with People panel |
| Camera height slider ends | `camera_height_low.svg`, `camera_height_high.svg` | 24×24 | Shared with People panel; endpoint containers were 28→24 in audit |
| Slider track decoration | `track-254.svg` | background image | |
| Crowd / display toggle | `SettingsTrackSwitch` | pill CSS | No icon glyph |

---

## Not yet audited (settings-adjacent / next passes)

| Area | Harness view | Icon sources today | Notes |
|------|--------------|-------------------|-------|
| **Bookmarks panel** | `bookmarks` | `icons/bookmarks/`, `icons/main_menu/`, `icons/restrooms/close-x.svg` | Export-from-bookmarks reuses **Export share modal** icons (already done) |
| **Controls / quick menu** | `controls-menu` | `icons/main_menu/`, `icons/search-bar/` | Settings entry uses main-menu Settings icon — separate from `gear_icon` |
| **People / quick 3D panel** | `people-panel` | Shares time/camera sliders with Settings 3D World; **weather/season** via `WeatherIcons.tsx` → `icons/weather-season/` | Re-check after any world3d slider icon change |
| **Venue map panel** | `venue-map` | TBD | Not started |
| **Import settings dialog** | (no harness view yet) | Unknown | May overlap General / export icons |
| **Event dropdown** (quick settings) | — | `SettingsEventCalendarIcon` is **inline SVG** (18×20); `event_calendar_icon.svg` exists but is only in `SettingsIconAssets` | Candidate to consolidate onto file asset |
| **NavMesh / wheelchair** | — | `wheelchair-accessible.svg` in `SettingsIconAssets` | Imported, **not used in UI yet** |

---

## File inventory (`icons/settings/`)

| File | Status |
|------|--------|
| `box_unchecked.svg`, `checked_box.svg` | Done — export modal |
| `camera_height_low.svg`, `camera_height_high.svg` | Done — 3D World + People sliders |
| `caret_down.svg`, `caret_up.svg` | Done — language, about, expiry |
| `cross.svg` | Done — panel close |
| `export_glyph.svg` | Done — export modal title |
| `export_icon.svg` | Done — settings footer CTA (`<img>`) |
| `font_size_big.svg`, `font_size_small.svg` | Done — General font size slider |
| `gear_icon.svg` | Done — General section title |
| `globe_language.svg` | Done — language dropdown |
| `icon_clock.svg` | Done — export expiry |
| `icon_copy_link.svg`, `icon_email.svg`, `icon_messenger.svg`, `icon_text_message.svg`, `icon_whatsapp.svg` | Done — export channels |
| `icon_trashcan.svg` | Done — AI chat delete |
| `menu_bars.svg` | Done — settings hamburger |
| `slider-switch.svg` | Done — compact toggles (CSS) |
| `theme_moon.svg`, `theme_sun.svg` | Done — theme switch |
| `volume_mute.svg`, `volume_on.svg` | Done — env volume slider |
| `event_calendar_icon.svg` | **Present on disk; UI still uses inline calendar component** |

---

## Legacy / cleanup candidates (not blocking)

| Path | Note |
|------|------|
| `features/cu/world3d-settings/CameraHeightIconLow.tsx`, `CameraHeightIconHigh.tsx` | Old inline camera icons — **unused**; sliders use `camera_height_*.svg` |
| `icons/new_export_icons/` | Staging folder — **removed** |

---

## Container constants (quick reference)

```ts
SETTINGS_ICON_CONTAINER_PX = 24
SETTINGS_FONT_SIZE_ICON_CONTAINER_PX = 30
EXPORT_BUTTON_ICON_CONTAINER_PX = 24
EXPORT_CLOCK_ICON_CONTAINER_PX = 24
EXPORT_CHECKBOX_ICON_CONTAINER_PX = 32
// Carets: 24×16 (language, about, expiry)
```

---

*Last updated: 2026-08-05 — General + Export share + 3D World settings icon pass (font size slider final).*
