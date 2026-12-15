# SubmittalSearch
Comprehensive guide to shapes and wiring in submittals.

A local, read-only browser for past SystemDraw (Visio) submittal jobs: a shape finder, a job viewer with a
sheet TOC and jump-to-mate on cables, and text search across a sheet, section, job or every job.
Nothing opens Visio when you use it: every sheet is pre-rendered.

- Design and decisions: [DESIGN.md](DESIGN.md)
- Work plan: the repo's issues, labelled by phase.

## Status
Design settled; Phase 1 (port to a local server) not started.

## Start / refresh
To be written in Phase 1 (start) and Phase 4 (refresh).

## Data
This repo holds code only. Job data (rendered sheets, thumbnails, search index), tags and machine paths stay
local and are git-ignored; paths go in `config.local.json`.

## Job library pipeline
Render the remaining sheets and build the job library: see [pipeline/README.md](pipeline/README.md).
