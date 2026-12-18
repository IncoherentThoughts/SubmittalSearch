# SubmittalSearch: design

A local, read-only browser for past SystemDraw (Visio) submittal jobs: find a shape, open any job's sheets
instantly, follow cables to their mates, and search every label and text box with clear highlighting.
It replaces a hosted web page (now frozen) with a program that reads only local storage.

Decisions below were settled in a design interview on 2026-12-15. Numbers (Q1…Q29) refer to that interview.

## Runtime and layout

| Decision | Choice |
|---|---|
| How it runs (Q1, Q22) | Small Python server on `localhost:8790`, opened as a browser tab. A desktop / Start-menu shortcut starts it, or just opens the tab if it is already running. No auto-start at login. |
| Hosted page (Q2) | Frozen: no more publishing. This app is the only copy that gets updated. |
| Code vs data (Q3) | This repo holds code and docs only. Generated job data (sheet SVGs, thumbnails, search index) lives outside the repo, in a folder set in `config.local.json` (git-ignored). Shape catalog and parts catalog are read in place from the tools that build them (Q21). |
| Tags (Q12) | Stored in a local JSON file the app reads and writes. One-time import from the hosted page's database. |
| External dependencies | None at runtime: fonts bundled, no CDN, no hosted runtime. |
| Writes | Never to SharePoint or the job drawings. The app is read-only apart from its own tags / synonyms files and the Estimating section's own data (uploaded estimate copies, checks, overrides, comments). |
| Sections (decided 2026-12-18) | Two sections: **Submittals** (today's tabs: Shapes, Parts, Field examples, Jobs) and **Estimating** (Estimates now, more estimating tools later). See › Estimating. |

## Page coverage (Q4, Q13)

- Every **foreground** page of every drawing file in a job is rendered (backgrounds and title-block pages are not
  separate sheets).
- Excluded: duplicate files (`000N_` copies, template stubs) listed in the QC exclude list, and pages blank after rendering.
- From `01 - Submittal Drawing` only the **Cover** and the **BOM** (Summary Bill of Material, or Bill of Material)
  are kept. Template pages (Table of Contents, Symbol Legend, Wire Specifications 1–3, Sample Graphics) are skipped
  entirely: not in the TOC, not in search. An 01 page whose name is not on that template list is kept, not dropped.
- Sheet label = sheet number from the page's `PageNumberBlock` shape + page name (e.g. `9.0 EFH Control`);
  page name alone when there is no number block (~15% of pages).

## UI

The existing Shape Finder UI (Shapes, Parts, Field examples tabs, theme, tag chips) is kept as is, plus a **Jobs** tab (Q5).

**Job list (Q7, Q14)**: searchable list of jobs (name, job number, design engineer, PM, first-issued date),
newest first, filters as you type. Grid / list toggle. Grid cards show one thumbnail per job, picked at random
at build time from sheets outside 01 Submittal, then fixed; a card action re-rolls it.

**Job viewer (Q6)**
- Opening a job shows the full-width TOC: sections = drawing files (01 Submittal, 02 Schedules, …), each
  collapsed to its sheets.
- Clicking a sheet loads **only that sheet**; the TOC docks to a collapsible left panel with the current sheet
  highlighted. Center: the sheet with pan / zoom (fullscreen available). Right panel: job details and search results.
- ← / → (keys and buttons) go to the previous / next sheet, crossing section boundaries.
- Navigation as in Visio (2026-12-17): the wheel scrolls up / down, Shift+wheel scrolls sideways, Ctrl+wheel zooms
  at the pointer; a left drag still pans. PgDn / PgUp go to the next / previous sheet, alongside → / ←. Not
  Visio's Ctrl+PgDn / Ctrl+PgUp or Ctrl+Shift+W: the browser keeps those (switch tab, close the window).
- Wheel zoom toggle (2026-12-17): a toolbar button after Grid lines (mouse with up / down arrows) and Z switch the
  wheel between zooming and the Visio scroll above. On by default: the wheel zooms at the pointer, Shift+wheel scrolls
  sideways. Ctrl+wheel zooms either way, so a touchpad pinch still zooms. One setting for every sheet, like the grid.
- Details panel: click-to-copy (no toast) for the job number and the folder the source drawing is in (not the file), to open it in Visio by hand (Q20).
  The sheet name is plain text.
  No "open in Visio" button.
- Field examples open in this viewer at the right sheet, with their highlight boxes.

**Jump to mate (Q11)**
- Clicking a cable end highlights it and shows `→ mate: sheet X`. Clicking that (or `M`) loads the mate's sheet,
  zooms to the mate and flashes it. Back (`Alt+←` or a button) returns.
- Mates resolve through the cable's `User.ShapeMateID` → the mate's UniqueID, within the same drawing file.
- Survey of the current index (5,507 cables): 28% mate on the same page, 43% on another page of the same file,
  28% dangling (the GUID exists nowhere: page copied in SystemDraw), ~1.5% only match a stale copy in another file.
- Dangling / unresolved: show **"mate unknown"** plus the cable's stored `MateGridLocation` hint (e.g. `4.2, D2`).
  Never guess.

**Often attached to (Parts tab, 2026-12-17)**: a part's details panel gets an "Often attached to" cell under the
part's header: thumbnails of up to three stencil shapes the part is most often found attached to in past jobs (glued
to it, or at the other end of a cable or line glued to it), most jobs first, each linking to that shape on the Shapes
tab. Hidden when there are none. Built by `engine/build_attached.py` (engine/README.md › Parts attached to shapes).

**Copy to Visio (#66, decided 2026-12-17)**
- Select shapes on one sheet in the viewer, press Copy, then Ctrl+V in Visio: the shapes paste as real shapes
  (master, shape data, SystemDraw cells), without opening the source drawing. One sheet per selection.
- A page can't write Visio's format to the clipboard, so the local server does (`ctypes`). It writes only
  `Visio 15.0 Shapes`: a small `.vsdx` package (document part, the masters used, one page holding the shapes) built
  from the drawing's local copy with no Visio, following the package's relationship files and slicing the raw XML.
  Shapes keep their source IDs, UniqueIDs and position. Glue between copied shapes is kept; lines glued to shapes
  outside the selection paste unglued, as with Visio's own copy.
- Never copied: cables, cable far ends and cable zones (`User.ShapeClass` Cable / Cable Dup / Zone, the shape's own
  row else its master's top shape), lists (embedded Excel objects) and page guides. The app says what was left out.
- Writes nothing to disk; never touches the source folders.
- Viewer (as in SystemDraw / Visio): click a shape selects just it (the Shape panel shows its name as before); a click
  off the selection clears it. Shift+click adds / removes (Shift+drag still selects text). Right-drag box-selects the
  shapes wholly inside it (Shift adds); a left drag still pans. Ctrl+A selects every copyable shape on the sheet, or
  none when all are. Ctrl+C copies (selected text copies as text). Esc clears, then goes up as before. A right click
  without moving opens a menu with the same actions and their shortcuts. Excluded shapes can't be selected and get
  no outline; clicking a cable keeps the mate bar and clears the selection. Changing sheet clears it.
- On the drawing: a tight outline round each selected shape and one rectangle round the whole selection, in the
  Selection colour, constant in screen pixels. Rotated shapes get an upright box.
- Selection bar: anchored bottom-left of the sheet, in the mate bar's place (stacked above it when both show; the
  picture note sits under both): `n selected · Copy · ×`. After a copy it resizes and turns green (`--p1`, dark text)
  to read `n shapes copied` (plus what was left out), then fades after about a second. The selection stays; the bar
  returns when it changes. No toast; errors show in the bar in the accent colour until dismissed.

**Jobs home panel (decided 2026-12-17)**: chosen from a throwaway prototype on branch `prototype/home-stats` (three
layouts, A Fetch / B Column / C Banner, plus a palette tweak panel). Layout A won; B and C were dropped.
- What and when: a fetch-style stats panel (like a terminal's system-info banner) in place of the big first job card.
  Shown on the grid with no filter and the Newest sort; hidden while filtering or under another sort. Not in list view.
- Layout: no cell: it sits on the page colour (no panel, no shadow). Three cards wide and two rows tall, so the top
  two rows keep one column of job cards beside it; two wide when the grid only has two columns (logos then side by
  above the lines), one wide with the bars stacked when it has one. Side padding
  `clamp(24px, 5%, 72px)`.
- Top block, centred: the app mark (180px) above the company wordmark (320px wide, so its tagline reads), recoloured
  to the palette (wordmark in `--ink2`, its swoosh in the accent); to the right, the title and the stat lines.
- Title: `submittal@search`, like a fetch `user@host` line: bold mono 18px, `submittal` in the label colour, `@search`
  in the text colour, one thin (1.5px) underline under the name only, then a blinking block cursor after a space.
- Stat lines: label, value, then a grey detail. No `·` separators.

  | Label | Value | Detail |
  |---|---|---|
  | Jobs | job count | `n in progress` |
  | Sheets | sheet count | `n drawings` |
  | Span | first → last issued month | |
  | Latest | newest job's name (opens the job) | its job number |
  | Shapes | stencil shapes in the catalog | `in stencils` |
  | Search | shapes on sheets in the search index | `shapes on sheets` |
  | Tags | tag count | `n synonyms to review` (opens the review) |
  | Refreshed | date the library was last built | |

  Not shown, by decision: design engineers (line or bars) and a cables line.
- Type: the whole panel is monospace, the app's mono stack (IBM Plex Mono, else the system mono). Values 16px, labels
  12.5px mono caps in the label colour (the accent), details 14px.
- Under the lines, a strip of six swatches (the Rust & slate set below).
- Bars, three across under a thin rule and smaller than the lines (10px headings, 6–7px bars, 11px legends):
  Jobs per year (one bar per year, accent ramp, newest strongest); Cable mates, one stacked bar with a legend
  (same sheet / other sheet in the mate ramp, unknown neutral); Sheets by kind, one stacked bar with a legend (the five
  commonest drawing kinds in Rust & slate, Other neutral). Neutral is `--line2`.
- Palettes (muted, a step off the app's; the bright part colours were tried and rejected here):

  | Set | Light | Dark |
  |---|---|---|
  | Rust & slate | `#9a5b3e` `#b48b5e` `#52707c` `#7f8b8d` `#735c50` `#a98a63` | `#b77455` `#c7a176` `#7392a0` `#9eaaac` `#957b6e` `#c2a37c` |
  | Accent ramp | accent mixed toward the page: 100 / 78 / 60 / 46 / 34 / 24% | same |
  | Mate ramp | mate mixed toward the page: 100 / 72 / 50 / 34 / 24 / 16% | same |

- Data: one server endpoint computes the numbers once per run from the job index, manifests, mates, search index,
  shape catalog, tags, synonym queue and build report.

**Page background (decided 2026-12-17, same prototype)**: a dot grid under the whole Jobs page, behind everything.
- Shared from the shell (`ui/shell/dots.js`, `dots.css`): the Estimates tab (home list and viewer) has it too; only the
  Jobs list drives the parallax, so elsewhere the grid stays put.
- Dots every 22px, drawn on a canvas. At rest: cream at 15% on dark, ink at 16% on light.
- Pointer light: dots within 150px of the pointer brighten softly (to 38% dark / 32% light), only over empty page:
  never over a job card, a list row, a panel, a control or the sheet.
- Animation: **cable trace**: a short run of dots lights along a row or column, turns 90° once or twice, and leaves a
  fading trail; one every 2.5–4.5 s. Tried and not chosen: breathing, diagonal sweep, twinkle, pointer ripple, scan
  line, search pulse, drift, constellations, wake trail, data rain, clock tick.
- It reads as truly behind the page:
  - Scroll parallax: the grid (and the traces on it) moves at a third of the job list's scroll speed.
  - Contact shadows: job cards and panels cast a soft, wide shadow onto it (deeper in dark mode).
  - Occlusion: every surface with a fill (cards, panels, the search box) hides the dots under it, and dots within
    about 34px of its edge fade toward it.
  - Halos: what is drawn straight on the page (the mark, wordmark, title, stat lines, swatches, bars, header logo,
    tabs and tools) has no box round it. Instead a soft fuzz in the page colour follows each glyph and shape (stacked
    drop-shadows, about 10px), so the dots fade out just round it and show again in the gaps between words, rows,
    bars and inside the cog.
  - A trace that runs under a card, or out from under one, leaves a short glow at the card's edge.
- Reduced motion (decided when built, #94): no cable traces or edge glows, no parallax (the grid stays put), and the
  title's cursor stops blinking. The dots, the pointer light, the shadows, the occlusion and the halos stay.
- Cost: the canvas redraws only while something moves (the pointer light fading, a trace, a scroll) or when the layout
  or theme changed.

**Look (#12, decided 2026-12-15)**: chosen from the UI prototype on branch `prototype/ui-12`
(`ui/proto/`, three layouts plus a palette tweak bar). It replaces the Shape Finder look above; the tabs and features stay.
- Layout: **Bento**: hard-cornered cells (6px corners) on a 16px gap ("Airiest" spacing), Airy density.
- Header (#73, decided 2026-12-17 from a throwaway prototype of five layouts): a **chromeless strip**, not cells: logo, tabs,
  search and tools sit on the page colour; the search box is one rounded panel-coloured pill, left-anchored next to the tabs. A tab's filter checkbox
  (SystemDraw only, Standard only, With drawings only) sits inside the pill at its right end, after a thin divider. The selected
  tab is the filled accent chip, and hovering an unselected tab shows the same chip.
- Colour roles, light / dark:

| Role | Light | Dark | Used for |
|---|---|---|---|
| Page | `#e7e7e7` | `#1a1511` | background |
| Panels | `#fefbf9` | `#342e29` | cells; text `#1f1d1e` / `#f0e8da` |
| Accent | `#ad5130` | `#b85a36` | active tab, hit counts |
| Card label | `#7d4c1f` | `#7d4c1f` | filled name area of job cards |
| Headers | `#5e4434` | `#5e4434` | header cells: Jobs details, the ESTIMATE card, estimate block headers (2026-12-18: a deeper, less orange brown than the card label) |
| Bands | `#ad5130` | `#b85a36` | highlight cells |
| Mate | `#3e778e` | `#3d6888` | mate bar, mate highlight on the sheet |
| Selection | `#2f5f86` | `#4f80a8` | selected shapes, the selection bar (#66; the Steel blue pair, the darker one in dark mode so it shows on the sheet's paper) |
| Changed | `#3e778e` | `#3d6888` | overridden estimate values: the ring round a changed cell or field, chips on coloured cells (E14, #102). The Mate blue since 2026-12-18 (was mauve, which clashed with the band); as text and lines on the dark panel a lighter step, `#7fa6c4` |
| Parts 1–5 | `#c47455` `#8b933e` `#0fa196` `#618dce` `#b273ac` | `#e19678` `#aab266` `#54bfb4` `#83adea` `#cf94c9` | search part chips and hit boxes |

  Text on the accent, card label, header, band, mate and changed colours is cream `#f7efe3`; on part colours `#1c1714`.
- Thumbnails: light mode shows them dark (dark-theme panel colour, linework inverted to light); dark mode shows them
  on light paper, dimmed. Full sheets in dark mode are dimmed, not inverted.
- Logo: the app mark, an accent-orange figure in a stone cog (`#ad5130` on `#aaa4a0`; dark `#b85a36` on `#5e564f`).
  The same mark is the tab icon and the desktop shortcut icon. Other assets keep the Steel blue pair (`#2f5f86` / `#86a9c4`; dark `#8db3d4` / `#4f80a8`).
- Type: Switzer (Segoe UI fallback) + IBM Plex Mono; small labels in mono caps.
- Outside hits on a sheet: dimmed at medium strength (50%). Shapes tab opens without the landing scene.

**Guide (Q29)**: a `?` button by the search box (and the `?` key, and a header link) opens a terse reference in the
right panel: search syntax with one example each, highlight colors, keyboard shortcuts, synonym review.

## Search

**Scopes (Q8)**: Page, Section, Job, All jobs. Default: Job when a job is open, All jobs on the job list.

**Two search boxes (decided 2026-12-17)**: the header box searches the catalog of the tab it is on: all jobs, or
on a field example's sheet all field examples. Entered from inside a job or drawing it leaves the drawing for the
results. Its text is shared by every tab, and a tab switched to searches it at once. Searching inside a job is
the hits panel's: hidden by default, it opens with Ctrl+F (or when a job is opened from an All-jobs result) at the
top of the right column, with its own box under the hits row and the scope menu (Page / Section / Job / All jobs).

**Matching within one part (Q9, Q15, Q17)**
- Case-insensitive. All words of a part must appear, in any order, **inside one shape's text**, so the hit can be boxed.
- Each word matches as a prefix (`chill` → `chiller`); words of 5+ letters also tolerate one typo.
- Rank: exact > prefix > typo. Typo hits get a lighter box.
- Equipment tags match on tag boundaries: `HPC` finds `HPC-1`, `HPC-2A`; `HPC-1` does not find `HPC-10`.
- Quotes (Q26): `"heat pump"` = exact phrase, words in order, no typo tolerance, **synonyms still apply**.
  `="HPC"` = strictly literal (no synonyms).
- No regex.

**Compound searches (Q23, Q24)**
- `"HPC" + "RIB"`: every part must appear somewhere in the same container, not necessarily on one sheet.
- **Together in**: Job (default) / Section / Sheet, a control next to the search box.
- `- "VFD"` excludes containers that contain the part.
- No OR in v1.
- Results are always listed job › section › sheet so every hit of every part can be stepped through.
  In All-jobs scope, matching jobs show as cards (grid) with hit counts.

**Sequence-of-operation text (decided 2026-12-16)**: left out of search by default; it matched almost every
search and was almost never the wanted hit. A shape is SOO by its sheet's name or by its wording (engine/README.md
› Sequence-of-operation text), so SOO blocks on controller and VFD sheets are left out too, their labels are not.
An **SOO** toggle by the search box searches it as well (off on every page load); a result that left SOO hits out
shows "+N in SOO text", which turns it on.

**Synonyms (Q16)**
- `synonyms.json`, editable, also from the UI.
- Seeded from the team glossary.
- Candidate pairs mined from the jobs (e.g. `HPC (Heat Pump Chiller)`, or tag `HPC-1` labeled "Heat Pump Chiller")
  go to a review list; only approved pairs are used. No guessing from initials alone (HP = heat pump vs horsepower).

**Synonym sources and review (#5, decided 2026-12-16)**
- Sources, all read locally; results only in the git-ignored `<library>/synonyms/`:
  1. **Job text**: `HPC (Heat Pump Chiller)` in one shape; a tag next to its spelled-out name in one shape or in a
     nearby shape on the sheet; **aligned variants**: the same label written both ways across the jobs
     (`OA Damper` / `Outside Air Damper`), including SystemDraw point names and part descriptions on the shapes.
  2. **Schedules and BOMs**: a tag or acronym cell next to its description cell (nearby shapes, same row).
  3. **Parts catalog** descriptions (sd-parts `catalog.json`).
  4. **Team glossary** (seeds approved groups, as before).
  5. **Estimates, scopes and specs**: PDFs and workbooks under the folders in `engine.doc_dirs`; abbreviation
     tables (`AHU   Air Handling Unit`, `AHU - …`, `AHU = …`) and the paren form. Extracted text is cached per file.
  Initials only check a pair, they never make one: both forms must be written down together (or side by side). The
  meaning's words spell the acronym by initials or by a word's first 2-3 letters (CHW = CHilled Water), and are not
  acronyms themselves. Only acronyms that appear on the sheets get cards; frequent ones (3+ jobs) with no candidate
  get a card with no guess.
- **Review** (Jobs › Guide › Review synonyms, `/jobs/synonyms.html`): one card at a time, most jobs first. A card shows
  the acronym, the proposed meaning, where it came from, how many jobs, one or two examples. Choices:
  **Approve**; **type what it means** (approves your meaning, rejects the guess); **I don't know** (kept out of search,
  comes back at the end of the queue); **Skip**; **Back**. The owner reviews every card; nothing is auto-approved.
- **Several meanings** per acronym are allowed (HP = heat pump, HP = horsepower). A hit found through a synonym is
  labelled with the meaning it matched.
- Decisions live in `candidates.json`; the review screen rewrites the `source: "review"` groups of `synonyms.json`
  from them, so Back can change any earlier answer. Glossary and hand-made groups are never touched.

**Highlighting (Q10, Q25)**
- On the sheet everything else dims under a 50% page-colour veil (medium strength, #12). Each hit gets a thin outline (constant in screen pixels at any zoom; the shape itself is never restyled) that pulses once; the current hit
  gets a heavier outline and the view zooms to it. The TOC shows a hit count per sheet and a total per drawing.
- One color per `+` part, shown as matching chips in the search bar: peach, teal, mauve, then more.
  A plain search is peach.
- Enter / Shift+Enter (or `n` / `N`) step through hits, crossing sheets when the scope is wider than one page.
- Right panel: results grouped section › sheet, with counts and text snippets; clicking one jumps there.

**Picture shapes (Q18)**: ~2,600 shapes on ~900 sheets are exported as embedded pictures (EMF), so their text is not
searchable. The sheet shows a quiet note: "N picture shapes on this sheet aren't searchable". OCR is staged for later.

## Keeping it current (Q19)

A `refresh` command (and a Refresh button) compares source drawing dates with the local copies, then re-copies,
re-indexes and re-renders **only the drawings that changed**, in a background (hidden) Visio, and picks up new jobs.
In-progress jobs are included and show the drawing's last-saved date. It never runs on its own.

## Estimating (decided 2026-12-18)

A second section of the app, kept apart from the submittal tools so more estimating features can live there later.
Its first tab, **Estimates**, loads a job's estimate workbooks and shows what was quoted: equipment, points with their
I/O types, devices and quantities. It is a checklist to tick off while drawing the submittal, with overrides and comments
where the estimate turns out wrong. Numbers in brackets (E1…) refer to this interview.

**Sections (E1)**
- The header strip gets a section switch left of the tabs: **Submittals | Estimating**. Submittals keeps today's tabs
  and URLs unchanged. `http://localhost:8790/` still opens Submittals (E27, for now); the switch remembers nothing.
- Estimating pages live under `/estimating/<tab>/` (`ui/estimating/<tab>/`), its API under `/api/estimating/…`, its
  server code in an `estimating/` package that registers its own routes, its data in `<data_dir>/estimating/`.
- `server.py` becomes a thin router: each section mounts its routes; today's `*api.py` modules move into a
  `submittals/` package. That refactor lands first, on its own, with no change in behaviour.
- Shared by both: the shell (look, header, theme) and the parts catalog. The sections link to each other only by deep
  link (job number, part ID), never by importing each other's code.

**Workbooks (survey, E2, E10)**
- Two template generations, both read: the old `.xlsm` (points sheet `I;O summary`) and the 2026 `.xlsx` (points sheet
  `IO Summary`, plus a fixed `Parts List` of about 140 device names). Both become one shape: document → equipment blocks →
  points and devices.
- Only the points sheet is read. Costs, labour, wire and conduit, valve and damper dollar amounts, and the freeform
  small change-order sheet are left out (they hold nothing a submittal needs).
- Old format: block header row = name in A, "Total Equipment Quantity =" in H, qty in I. Points: name in A, AI / DI /
  DO / AO counts in B–E. Devices: a list in the same block (M = device, L = qty) beside the points, not tied to them; it
  also holds labour lines (e.g. an area comm run), shown as written.
- New format: block header row = name in A, qty in B, marked `x` in AF. Points: name in A, AI / DI / DO / AO / RNET /
  TPI counts in C–H, notes in I, device qty in J, device in K. A device cell of `AI` / `DI` / `DO` / `AO` means the point
  has no device. Controllers, enclosures and power supplies sit on rows with no point name.
- Point counts are totals for the block, not per unit.
- Device names are estimate shorthand, not part numbers; about a fifth match a catalog part number exactly (controllers,
  zone sensors).
- The job number is not inside the workbook (the old format has a project name and an ESTIMATOR cell; the new one has
  neither).

**Reading rules (E5, E8, E8b)**
- Old format: devices show as the block's device list under its points; never guess which point a device belongs to.
- New format: a device counts as its row's point's device only when its qty is above 0 and it is not a controller,
  enclosure or power supply; otherwise it joins the block's device list (estimators also use column K as a parts list
  beside the points).
- Everything shows as written: no correction of points typed in the wrong I/O column (seen: a block with its DOs under
  AO and AOs under RNET, a one-column typing shift). The fix is an override plus a comment.
- A block whose devices are all qty 0 was listed but not priced (out of scope): greyed, labelled **Not priced**, its
  points still listed, left out of progress unless something in it is checked. A qty-0 device shows greyed.
- Notes show verbatim on their row; an exact catalog part number inside a note links to the part (E9).

**Getting estimates in (E3, E11, E12, E22, E23, E26)**
- A **+** button in the header tools on every Estimating page opens a drop zone: drop files, or click to browse. Each
  dropped file gets a row in the right panel: job (from the library list, prefilled when the file name or project name
  gives it), type (Base / Revision of … / Change order; Base when the job has none yet, else Revision of the newest),
  and **Add**. Several files at once are fine. No folder scanning.
- Stored per estimate in `estimating/estimates/<id>/`: `source.xlsx|xlsm` (untouched copy), `parsed.json`,
  `state.json` (checks, overrides, comments). Estimates stay loaded between sessions; nothing is re-uploaded.
- An estimate can be filed under **No job yet**: it shows on the home list by the workbook's project name, else its
  file name, and can be attached to a library job later from its info card.
- **Delete** (the home list's row menu, 2026-12-18, see Layout) moves the folder to `estimating/trash/`, recoverable by
  hand.
- Job picker (2026-12-18): every Job field (a drop row, an info card) is a text box with a dropdown right under it, the
  box's width and left edge (panel colour, `line2` border, 6px corners, a shadow; job numbers in mono above the name).
  The library list is fetched once and filtered in the page as you type: every word in the job number or name, any
  case, the matched text marked; the job number's matches first, then newest. `↑` `↓` move, Enter or a click picks,
  Tab completes to the highlighted job (else the first), Esc puts the box back. **No matching jobs** when nothing
  matches; **No job yet** heads the unfiltered list, and an empty box picks it. Leaving the box with text that names no
  job puts it back, unsaved. A pick saves at once, as before. Replaces the browser's datalist.
- A linked job opens on the Submittals Jobs tab (`/jobs/#<library id>`, its drawings) from the selected job's name on
  the home list's right panel, and from **Drawings** beside the job number on the viewer's Estimate card (the number
  stays click-to-copy).
- The home list's right panel: the count cell shows only the count (no `jobs · documents` line); with nothing
  selected nothing follows it (the keys are in the Guide).

**Several documents per job (E13, E18, E19)**
- A job opens on its **Base** estimate. Base, its revisions and change orders are each viewable on their own.
- A revision's changes show on Base as chips: a Base row the revision changed, added or removed gets `R1` (mate colour,
  like jump to mate) opening that row in the revision; a block only in the revision gets one "added in R1" line.
- A change order's rows matched to a Base block by equipment name show as one chip on that block (`CO1 · +3 pts`); new
  equipment shows as one line at the end.
- Opening a revision or change order shows it in full, with its differences from Base marked. No merged view.
- Checks, overrides and comments are shared by Base and its revisions, matched by equipment name + row name: one
  checklist per job. A row a revision changed is unchecked again with "re-check: changed in R1". A later revision upload
  carries everything over and lists what didn't match. Change orders keep their own checks.

**Overrides and comments (E6, E14, E15)**
- Every field of a row can be overridden: equipment name and qty, point name, I/O counts, device, device qty, notes.
  Rows can be added (marked Added) and removed (kept, struck through, marked Removed). The workbook is never edited.
- Overridden values show in the **Changed** colour role (the Mate blue since 2026-12-18; was mauve): the changed table
  cell, or the row card's field, is ringed in it (no bar at the row's or field's edge), with a dot by a changed field's
  label. Hover shows the estimate's value; the row card shows estimate vs override with **Revert**.
- Editing needs no Override step (2026-12-18): a selected row's fields (and its block's name and units) are editable in
  the row card at once; Enter or leaving a field saves it, Esc puts it back. Double-clicking a table cell edits it in
  place, through the same override: Enter or leaving saves, Esc cancels, Tab / Shift+Tab save and move to the next /
  previous editable cell. A changed field is marked in the Changed colour once saved.
- Inserting rows (2026-12-18): a right click on a table row (or the menu key) selects it and opens a small menu, as in
  Excel: **Insert row above**, **Insert row below**, then Comment…, Revert (Delete row on an added row) and Remove /
  Restore. Revert, Delete row and Remove act at once, no confirm (2026-12-18), from the menu and from the row card's
  buttons alike; only the `R` key still asks first. An inserted row is blank (no name, no values), marked Added, and sits exactly where it was inserted (stored
  as the row it follows, `after`; the end of its list when that row is gone). It is a point row, or a block-device row
  when inserted next to one. Its name cell opens in place to type in; Esc on it while still blank takes it out again.
  The row card's **+ point** / **+ device** links are gone; the block header's **+** still adds a blank point at the
  block's end.
- Renaming equipment (2026-12-18): double-click a block header's name to edit it in place (Enter or leaving saves, Esc
  cancels; a single click on the name still folds the block, a moment later), or right-click the header for
  **Rename**, **Revert name** (when renamed) and **Insert row** (a blank point at the block's end). It is the block's
  `name` override, the same as the row card's Equipment field; the TOC, the header bar's title and find show the new
  name. On the header an overridden value is ringed in a lighter step of the Changed blue (cream text), readable on
  the brown in light and dark.
- Comments attach to a block or a row, any number each: text, an optional source (document and page or sheet, plain
  text, e.g. where the evidence was found) and a date. A marker on the row; the comments in the right panel; an
  **All comments** list per estimate.

**Catalog links (E7, E24, E25)**
- A device name that is an exact catalog part number links automatically. Others get a one-time **pick part**, kept in
  an editable name → part map (`estimating/aliases.json`) used by every estimate.
- One picker for both picking a part for a name and swapping a row's device: catalog search, standard parts first,
  plus **Use as typed** for a device not in the catalog. Picking for a name updates the map; swapping overrides that
  row only. It asks which you mean when it could be either.
- A linked device shows a part card: part number, manufacturer, description, category, standard-part tag, cutsheet link
  if the catalog has one, and **Open in Parts** (the Submittals Parts tab at that part).

**Estimator (E17)**: set in Estimating only: from the old format's ESTIMATOR cell, else the file's author offered as a
suggestion to confirm, else blank; always editable there. The Submittals Jobs details panel shows a read-only
**Estimator** row under PM, from `/api/estimating/jobs/<number>`, linking to the job's estimate.

**Layout (E16, E20, E21)**: the Jobs viewer's frame, main focus in the centre, secondary information and navigation in
panels.
- Estimates home: the list of jobs with estimates (name, number, estimator, documents, overall progress), newest first,
  filtered as you type.
- Estimates home landing panel (2026-12-18, placement in review): the Jobs home panel's fetch look (the shared
  `ui/shell/fetch.js`, `fetch.css`; title `submittal@estimating`) with estimate numbers from `/api/estimating/stats`:
  Jobs, Documents (revisions, change orders), Points (the workbooks' I/O totals of each job's current documents, priced
  blocks only), Progress, Completed, Latest, Added (this month, last date), Estimators; bars: Points by type, Jobs by
  progress, Added per month. Shown while the box is empty and nothing is being added. It stands in a slim left
  column (180px; 160px under 1100px wide) pulled toward the page edge, on the page colour, without the logos or title
  line, its lines and bars stacked tight, scrolling with no visible scrollbar (picked 2026-12-18 from four placements: right column, band over the list, as on Jobs, left column).
- A click on empty space (the blank list under the rows, the page, the empty right column) clears the selection, as
  Esc does.
- Home list rows (2026-12-18): a click selects a job (its documents' info cards on the right: job, type, estimator; no
  Open or Delete buttons there any more); a click on the selected row opens its Base, and so does the **Open** button
  that fades and slides in at the far right of the selected row. A right click (or the menu key) opens the row's menu:
  **Mark completed** (every row of every document of the job ticked, 100%; a Not priced block only if already started),
  **Reset** (every tick cleared, 0%; shown for any job with progress) and **Delete…** in red. Each opens a confirm
  dialog centred over the whole page on a scrim (Cancel / the action; Reset and Delete in red): they overwrite or remove
  and can't be undone from the app. Delete lists a job's documents, all ticked, so one can be kept.
  The menu and dialog are one shared module (`ui/shell/menu.js`, `menu.css`): panel colour, 6px corners, shadow; arrows,
  Home / End, Enter, Esc; closes on a click outside, a scroll or a resize.
- Left panel: TOC of documents (Base, R1, CO1, each with progress) and their blocks; **hidden by default** (`T`).
- Centre header bar: block prev / next, title (`AHU-1 · 3 units`), document chips (`Base · R1 · CO1`); no I/O totals
  (2026-12-18: they sit in each block's column titles);
  Hide checked, expand / collapse, fullscreen.
- Right column of collapsible cards: **FIND** (while searching), **ESTIMATE** (job, number, estimator, file, type,
  progress, All comments), **ROW** (the selected point or device: part card, estimate vs override with Revert,
  comments, R / CO chips).
- Centre stage (#106, decided 2026-12-18): chosen from a throwaway prototype on branch `prototype/estimates` (three
  layouts). **A, stacked document** won: every block scrolls in one column under a sticky block header, and the header
  bar's title follows the block in view. Dropped: **C** block cards → table (a grid of block cards with progress, one
  opens its table, Esc goes back) and **D** points-first (one table of every point grouped by block, type and device
  filter chips).
- Block header (header colour, cream text): the "all" box, the equipment name, its units (`AHU-1 3 units`) and pills,
  progress at the right. No `·` separators and no I/O totals. A change order on the block is one pill,
  `Change order +3 pts`; equipment only in a revision or change order is one line at the end, name, units and a pill
  (`Added in R1 +4 pts`, `New in change order +2 pts`).
- The block's I/O totals sit in its table's column titles (`AI 9  DI 12 … TPI 0`, zero totals faint). Faint vertical
  lines between columns.
- Checkboxes are plain squares: an outline, filled with the text colour and a thin tick when checked (no coloured,
  emoji-like boxes). The selected row is a solid fill in the Selection colour, with no bar at its edge.
- Document chips: one pill of `Base` `R1` `CO1`, the open one filled in the accent, no dots between them.
- Progress bars coloured by completion (2026-12-18), the same bar everywhere (home list, ESTIMATE card, block headers):
  none checked, the grey track only; up to a third red (`#b34a3c` / dark `#d8705c`); up to two thirds yellow (`#c2962c` /
  `#d6b052`); then green (`#6c8f3c` / `#9cba64`); every row checked the Selection colour (`--blue` in dark mode). On header-
  and band-coloured cells a brighter set: `#f08a76` `#f0c766` `#b4d47a`, done `#a9cbe8`.
- Key hints (2026-12-18): buttons carry their key in the tooltip only (Comment `C`, Revert `R`); the one chip left on a control is Hide checked `H` (`.kbd`, as in the Guide).
- Right column as solid cells, like the Jobs details: **ESTIMATE** in the header colour, **ROW** in the band colour
  (block, R / CO chips, estimate vs override with Revert, the row's fields editable in place, Comment), then the part laid out
  as on the Parts tab (header-colour cell with the part number and its blue `STANDARD` tag, the standard-part cell in
  the mate colour), or **Pick part** when the device isn't a catalog part, then **Comments** on the panel colour.
  Each folds like the Jobs details. The column keeps room for the cells' shadows (a scroll box must not clip them).
- Section switch: a small segmented pill (`SUBMITTALS` `ESTIMATING`, mono caps) right of the logo and left of the tabs.
  The Estimating pages keep the Jobs page's dot-grid background.
- Each row has a checkbox, each block an "all" box. Checked rows stay in place, dimmed; **Hide checked** hides them.

**Keys (E28, E29)**
- `/` focuses the open tab's search box, on every tab of both sections. In Estimating: on the home list it filters
  (job name, number, estimator); inside an estimate it finds point names, devices and notes across its documents,
  Enter / Shift+Enter step through the hits.
- Inside an estimate: `↑` `↓` rows, `Space` check, `E` edit the selected field (the focus in the row card's field of the cell last clicked), `C` comment, `R` revert (with a
  confirm; the Revert button and menu item act at once), `T` TOC, `H` hide checked, `Esc` up. All listed in the Guide.

## Build order (Q27)

Each phase is usable on its own.

1. **Port**: today's Shape Finder runs locally (local tags, bundled fonts, catalogs read in place). Hosted page frozen.
2. **Jobs**: render the remaining sheets (and 01 Cover / BOM), Jobs tab, TOC viewer, prev / next, thumbnails,
   jump to mate. Field examples open in the viewer.
3. **Search**: index, scopes, matching, `+` / `-`, highlighting, synonyms and review, guide page.
4. **Refresh**: update command and button.
5. **Estimating** (2026-12-18): sections refactor, estimate parser, upload and storage, layout prototype, viewer and
   checks, overrides and comments, revisions and change orders, catalog links, estimator row (the
   `phase 6: estimating` issues).

## Staged for later

- OCR of picture shapes (Q18), if searches miss text inside them.
- OR operator in compound searches (Q24).

## Facts this design rests on (survey, 2026-12-15)

- 118 jobs indexed; 2,233 foreground pages (3,521 incl. backgrounds); 1,288 already rendered. Render cost ≈ 8 s / page
  per hidden-Visio worker.
- Rendered SVGs keep shape text as real `<text>` / `<tspan>` and keep Visio shape IDs (`v:mID`, slimmed to `data-s` /
  `data-m`), so hits and mates can be boxed and zoomed to.
- `01 - Submittal Drawing` pages repeat no other file's pages: cover, TOC, legend, wire specs, BOM.
- Only the current copy of each drawing exists in a job folder; there are no revision files.
- A render skip-list bug (`'02 - Schedules'` did not match `2 - Schedules.vsdx` / `0002_2.0 Schedules`) rendered some
  schedules anyway; the Phase 2 render pass replaces that skip list.
