# WP4 bi-weekly reporting (CU / Citiverse)

**Context:** Confirmed with Johan De Paoli (23 Mar 2026): EU-aligned Citiverse bi-weekly, same structure as other Citiverse projects. Purpose: help the EU see what Citiverse funding is producing. *“No activity” is valid.*

**Agent rule:** [`.cursor/rules/wp4-biweekly-reporting.mdc`](../.cursor/rules/wp4-biweekly-reporting.mdc).

---

## Email format (canonical — use every time)

**To:** Johan De Paoli (`johan.depaoli@goteborg.com`) — **same email thread** (cc Vivian, Laura as usual).  
**When:** Every other week — prefer **Monday**; deadline **Tuesday** (Monday or early Tuesday).  
**Subject line example:** `Bi-weekly report, D.M.YYYY`  
**Body:** Plain email text. **No Word template.** Match the Aug 24, 2026 send style below.

### Short topic titles (not the long EU programme strings)

```
1. LDT technological stack

2. Reuse/testing LDT solutions

3. SIMPL

4. EDIC
```

### Under each topic

- **Max four** short paragraphs (blank line between them; no markdown `-` bullets required in the email).
- Factual, programme-facing prose — what was delivered/tested, not internal commit/hash detail.
- Prefer one idea per paragraph; avoid laundry lists of slash-separated nouns.
- “No activity” / “no change” is valid.

**Full EU headline mapping** (for agent/archive only; do **not** paste these long titles into the email unless Johan asks):

| Email title | Full EU headline |
|-------------|------------------|
| 1. LDT technological stack | Contribution to the technological stack of the LDT Toolbox through open-source tools/ AI models/ technologies |
| 2. Reuse/testing LDT solutions | Reuse and testing of LDT Toolbox solutions (e.g. the EU building dataset or others) |
| 3. SIMPL | Federation of datasets through SIMPL for testing/usage of cities in experimentation facilities/pilots |
| 4. EDIC | Progress of preparatory activities to transfer technologies/datasets/solutions/services to the EDIC |

**SIMPL (Johan, Mar 2026):** wants to discuss how the pilot can use and contribute to SIMPL — keep topic 3 honest; no invented connector.

**Default agent behaviour:** write email-ready draft + `wp4_reports_archive/YYYY-MM-DD.md`. **No** `git commit` / `git tag` unless the user explicitly asks.

---

## Archive workflow

1. Finalise four topics (Laura/Vivian if needed).
2. Send email-ready body to Johan.
3. Archive **exact sent text** in `wp4_reports_archive/YYYY-MM-DD.md`.
4. Optional: commit + `git tag wp4-report-YYYY-MM-DD` only if asked.
5. Update [wp4_standing_positions.md](./wp4_standing_positions.md) only when LDT/SIMPL/EDIC programme position changes.

---

## Agent workflow

1. Read this file (email format).
2. Baseline: newest `wp4_reports_archive/*.md` and/or latest `wp4-report-*` tag.
3. `git fetch` when possible; include all non-merge commits since baseline on `HEAD` (note if ahead of `origin/main`).
4. Stress **new** work; do not copy prior paragraphs.
5. Read [wp4_standing_positions.md](./wp4_standing_positions.md) when git is silent on LDT/SIMPL/EDIC.
6. Output **only** the four short topics, **≤4 paragraphs each**, pasteable into email.
7. Write the same text to `wp4_reports_archive/D.md`. No commit/tag unless requested.

---

## Draft — **21 September 2026** (paste into email to Johan)

*Canonical archived copy: [wp4_reports_archive/2026-09-21.md](./wp4_reports_archive/2026-09-21.md). Previous: [2026-09-07.md](./wp4_reports_archive/2026-09-07.md).*

```
Bi-weekly report, 21.9.2026

1. LDT technological stack

A browser-only AccessCity Web Twin was built as a companion to the Omniverse streamed CU. It runs as a public SPA without a GPU stream at runtime, while reusing the same CMS events, share bundles, preferences and deep-link contracts as the research client

Citizen wayfinding on the Web Twin now combines Mapbox outdoor walking to the venue door with an indoor GATE graph for corridors and seats, plus a Three.js arena bowl with click-to-go seating derived from the CU chair and shell extract. Street walk stays third-person point-and-click on the city map

The existing city AI guide was wired into the Web Twin through the anonymous cloud broker already used for share links, so the browser posts the same prompt and session contract as the Omniverse client without putting agent credentials in the SPA

Live venue camera analytics from on-site Axis devices were forwarded from an on-prem MQTT broker into a cloud ingest and events API, so tracker and related messages can be stored and queried without opening inbound ports at the venue. Speech-service packaging for worker-side operation continued. The LDT Toolbox contribution channel remains unchanged


2. Reuse/testing LDT solutions

No use or testing of the EU building dataset or other packaged LDT Toolbox solutions took place during this reporting period

Work reused project and city services already in the pilot: CMS catalogue and event APIs, the GATE indoor routing service, Mapbox directions for the outdoor leg, the existing anonymous chat and share broker, and speech models from external repositories

Further reuse and testing of LDT Toolbox outputs still depends on clarification of how the toolbox is packaged, where shared outputs are available and how pilots should test and use them


3. SIMPL

No SIMPL connector, federated dataset integration or runtime data-space usage was implemented during this reporting period

Camera telemetry and the CMS, share and speech APIs remain project-local cloud integrations. They are not SIMPL federation

City-scale pilots remain a potential use case for Smart Communities Data Space and Simpl-Labs federation. Concrete SIMPL work will depend on clearer programme-level entry points and integration guidance


4. EDIC

Preparations for future reuse and handover continued through the Web Twin as a Kit-independent citizen layer on shared backends, GATE and Mapbox wayfinding contracts, the anonymous chat broker, MQTT-to-cloud camera ingest, and speech-service operational packaging

No formal EDIC transfer milestone was completed during this reporting period. Modular services and documentation remain the basis for future handover once the programme-level EDIC and LDT Toolbox transfer processes are defined
```

---

## Wording guardrails

- Do not use “access” unless you mean credentials/legal permission.
- Pending items: say **what** and **why** in one short phrase.
- Keep topic 1 (contribution) separate from topic 2 (reuse of LDT outputs).
- “No activity this period” is valid.
- Optional forward motion only if true and non-sensitive.

| Topic | What EU is asking |
|-------|-------------------|
| 1 | Open tech, AI models, shared tooling. |
| 2 | Use of LDT outputs in the pilot. |
| 3 | SIMPL / federated city data. |
| 4 | Steps toward EDIC reuse/handover. |

---

*Last updated: email format aligned to Aug 24, 2026 send (short titles; ≤4 paragraphs per topic); draft 2026-09-21.*
