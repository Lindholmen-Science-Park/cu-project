# WP4 bi-weekly reporting (CU / Citiverse)

**Context:** Email thread in [THREAD.md](./THREAD.md). Johan needs a few short bullets per headline for the EU-aligned report (same structure across Citiverse projects). *“No activity” is valid information.*

**Recipients:** Every two weeks, send Johan a **manual email** (same thread as [THREAD.md](./THREAD.md)) with the four programme headlines as short bullets — there is **no separate Word template**, only email text.

**Agent rule (Cursor):** [@wp4-biweekly-reporting](.cursor/rules/wp4-biweekly-reporting.mdc).

**One prompt (default — full automation):** *“Generate the WP4 bi-weekly draft using this file and the repo since the last `wp4-report-*` tag.”* The agent outputs the four headlines **and** writes `wp4_reports_archive/YYYY-MM-DD.md`, **`git commit`**, and **`git tag wp4-report-YYYY-MM-DD`** (report date = today unless you state another `YYYY-MM-DD` in the message). **Opt out of git:** add *draft only* / *no git* / *bullets only* if you only want the text.

**Your remaining step toward Johan:** paste the bullets into the email — unless you edit them afterward, the archived copy matches what you send.

---

## Workflow: tag + archive (after each submission)

A **baseline** (`wp4-report-*` tag + archive file) is required for a clean next delta. **Normally the agent does steps 2–4** in the same turn as the draft (see Cursor rule). Manual steps below apply if you work without the agent or need to fix history.

**Draft vs archive:** Programme wording prefers the **exact sent** text. If you change bullets after the agent run, ask the agent to update the archive (or edit the file) so the repo stays aligned with what Johan received.

1. **Finalise** the four sections (Laura/Vivian review if needed).
2. **Archive** — Save the **exact sent text** to `Goteverse Documentation/wp4_reports_archive/YYYY-MM-DD.md` (create a new file per report date). The first baseline is [wp4_reports_archive/2026-03-24.md](./wp4_reports_archive/2026-03-24.md).
3. **Commit** the repo state you want as the baseline (at least the archive update and any doc changes).
4. **Tag** that commit:
   ```bash
   git tag wp4-report-YYYY-MM-DD
   ```
   Example: `git tag wp4-report-2026-03-24`
5. **Slow-changing context** — If LDT/SIMPL/EDIC *programme* position changes, update [wp4_standing_positions.md](./wp4_standing_positions.md) (not every fortnight).

*Next report:* an agent (or you) runs `git log wp4-report-<previous>..HEAD` and reads the **latest** archive file to avoid copy-paste repetition.

---

## Agent workflow (generate next draft)

1. Resolve **latest** tag: `git tag -l 'wp4-report-*' | sort | tail -1`
2. **Delta:** `git log <that-tag>..HEAD --oneline` and optionally `git diff <that-tag>..HEAD --stat`
3. Read **newest** `Goteverse Documentation/wp4_reports_archive/*.md` — do **not** repeat unchanged bullets; stress what is **new** or say honestly that a headline has no new activity.
4. Read **`Goteverse Documentation/wp4_standing_positions.md`** for LDT/SIMPL/EDIC when commits do not cover it.
5. Deep detail only if needed: [LDT_toolbox_contribution_note.md](./LDT_toolbox_contribution_note.md), [SIMPL_alignment_note.md](./SIMPL_alignment_note.md)
6. Output **only** the four EU headlines below, 1–3 bullets each.
7. **Persist baseline (default):** write those same four sections to `wp4_reports_archive/YYYY-MM-DD.md`, then `git add`, `git commit`, `git tag wp4-report-YYYY-MM-DD` — unless the user asked **draft only** / **no git** (see Cursor rule).

---

## Headlines (use these titles in the email to Johan)

### 1. Contribution to the technological stack of the LDT Toolbox through open-source tools/ AI models/ technologies:

### 2. Reuse and testing of LDT Toolbox solutions (e.g. the EU building dataset or others):

### 3. Federation of datasets through SIMPL for testing/usage of cities in experimentation facilities/pilots:

### 4. Progress of preparatory activities to transfer technologies/datasets/solutions/services to the EDIC:

---

## Draft — **4 May 2026** (paste into email to Johan)

*Canonical archived copy: [wp4_reports_archive/2026-05-04.md](./wp4_reports_archive/2026-05-04.md). After send: commit + `git tag wp4-report-2026-05-04`.*

*Source alignment: [THREAD.md](./THREAD.md) (Johan’s four headlines); [LDT_toolbox_contribution_note.md](./LDT_toolbox_contribution_note.md); [SIMPL_alignment_note.md](./SIMPL_alignment_note.md). Vivian/Aki: align with Laura before sending if anything is sensitive.*

### 1. Contribution to the technological stack of the LDT Toolbox through open-source tools/ AI models/ technologies:

- **`main` baseline unchanged** since `wp4-report-2026-04-20` (no new commits on the reporting branch in this fortnight); the **OpenUSD / Omniverse Kit** streaming work, navigation/POI patterns, media/seasons/weather, Cesium view, AI context, and companion tooling summarised in the **20 April** archive remain the **current consolidated** picture.
- **Candidate LDT toolbox contributions** and **submission channel / packaging** expectations are **unchanged** from standing positions and the prior report *(see LDT contribution note).*

### 2. Reuse and testing of LDT Toolbox solutions (e.g. the EU building dataset or others):

- **EU building dataset:** no integration or testing this period.
- **Other LDT toolbox outputs:** no in-repo use of packaged deliverables; **next reuse/testing steps** still depend on **programme clarity** on where outputs live, how pilots should reference or test them, and the agreed workflow — **not** a credentials question unless that becomes factually true.
- **Coordination:** alignment on how the **LDT Toolbox** is prioritised for WP4 with programme/Citiverse contacts **remains the intended next step**; nothing new to record in-repo this fortnight.

### 3. Federation of datasets through SIMPL for testing/usage of cities in experimentation facilities/pilots:

- **No SIMPL connector, federated dataset integration, or runtime data-space usage** landed in the repo this period.
- **Standing position unchanged:** city-scale pilots remain a **strategic fit** for **Smart Communities Data Space** / **Simpl-Labs**-style federation; **alignment documentation and assessment** continue until programme entry points for technical integration are explicit *(see SIMPL alignment note).*

### 4. Progress of preparatory activities to transfer technologies/datasets/solutions/services to the EDIC:

- Capabilities stay framed as **modular extensions and services** with **documented topic patterns** for later handover — **no change** at the tagged codebase baseline this fortnight.
- **No formal EDIC transfer milestone** completed; **preparatory boundaries and internal references** continue **pending programme-defined** EDIC and toolbox transfer processes.

---

### Optional compact email block (all four topics in one paragraph)

You can use this shorter form in the same email if you prefer one continuous block instead of four titled sections.

> **1. LDT technological stack** — No new commits since April baseline; consolidated picture remains the 20 April submission (Kit streaming, navigation/POI, media/seasons, Cesium, AI context, companion). Toolbox handover list and contribution channel unchanged.  
> **2. Reuse/testing LDT solutions** — No EU building dataset use; no packaged LDT consumption in-repo; next steps still depend on programme clarity on hosting, testing path, and workflow (not credentials unless true). LDT Toolbox alignment with WP4 still the intended coordination step.  
> **3. SIMPL** — No connector landed; strategic fit and alignment assessment unchanged until programme entry points are explicit.  
> **4. EDIC** — Modular extensions/services framing unchanged at baseline; no formal EDIC milestone; preparatory work continues pending programme transfer definition.

---

## Pattern for **future** fortnights

Reuse the four headings above. Under each, 1–3 bullets max. Prefer facts (what changed, what was tested, what was delivered) over generic claims.

### Wording guardrails (reduce follow-up questions)

These bullets are read by programme officers who do not sit in your technical meetings. **Compressing nuance into a short clause often reads as a different problem than you meant** (e.g. “access” sounds like credentials or a gatekeeper block, when you meant uncertainty about **where** toolbox outputs live, **how** WPs should consume them, or **which** contribution channel applies).

- **Do not use “access”** unless you literally mean unavailable credentials, accounts, or legal permission. Prefer: *contribution channel*, *toolbox packaging / location*, *integration path*, *programme process*, *testing expectations*, or *handover format* — whichever matches the real situation.
- **If something is pending**, name **what** is pending and **why** in one short phrase, not a stack of nouns. Bad: *Reuse pending toolbox access and process clarification.* Better: *Reuse of LDT outputs is on hold until the programme clarifies where toolbox deliverables live and how pilots should test or reference them* (adjust to fact).
- **Avoid “/” laundry lists** in a single bullet when the parts mean different things (reuse vs contribution, access vs process). Split into two bullets or pick the dominant message for that headline.
- **Keep headline 1 vs 2 separate.** Contribution to the LDT stack (what you offer upstream) is not the same bullet as reuse/testing of LDT outputs (what you take from the toolbox). Do not merge them into one vague “reuse/contribution pending …” line.
- **“No activity this period” is valid** under any headline. Prefer that over a vague “pending” line when nothing actually moved.
- **Optional forward motion:** If a coordination meeting or agreed next step exists, one short clause (e.g. *Workshop scheduled with … to align toolbox focus*) often pre-empts clarification emails — but only if it is true and non-sensitive.
- **Heavy nuance belongs in standing docs**, not in the email bullet: keep the email factual and point to [wp4_standing_positions.md](./wp4_standing_positions.md) or [LDT_toolbox_contribution_note.md](./LDT_toolbox_contribution_note.md) in a brief parenthetical when needed, instead of inventing a new compressed phrase each fortnight.

| Headline | What EU is asking (in practice) |
|----------|----------------------------------|
| 1 | New or continued use of open tech, AI models, or shared tooling. |
| 2 | Use of LDT outputs (datasets, components) in your pilot. |
| 3 | SIMPL and federated city / experiment data. |
| 4 | Steps toward making results reusable via EDIC. |

---

*Last updated: wording guardrails for programme-facing bullets; tag + archive workflow; standing positions; Cursor rule `wp4-biweekly-reporting.mdc` (April 2026).*
