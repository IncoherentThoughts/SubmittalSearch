# pipeline

Builds the local job library the app reads: every job's sheets as slimmed SVGs, a manifest and a thumbnail per job.
It sits on top of the existing index / render tools (paths in `config.local.json` › `pipeline`); nothing here writes
to the source job folders, and renders come only from the local job copies.

| Step | Command | What it does |
|---|---|---|
| 1 | `python pipeline/render_missing.py --dry-run` | List drawings that still need rendering (kept pages, no render yet). |
| 2 | `python pipeline/render_missing.py` | Render them in hidden Visio, 2 at a time max, resumable. Progress: `<library>/_render/progress.log`. |
| 3 | `python pipeline/build_library.py` | Slim SVGs, write manifests, index, thumbnails and `<library>/report.md`. Incremental. |

`build_library.py --job "<name>"` rebuilds one job; `--reroll "<name>"` picks a different thumbnail sheet.

## Refresh (keeping it current)
`python -I pipeline/refresh.py --dry-run` compares every job folder under config `source_root` with the local copies
(`<sd_history>/_mirror`) by file time and size and lists new / changed / removed drawings with both dates. It writes
nothing. Without `--dry-run` it redoes **only** those drawings: copy, read (index), render in hidden Visio (through
`render_missing.render()`, at most 2 at once), then for the touched jobs only: slim + manifest (`build_library.build()`),
cable mates and the search index (`engine/`; the other jobs are copied from the last index). New jobs are added;
in-progress jobs (drawings, no issued submittal yet) are included and flagged `in_progress`; jobs left out on purpose
in `jobs.json` stay out. A drawing gone from the source moves to `<sd_history>/_mirror_removed/`. A failed render keeps
the old sheets. Source folders are only listed and read. Manual only: the Jobs tab's Refresh button runs the same
command (`/api/refresh`, `submittals/refreshapi.py`); nothing schedules it. `--job "<name>"` limits it to one job, `--json` prints
progress events. `$SDB_CONFIG` points every step at another config (a scratch library for checks).

## Coverage rules (`coverage.py`)
- Every foreground page of every drawing file, except files in the QC exclude list.
- 01 Submittal: cover and BOM only; table of contents, symbol legend, wire specifications and sample graphics pages
  are skipped; any other 01 page is kept.
- Pages with no foreground shapes and no text are dropped as blank.

## Library layout
```
<library>/jobs/index.json                 [{id, name, number, design_engineer, design_engineer_initials, project_manager,
                                            first_issued, latest_issued, last_saved, sheets, sections, thumb}]  newest first
<library>/jobs/<job id>/manifest.json     {id, name, number, ..., last_saved, sheets, thumb: {key, file, roll},
                                            sections: [{file, label, submittal, saved,
                                                        sheets: [{key, page_id, name, number, label, svg, w, h, kb}]}]}
<library>/jobs/<job id>/svg/<key>.svg     key = sha1("job|file|page id")[:10] (same as the field examples)
<library>/jobs/<job id>/thumb.webp        480 px wide; thumb.json = {roll, key, made_from}
<library>/report.json, report.md          skipped files / pages with reasons, render failures, counts
```
Sheet `label` = sheet number from the page's `PageNumberBlock` + page name (`9.0 EFH Control`), or the page name.
Section `saved` = the drawing's last-saved date.
