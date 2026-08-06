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
| `PanelCloseIcon` | `cross.svg` | Settings header close, Export share modal close, bookmark save/edit modals, POI sheet header, other panels via `PanelCloseButton` |
| `SettingsLangCaretIcon` | `caret_down.svg` / `caret_up.svg` | Language dropdown, **Export expiry dropdown** (same caret) |
| `SettingsGlobeIcon` | `globe_language.svg` | Language dropdown (General) |
| `SettingsSliderEndIcons` + `SettingsIconAssets.track254` | `camera_height_*.svg`, `sun-horizon.svg`, `moon-stars.svg`, `track-254.svg` | **Settings → 3D World** sliders **and** People panel (quick settings) |
| `SettingsThemeMoonIcon` / `SettingsThemeCloudSunIcon` | `theme_moon.svg`, `theme_sun.svg` | General theme switch only |
| `ExportShareTitleIcon` vs footer `<img>` | `export_glyph.svg` (purple) vs `export_icon.svg` (lemon CTA) | Modal title vs General/Export footer button — **two different assets** |
| `SettingsDeleteChatIcon` | `icon_trashcan.svg` | General AI chat delete **and** Bookmarks edit modal “Delete bookmark” — **do not** add `bookmark_bin.svg` |
| Export footer `<img>` (lemon) | `export_icon.svg` | General settings footer **and** Bookmarks panel “Export bookmarks” — **do not** duplicate under `icons/bookmarks/` |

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

### Bookmarks panel (`--view bookmarks`)

Wiring: `features/cu/bookmarks/BookmarkIcons.tsx` — same `CuSvgFromRaw` + **24×24** container as settings (`SETTINGS_ICON_CONTAINER_PX`).

| UI element | Asset / component | Container | Notes |
|------------|-------------------|-----------|-------|
| Panel menu title (main menu) | `main_menu/Bookmarks.svg` | `<img>` | Main-menu glyph, not bookmark ribbon |
| Card ribbon | `bookmark_card_ribbon.svg` → `BookmarkCardRibbonIcon` | **18×24** | Cropped artboard |
| Save modal title, POI bookmark CTA, saved toast | `bookmark.svg` → `BookmarkRibbonIcon` | 24×24 | `fit="contain"` |
| Reorder pill/banner | `reorder.svg` → `BookmarkReorderIcon` | 20×20 in pill | Double-arrow glyph |
| Reorder drag handle on cards | `drag_handle.svg` → `BookmarkDragHandleIcon` | 24×24 | Six-dot handle |
| Location line | `location_pin.svg` → `BookmarkLocationPinIcon` | 16×16 on cards/sheet | |
| Edit modal/sheet title, detail edit btn | `edit.svg` → `BookmarkEditIcon` | 24×24 | |
| Save / save-changes CTA checkmark | `check_mark.svg` → `BookmarkCheckmarkIcon` | 24×24 | Lemon via CSS on icon; label off-white |
| Reorder arrow circles | `arrow_left.svg`, `arrow_right.svg` | **16×16** | |
| Get directions (detail sheet) | `restrooms/sheet-signpost.svg` | `<img>` 20×20 | Shared restroom POI sheet asset |
| Export bookmarks footer | `settings/export_icon.svg` | `<img>` | **Shared** — see table above |
| Delete bookmark | `SettingsDeleteChatIcon` | 24×24 | **Shared** — see table above |
| Close (modals, POI sheet) | `PanelCloseIcon` | 24×24 | **Shared** — see table above |

---

## Not yet audited (settings-adjacent / next passes)

| Area | Harness view | Icon sources today | Notes |
|------|--------------|-------------------|-------|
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

### File inventory (`icons/bookmarks/`)

Bookmark-only assets — **do not re-export settings glyphs here**.

| File | Status |
|------|--------|
| `bookmark.svg` | Done — ribbon (save modal, POI CTA, toast) |
| `bookmark_card_ribbon.svg` | Done — card thumbnail ribbon |
| `reorder.svg` | Done — reorder pill/banner |
| `drag_handle.svg` | Done — reorder mode card handle |
| `location_pin.svg` | Done — location line |
| `edit.svg` | Done — edit modal/sheet |
| `check_mark.svg` | Done — save CTAs |
| `arrow_left.svg`, `arrow_right.svg` | Done — reorder arrows (16×16 artboard) |

**Removed staging duplicates (2026-08-06):** `bookmark_bin.svg`, `bookmark_export.svg`, `bookmark_edit.svg`, `bookmark_checkmark.svg`, `bookmark_reorder.svg`, `bookmark_flag.svg`, `bookmark_flag_round.svg` — never wired; bin/export/edit/trash reuse `icons/settings/`; check/reorder/drag use canonical files above.

---

## Legacy / cleanup candidates (not blocking)

| Path | Note |
|------|------|
| `features/cu/world3d-settings/CameraHeightIconLow.tsx`, `CameraHeightIconHigh.tsx` | Old inline camera icons — **unused**; sliders use `camera_height_*.svg` |
| `icons/new_export_icons/` | Staging folder — **removed** |
| `icons/bookmarks/bookmark_*.svg` (prefixed staging exports) | **Removed 2026-08-06** — duplicates of settings or canonical `icons/bookmarks/` files |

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

*Last updated: 2026-08-06 — Bookmarks icon pass + removed duplicate staging SVGs; shared bin/export/close documented.*
