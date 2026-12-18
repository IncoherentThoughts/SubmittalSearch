# engine

Search index, matching, synonyms and cable mates: everything the Jobs and Search UI need, with no UI and no Visio.
Pure Python 3 standard library. Paths come from the git-ignored `config.local.json` at the repo root
(`engine` section, falling back to `pipeline`; see `config.example.json`).

## Build steps

Run from the repo root, after the render pipeline has produced (or updated) sheets:

```
python -I engine/build_index.py      # <library>/search/index.json + report.md
python -I engine/build_mates.py      # <library>/mates/<job id>.json + report.md / report.json
python -I engine/build_synonyms.py   # <library>/synonyms/: seed, review cards, report.md (needs the index)
python -I engine/build_attached.py   # <library>/parts/attached.json (shapes parts are attached to)
python -I -m unittest discover -s tests
```

`build_index.py --job <name>` / `build_mates.py --job <name>` redo only those jobs (refresh uses this): the index
copies every other job's shapes from the last `index.json`, the mates report keeps the other jobs' rows.

Try a query: `python -I engine/search.py "\"HPC\" + RIB" --scope all --together job`.

## Which sheets

`engine/sheets.py` reads the job library (`<library>/jobs/index.json` + `<id>/manifest.json`) and falls back to the
render pipeline's folders for jobs the library does not hold yet, with the same coverage rules. Keys are the
library's: job id `sha1("job|<name>")[:10]`, sheet key `sha1("<job>|<file>|<page id>")[:10]`. Rebuild the index
when the library grows; nothing else changes.

## Text and boxes

Text comes from the **raw** Visio SVG renders (`engine/svgtext.py`): what the sheet shows, foreground page only
(title-block text repeats on every sheet). Per text-bearing shape the index keeps:

| field | meaning |
|---|---|
| text | shape text as drawn, lines joined with a space |
| el | the shape group's SVG id (`shape12-34`); the slimmed SVG keeps it, so the viewer can find the `<text>` and measure it exactly (`getBBox`) |
| mid / top | Visio shape ID / its top-level shape's ID (`data-m` / `data-s` in the slimmed SVG) |
| box | `[x, y, w, h]` in viewBox units (72 per inch, y down): the shape's text block (`v:textRect`) through every transform above it |
| soo | 1 when the text is sequence-of-operation prose (below), else 0 |

Why this box source: the textRect is in the same coordinates the viewer draws, covers grouped and rotated shapes,
and needs no Visio or .vsdx geometry. It is the text *block*, which can be wider than the words; the viewer can
tighten it with `el`. Shapes with no textRect get a box estimated from the text position and font size.

Per sheet the index also counts picture shapes (`foreignObject`: embedded EMF or bitmaps) whose text cannot be
searched, for the "N picture shapes aren't searchable" note.

## Sequence-of-operation text

SOO prose names nearly every point and device, so it turned up for almost any search. `engine/soo.py` marks a shape
as SOO when it has 8+ words and either sits on a sheet whose name says "sequence" (also "sequene"), says "sequence
of operation" itself, or is 100+ characters with 2+ distinct control-sequence cues (`shall`, `run conditions`,
`(adj.)`, `alarms will be provided`, `setpoint`, `upon a rise`, ...). Labels on SOO sheets stay searchable; notes,
cautions, wire specs and riser notes carry at most one cue. The flag is set again on every build, reused jobs too, and
`search/report.md` lists the SOO text found on non-SOO sheets, to check the rule.

Search leaves SOO shapes out of every part (`+` and `-`) unless `soo=True`; the result's `soo_hits` counts the hits in
SOO text when it is searched, so the UI can offer them.

## Query language (DESIGN.md › Search)

| query | matches |
|---|---|
| `zone sensor` | both words inside one shape, any order; each word as a prefix (2+ letters); 5+ letter words with one typo |
| `HPC` | also tag heads: `HPC-1`, `HPC-2A`, `HPC1` |
| `HPC-1` | tag boundary: `HPC-1`, `HPC-1/2`, `HPC1`; not `HPC-10` |
| `"heat pump"` | exact phrase, in order, no prefix, no typo; synonyms still apply |
| `="S/S"` | literal, case-insensitive substring; no synonyms |
| `"HPC" + "RIB"` | every part somewhere in the same container (together in job / section / sheet) |
| `... - "VFD"` | drop containers that contain VFD |

Rank: exact > prefix > typo. No OR, no regex. Scopes: `all`, `job:<id>`, `section:<id>/<file>`,
`page:<id>/<sheet key>` (or a dict `{level, job, section, sheet}`). The container is the narrower of the scope and
the together-in level.

`Engine.search(q, scope, together, max_items, soo=False)` returns `{total, truncated, ms, parts, scope, together,
effective_together, soo, soo_hits, jobs: [{id, name, hits,
by_part, best, sections: [{file, label, hits, by_part, sheets: [{key, page_id, label, pictures, hits, by_part,
items: [{part, kind, el, mid, top, box, snippet, marks, means?}]}]}]}]}`. `means`: on a hit found only through
a synonym, the form it matched (so `HP` hits for heat pump and for horsepower stay apart). Jobs are ranked (best kind, then hit count);
sections and sheets keep TOC order; items within a sheet: by kind, then top-to-bottom. `by_part[i]` counts part i,
which drives the per-part highlight colors. `marks` are character ranges in `snippet`.

## Server endpoint

`GET /api/search?q=…&scope=…&together=…` (`engine/search_api.py`, one route in `submittals/routes.py`). `scope` is `all`
(default), `job`, `section` or `page`, with `job=<id>`, `section=<file>`, `sheet=<key>` as needed (the string form
`job:<id>` etc. also works); `together` is `job` (default), `section` or `sheet`; `soo=1` also searches SOO text; `limit` caps listed items (counts
still cover every hit). 200 returns the `Engine.search()` result above, 400 `{error}` for a bad query, 503 when no
index is built yet. The index loads in the background at server start (~2-3 s for the full library) and reloads by
itself when `index.json` or `synonyms.json` changes.

## Synonyms

`<library>/synonyms/synonyms.json`: `{"groups": [{"forms": ["HPC", "heat pump chiller"], "source": ..., "approved":
true}]}`. Only approved groups are used; one acronym may sit in several groups (several meanings). A part expands by
swapping any run of its words that equals one form for each other form. `build_synonyms.py` only adds glossary
seeds that are not there yet; groups with `source: "review"` belong to the review screen.

`build_synonyms.py` mines review cards into `candidates.json` from: the sheet text (paren form, tag + name in one
shape, a tag beside or under its spelled-out name, schedule rows), labels written both ways across jobs
(`OA Damper` / `Outside Air Damper`), SystemDraw point names and part descriptions in the raw renders, the parts
catalog, and abbreviation tables in the documents under `engine.doc_dirs` (`.xlsx`/`.xlsm` read with the standard
library; PDFs through `pdftotext` when found, `engine.pdftotext` to point at it; text cached in
`synonyms/doccache/`). A pair needs both forms written together or side by side; the meaning's words must spell the
acronym (initials, or the first 2-3 letters of a word: CHW = CHilled Water). Only acronyms that appear on the sheets
get cards; frequent ones with no pair (3+ jobs) get a card with no guess. `--no-docs`, `--no-props` skip sources.
Earlier decisions are kept across runs.

`synreview.py` serves the review screen (`GET` / `PUT /api/synonyms`): approve, type the meaning, I don't know,
or undo; after each answer the `review` groups of `synonyms.json` are rebuilt from every card's decision.

## Cable mates

`<library>/mates/<job id>.json`: `{"job", "id", "counts", "sheets": {<sheet key>: {<top-level shape id>: record}}}`.
Record: `status` (`same-page`, `cross-page`, `stale-cross-file`, `dangling`, `no-mate-id`), the cable's own hints
(`tag`, `grid`, `mate_grid`, `mate_device`, `mate_terminal`), and only for same-page / cross-page a jump target
`mate: {sheet, page_id, shape, in_library, found}`; `found` = the sheet is rendered and its SVG has the shape.
Nothing is guessed. `report.md` / `report.json` give per job: cables, resolved (target found), unresolved, and why
(dangling, stale, no mate id, target missing). The server serves a job's file slimmed at `/api/mates/<job id>`
(`submittals/matesapi.py`): a `mate` only where `found`.

## Shapes and Copy to Visio

`python -I engine/build_shapes.py [--job <name>]` writes `<library>/shapes/<job id>.json`:
`{"job", "id", "sheets": {<key>: {<id>: master name}}, "boxes": {<key>: {<id>: [x, y, w, h]}}, "excluded": {<key>: {<id>: reason}}}`.
`sheets` names stencil shapes (the Shape panel, the Shapes tab's placements); `boxes` covers every top-level shape
but page guides, in SVG points (box-select); `excluded` marks what Copy to Visio never copies: `cable`, `cable-end`,
`zone` from the index's resolved `User.ShapeClass`, and `list` (embedded Excel) read from the drawing's local copy,
only on pages with a foreign object. A full build takes about half a minute.

`engine/vsclip.py` builds Visio's clipboard package (`Visio 15.0 Shapes`) for top-level shapes of one page of a
`.vsdx`: parts found through the relationship files, shapes sliced from the raw page XML, masters and their parts,
pictures and embeddings carried with their rels. The module docstring has the package layout. `submittals/copyapi.py` serves it
at `POST /api/copy-shapes` and writes the clipboard.

## Parts attached to shapes

`python -I engine/build_attached.py` writes `<library>/parts/attached.json`:
`{"jobs": n, "parts": {<part key>: [{"m": master, "jobs": n, "n": n}, ...]}}`, part key = the catalog's `pnorm` of
`Prop.PartNumber`. From the drawing index's glue, foreground pages of the library's sheets: a shape carrying a part
number is attached to stencil shapes glued straight to it and to those at the other end of a connector glued to it
(cable, line); a part on a sub-shape stands for its group, and is also attached to the group. Connectors, cables,
cable ends and zones are never results, nor the part's own master. Cable ends mated on another sheet are not
followed. Ranked by jobs, then placements (one per sheet); the top 10 are kept, and the Parts tab shows the first 3
that are in the stencil index. Always rebuilt whole (about 2 s); refresh runs it after `build_shapes`.
