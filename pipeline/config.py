"""Machine paths for the pipeline, read from the git-ignored config.local.json at the repo root ("pipeline" section).

Keys (see config.example.json):
  sd_history  folder of the existing index / render pipeline (jobs.json, qc.json, idx/, render/, _mirror/, out/jobs_meta.json, render.py, svgslim.py)
  sd_markup   folder with run-hidden.ps1 (hidden-desktop launcher for background Visio)
  library     job library output folder (outside this repo); job data goes to <library>/jobs
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    p = os.path.join(ROOT, 'config.local.json')
    if not os.path.exists(p):
        sys.exit(f'missing {p}: copy config.example.json and fill in the "pipeline" paths')
    c = json.load(open(p, encoding='utf-8')).get('pipeline') or {}
    for k in ('sd_history', 'sd_markup', 'library'):
        if not c.get(k):
            sys.exit(f'config.local.json: pipeline.{k} is not set')
    c['jobs_dir'] = os.path.join(c['library'], 'jobs')
    return c
