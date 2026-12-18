# SubmittalSearch — notes for Claude

Local, read-only browser for past SystemDraw (Visio) submittal jobs. Read `README.md` and `DESIGN.md` before changing anything; decisions there (Q1–Q29, Estimating E1–E29, UI › Look) are settled. Don't reopen them.

## This repo is PUBLIC
Never commit, and never write in issues, PRs or commit messages, any job names, customer names, people's names, company name, SharePoint or local data paths, or rendered data (SVG/PNG/text pulled from jobs). Tests use synthetic fixtures (`tests/fixtures.py`). Machine paths live in the git-ignored `config.local.json`.

## Work
- One issue per branch and PR; the work plan is the open issues, labelled by phase. A PR says `Closes #N` and meets the issue's "Done when".
- Commits use the noreply identity already set in this repo's local git config. Don't set a global identity.
- Python 3.10+, **standard library only**. Run Python with `-I`.
- Tests: `python -I -m unittest discover -s tests`. Add tests for engine rules.
- UI: build to DESIGN.md › UI › Look (Bento layout, colour roles, light and dark). The `prototype/ui-12` branch is a reference only, never merged.
- UI conventions: click-to-copy shows no toast; details go in the right panel; drawings get pan/zoom and fullscreen.
- Job data is read from `data_dir` (see `config.local.json`). Never write to the source drawing folders.
- Visio: only through `pipeline/` (hidden desktop, at most 2 Visio instances at once). No ad-hoc COM scripts.
- Server: `python -I server.py` on port 8790. Another session may already be running it; use a different port for your own checks.
