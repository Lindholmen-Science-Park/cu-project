# WCAG — post–May 2026 audit code regression

**Date:** 2026-06-22 (last updated 2026-06-23)  
**Scope:** CU features added or substantially changed **after** the systematic 4.1.2 pass (`5896cec1`, audit doc 2026-05-26). Code-level review only — manual SR QA remains for checklist sign-off.

**Baseline audit:** [`WCAG_4_1_2_CU_AUDIT.md`](./WCAG_4_1_2_CU_AUDIT.md)

---

## Jun 2026 — Reflow + landmarks + Find my seat Escape

| Feature | Files | Notes |
|---------|--------|--------|
| **1.4.10 Reflow** | `PeoplePanel.css`, `SettingsPanel.css` | Fluid slider rails; season/weather stack ≤360px; text-size grid reflow. Checklist **Yes**. |
| **Quick settings tick alignment** | `CuTimeOfDaySlider.tsx`, `CuCameraHeightSlider.tsx`, `PeoplePanel.css` | Ticks in `.cu-time-slider-track-column` (track width only). |
| **Compact time ticks (reverted)** | — | `08h` narrow labels tried then removed — wait for design before re-adding. |
| **CU chrome landmark** | `CUControls.tsx`, `CUControls.css`, i18n | `<nav aria-label={controls.appChromeNav}>` around hamburger / people / view toggle. |
| **POI sheet region label** | `PoiInfoCard.tsx` | `aria-labelledby="cu-poi-info-card-title"`. |
| **Find my seat Escape** | `SeatNavigateWidget.tsx` | Capture-phase `Escape` → `requestClose()`; skips open listbox; `stopImmediatePropagation()`. |
| **Focus vs selection / not obscured (2.4.7 / 2.4.11 / 2.4.12)** | `index.css`, dropdown/chip CSS, `SettingsPanel.tsx`, `SeatChoiceDropdown.tsx`, `useControlsAutoHide.ts` | Scroll-to-focus; no hide while focused (media); checklist **Yes** Jun 2026 — see `wcag-accessibility.mdc` §9. |

**QA (320×568):** Quick settings, Settings, Find my seat — no horizontal clip. Tick label crowding/overlap accepted pending design.

**Topic reference:** `wcag-accessibility.mdc` §7–§8; `WCAG_FURTHER_ROUNDS.md` Round D.

---

## Features reviewed

| Feature | Landed (approx.) | Code review | Fixes in repo |
|---------|-------------------|-------------|---------------|
| Two-phase onboarding (language card) | `5e720c28` | Partial | `OnboardingOverlay` — `role="dialog"`, `useModalAccessibility` |
| Saga welcome CTAs | same | Removed | Placeholder “welcome tour” button later removed; only “How do I navigate?” remains |
| Nav tour overlay | `ca9bd657` | Gaps | Focus trap, step `aria-labelledby` + live status, 44px move hotspot (**no** background `inert`) |
| Venue map panel + POI sheet | `1a7692ea` | Mostly OK | Player arrow `role="img"`; footer placeholders `aria-label` (not `title`-only) |
| Bookmarks panel + detail sheet | `4381649a` | Mostly OK | Detail sheet backdrop dismiss button (match restroom/venue pattern) |
| Settings/bookmarks export share | `42a12a58` | OK | Already uses `useModalAccessibility`, copy `role="status"`, listbox expiry |
| Settings import dialog | `42a12a58` | OK | `alertdialog`, focus trap, Escape |
| Save/edit bookmark modals | bookmarks v1 | OK | Dialog, labels, `role="alert"` on errors |
| Search mic (Web Speech / gateway STT path) | `c821eede` | OK | `aria-label`, `aria-pressed`, keyboard toggle via `e.detail === 0` |
| In-chat language switch | `f76ce1af` | OK | Reuses `LanguageDropdown` listbox (documented in `wcag-accessibility.mdc`) |

---

## Fixes applied (2026-06-22)

| File | Change |
|------|--------|
| `OnboardingOverlay.tsx` | `role="dialog"` + `aria-modal` + `useModalAccessibility` + `aria-labelledby` on heading |
| `NavTourOverlay.tsx` | `useModalAccessibility`, step text labelling, sr-only `aria-live` status (**not** `useCuModalBackgroundInert` — breaks stream drag) |
| `NavTourOverlay.css` | Move-step hotspot `min-width/height: 44px` |
| `SagaWelcomeOnboarding.tsx` | Disabled placeholder CTA later removed (no welcome-tour video) |
| `VenueMapPanel.tsx` | Player location wrapper `role="img"`; footer pills `aria-label` |
| `BookmarkDetailSheet.tsx` | Sheet backdrop dismiss `<button>` for keyboard/SR |
| `BookmarksPanel.tsx` | Escape on main view calls `onClose()` (layered with export/edit/sheet/reorder) |
| `en/sv/fr/es.json` | `onboarding.takeWelcomeTourComingSoon` later removed with the placeholder CTA |

---

## Verified OK (no change)

- **ExportShareModal** — modal trap, sr-only copy status, checkbox hints, share channel visible labels
- **ImportSettingsDialog** — alertdialog, describedby, accept/decline visible text
- **BookmarkCard** — browse mode `button` + `aria-label`; reorder `aria-grabbed` + arrow keys
- **VenueMapPoiSheet** — dialog, backdrop dismiss, labelled actions, `useModalAccessibility`
- **VenueMapPanel** pins — `min-width/height: 44px`, `aria-pressed`, localized pin names
- **ControlsMenu** voice mic — dynamic `aria-label`, push-to-talk + keyboard toggle

---

## Open (not fixed in code — by design or out of scope)

| Item | Reason |
|------|--------|
| Nav tour “look” / “interact” steps rely on stream drag + 3D pick | Documented tutorial flow; not reducible to HTML controls without product change |
| Saga welcome has no modal trap | Bottom sheet over live stream; dismisses on proximity — acceptable for phase-2 chrome |
| Route error visible UI (venue map directions failures) | Design-gated — sr-only interim unchanged |
| Bird-eye pinch zoom (2.5.1) | Design-gated +/- buttons — see `WCAG_FURTHER_ROUNDS.md` |
| Quick settings slider tick crowding / camera-height overlap at 320px | Design TBD — accepted for 1.4.10 Yes (Jun 2026) |
| Manual SR QA for 4.1.2 **Yes** | Checklist sign-off — assign to QA, not engineering |

---

## Re-check when touching these areas

- Any new onboarding / nav-tour step → update step i18n + live region pattern in `NavTourOverlay`
- New venue-map footer controls → `aria-label` + 44px targets; avoid `title`-only hints
- New bookmark or POI sheets → copy `VenueMapPoiSheet` backdrop + `useModalAccessibility` stack
- Quick settings / Settings sliders → keep ticks in track column; do not add compact tick strings without design
- Find my seat sheet → preserve Escape + listbox deferral pattern in `SeatNavigateWidget.tsx`
