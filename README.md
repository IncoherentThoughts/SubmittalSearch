# SubmittalSearch
Comprehensive guide to shapes and wiring in submittals.

A local, read-only browser for past SystemDraw (Visio) submittal jobs: a shape finder, a job viewer with a
sheet TOC and jump-to-mate on cables, and text search across a sheet, section, job or every job.
Nothing opens Visio when you use it: every sheet is pre-rendered.

- Design and decisions: [DESIGN.md](DESIGN.md)
- Work plan: the repo's issues, labelled by phase.

## Status
Phase 1 (port): the Shape Finder (Shapes, Parts, Field examples tabs) runs from a local server with local data.
Phase 2: the **Jobs** tab (`/jobs/`): job list, TOC, one-sheet viewer; field examples open there with their boxes.

## Start
Double-click the **SubmittalSearch** shortcut (Desktop or Start menu). It opens `http://localhost:8790/`,
starting the server in the background first if it isn't running. From a terminal:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File start.ps1
```

The server keeps running in the background (`pythonw`); it logs to `server.log` here. To stop it, end the
`pythonw.exe` process whose command line is `server.py`. Run it in a console instead with `python -I server.py`.

## Setup (once per machine)
Requires Python 3.10+ (standard library only).

1. Copy `config.example.json` to `config.local.json` (git-ignored) and set:
   - `data_dir`: the job library folder (see Data below).
   - `parts_tool`: the parts tool folder. Its `data/catalog.json` is served as-is, after the tool's
     `catalog.py check` has run (once per server start).
   - `port` (default 8790); `python` (optional; defaults to the interpreter running the server).
   - `source_root` (optional): the folder holding the job drawing folders. Used to build the drawing path the
     Jobs viewer copies on click, and by Refresh to compare drawing dates and copy changed drawings (read only;
     the app never writes there).
2. Fill the data folder. The first time, split a saved copy of the old hosted page into it:
   `python -I tools/import_page.py <saved index.html> <data_dir>/shapefinder`
3. Create the shortcuts: `powershell -NoProfile -ExecutionPolicy Bypass -File tools/make_shortcuts.ps1`

## Data
This repo holds code only. Everything below lives in `data_dir` and is never committed:

| Path | What |
|---|---|
| `shapefinder/data.js` | Shape catalog (`DATA`, `IMGS`), from `tools/import_page.py` |
| `shapefinder/site.js` | Organization wording shown by the page (`SITE`): logo alt text, guide rows, etc. |
| `shapefinder/mark.svg` | Header mark (light colours; the shell swaps in the dark pair) |
| `shapefinder/favicon.svg`, `favicon.ico` | Tab icon (SVG follows the system theme) and the desktop shortcut icon |
| `shapefinder/logo.svg` | The imported page's logo, from `tools/import_page.py` (no longer shown) |
| `shapefinder/*-scene.html` | Landing-page animations |
| `fx/data.json`, `fx/svg/` | Field examples index and sheet renders. Each Every job sheet needs a `key` and shape `hl` ids to open in Jobs (built outside this repo) |
| `fonts/fonts.css` (+ font files) | Optional. Without it the page uses system fonts (Georgia, Consolas, Arial). |
| `tags.json` | Your tags, written by the app |
| `standard_parts.json` | Optional. The company standard parts list (`{meta, parts:[{PartNumber, Manufacturer, Description, Category, Subcategory, Distributor, Range, Signal, <Distributor>Price…, Notes, Tags, Link, Preferred}]}`), copied from the standard parts site. Parts tab: mate-coloured tag and the "Standard only" box; matched to the catalog by part number. Without it the box is hidden. |
| `jobs/` | Job library: per-job manifest, sheet SVGs, thumbnail; `index.json`. Built by `pipeline/` |
| `report.md`, `_render/` | Library build report; render logs |
| `search/`, `mates/`, `synonyms/` | Search index, cable mates and synonym list, built by `engine/` |
| `shapes/` | Per job: master names, every top-level shape's box, and the shapes Copy to Visio leaves out (`engine/build_shapes.py`) |
| `estimating/` | The Estimating section's own data, made the first time the section is used: uploaded estimates, and `aliases.json`, the device name → part map every estimate shares (editable by hand; `estimating/catalog.py`) |
| `parts/attached.json` | Per part number: the stencil shapes it is most often attached to in past jobs (`engine/build_attached.py`). Parts tab: the "Often attached to" panel. Without it the panel is hidden. |

## Sections
Two sections, switched in the header strip (**Submittals | Estimating**, left of the tabs). `server.py` is a thin
router: it serves what both share (shell, brand, fonts, parts catalog) and mounts each section's routes.
- **Submittals** (`submittals/routes.py`, `ui/index.html`, `ui/finder/`, `ui/jobs/`): Jobs, Shapes, Parts, Field
  examples. `/` opens it.
- **Estimating** (`estimating/routes.py`, `ui/estimating/<tab>/`): pages at `/estimating/<tab>/`, API under
  `/api/estimating/…`. One tab so far, Estimates (`/estimating/estimates/`), still empty.

## Refresh
The Jobs tab's refresh button (top right) opens the Refresh panel: **Check for changes** compares the source
drawings' dates with the local copies and lists what is new or changed (writes nothing); **Update** copies, renders
and re-indexes only those drawings, adds new and in-progress jobs, and reloads the job list when done. The same from
a terminal: `python -I pipeline/refresh.py --dry-run`, then without `--dry-run`. It never runs on its own. Each
drawing's last-saved date shows beside it in the job's contents. Details: [pipeline/README.md](pipeline/README.md).

## Jobs tab
`ui/jobs/` (served at `/jobs/`), data through `submittals/jobsapi.py`, read-only. Deep links: `#<job>` (TOC),
`#<job>/<section>/<sheet>` (a sheet), plus `/fx/<shape type>/<n>` for a field example's boxes.
Keys: `←` `→` sheet (across sections), `F` fullscreen, `0` fit, `+` `-` zoom, `T` sheets panel, `/` filter, `Esc` up.
Jump to mate (`ui/jobs/mates.js`, data `/api/mates/<job>`): click a cable end, then the mate bar or `M`; `Alt+←` or
the bar's Back returns. Unresolved mates show "mate unknown" with the stored grid hint.
`ui/jobs/sheetview.js` is the pan / zoom sheet stage with an overlay for boxes, shared with search and mates.

## Copy to Visio
`POST /api/copy-shapes {sheet, shapes: [ids]}` (`submittals/copyapi.py`) puts top-level shapes of one sheet on the Windows
clipboard in Visio's own format (`Visio 15.0 Shapes`, a small `.vsdx` package built by `engine/vsclip.py` from the
drawing's local copy in `<sd_history>/_mirror`, no Visio). Ctrl+V in Visio pastes them as real shapes, at their
source position. Cables, cable far ends, cable zones, lists (embedded Excel) and guides are never copied; the
response says what was left out and why. The shape index (`engine/build_shapes.py`) gives the viewer every shape's
box and which ones are excluded.
In the viewer (`ui/jobs/select.js`): click / Shift+click / right-drag to select, `Ctrl+A` all, `Ctrl+C` or the
selection bar's Copy, `Esc` clears; a right click opens the same actions as a menu. The bar sits bottom-left of the
sheet (`SheetView.dock`, shared with the mate bar and the picture note).

## Shared shell
`ui/shell/` (served at `/shell/`), taken from the Jobs tab: `shell.css` holds the look (colour roles light / dark, bento
frame, header widgets, `.kv`, `.cp`, `.scroll`, `.empty`); `shell.js` the header builder
(`Shell.header({tab, home, nav, search, tools})`), theme with its pre-paint, mark recolour, icons, helpers and
click-to-copy (`Shell.init({onTheme})`). A tab loads `shell.js` in `<head>` and `shell.css` before its own CSS.

## Job library pipeline
`pipeline/` renders the sheets the library still needs (hidden Visio, 2 at a time) and builds `jobs/`:
[pipeline/README.md](pipeline/README.md). Its `pipeline.library` is the same folder as `data_dir`.

## Search engine
`engine/` builds the search index, cable mates and synonym list from the rendered sheets, and answers queries
(no UI, no Visio). Build steps, data formats and the query language: [engine/README.md](engine/README.md).
Tests: `python -I -m unittest discover -s tests`.

## Security
The server binds `127.0.0.1` only, answers only `Host: localhost|127.0.0.1:<port>`, refuses cross-origin
writes, and never serves files outside the configured folders.
