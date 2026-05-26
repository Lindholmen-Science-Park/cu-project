# WCAG CU / streaming — further rounds

Companion to `Checklist.WCAG2.2(WCAG 2.csv`. Tracks what is **done in code** vs **still open** after the keyboard + seat-form accessibility passes.

**Policy (Younite):** Do not add **visible** copy that is not in design. Use labels, placeholders, ARIA, and `.sr-only` text; escalate visible instructions/errors to Kokokaka/design.

---

## Completed (in repo)

### Round A — Keyboard, skip link, onboarding, modals (commit `f5941dc5` and earlier)

- Skip-to-main (`index.html`, tab order, focus into viewer)
- Onboarding: language dropdown keyboard, single dot row, `inert` slides, skip suppressed
- Quick settings / modals: focus trap, restore, background `inert`
- `LanguageDropdown` / `EventDropdown` listbox keyboard pattern

### Round B — Seat form, checklist, map pins (this commit)

- `SeatChoiceDropdown`: Tab/arrow keyboard, `aria-labelledby`, `name=` fields
- Seat **Kit route** errors (`unreachable` / `not_available` / `not_found`): `role="alert"`, localized suggestions (EN/SV/FR/ES); not field-validation UI
- `seat.formInstructions`: **sr-only** only (not on screen)
- Quick settings: visible event label + `EventDropdown` `labelId`
- Pin-only map markers: min 44×44 px hit area
- Checklist CSV + `wcag-accessibility.mdc` comments updated

### Checklist: **Yes** (9)

2.1.2, 2.4.1, 2.4.2, 2.4.7, 3.1.1 — plus team-confirmed Mar 2026:

- **1.4.2** Audio control — CU media mute/volume (QA pass)
- **2.1.4** Character key shortcuts — no single-key shortcuts without modifier in CU (QA pass)
- **2.2.2** Pause, stop, hide — players + dismissible toasts (QA pass)
- **2.3.1** Three flashes — no flashing in current build; **re-verify** when adding lights/VFX/effects

---

## Round C — Engineering (Younite) — suggested next

| Priority | Criterion | Work |
|----------|-----------|------|
| 1 | 4.1.3 | `aria-live` / `role="alert"` on **POI / restroom / directions** route failures (same pattern as seat) |
| 2 | 4.1.2 | Audit remaining custom widgets (search chips, toggles, videobook/360 toolbars) for name/role/value |
| 3 | 2.4.3 | Stream surface focus contract (what is tabbable in WebRTC vs chrome) — document + any sentinel fixes |
| 4 | 2.1.1 | Full CU keyboard pass checklist per screen (controls menu, settings, POI sheets, globe return) |
| 5 | 1.1.1 | Systematic pass: every `<img>` / icon-only control in `features/cu/**` — `alt=""` + parent name vs meaningful alt |
| 6 | 1.4.13 | Remove/replace `title`-only tooltips where hover is the only hint |
| 7 | 2.5.8 | Audit small controls (search chips, map controls, stream overlay buttons) for 44×44 minimum |
| 8 | 3.3.1–3.3.3 | Extend error identification/suggestion to non-seat flows (if Kit exposes errors) |

**Not in scope for engineering alone:** visible help/error copy — design must add strings in Figma + i18n.

---

## Round D — Design / Kokokaka — suggested next

| Criterion | Work |
|-----------|------|
| 1.4.3 | Text contrast 4.5:1 (body), 3:1 (UI components) on purple/dark panels |
| 1.4.11 | Non-text contrast (icons, focus rings, borders) |
| 1.4.1 | State not conveyed by color alone |
| 1.4.12 | Text spacing overrides if required beyond browser defaults |
| 2.4.5 | Multiple ways to find content (IA) |
| 3.2.3 | Consistent navigation patterns |
| 3.3.2 | Any **visible** instructions designers want (then add to i18n — do not invent in code) |

---

## Regression watch (stay Yes only if still true)

| Criterion | When to re-check |
|-----------|------------------|
| **2.3.1** Three flashes | New stadium lights, particles, weather, video, or post-processing — verify flash rate before release |
| **1.4.2** Audio control | New autoplay ambient/stream audio without user control |
| **2.2.2** Pause, stop, hide | New auto-playing motion (ads, loops, HUD) without pause/dismiss |

---

## Round E — Media / content (All / Our Normal)

| Criterion | Work |
|-----------|------|
| 1.2.2, 1.2.3, 1.2.5 | Captions, audio description, media alternatives for prerecorded video |
| 1.2.1 | Audio-only / video-only alternatives |

---

## Checklist hygiene

- **Evaluated = Partial** → audited, gaps documented in Comments column.
- **Evaluated = Yes** → conformant for CU scope tested.
- **Evaluated = No** → not started or design-owned.
- **1.3.5 seat fields** → Partial is expected: no HTML `autocomplete` token for stadium section/row/seat; we use `name` + labels.

Update `Checklist.WCAG2.2(WCAG 2.csv` Comments when a round closes; link row to PR or test notes if needed.
