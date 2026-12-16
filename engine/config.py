"""Machine paths for the engine, from the git-ignored config.local.json at the repo root ($SDB_CONFIG: another file).

"engine" section (see config.example.json); any key missing there falls back to the "pipeline" section:
  sd_history  folder of the index / render pipeline (jobs.json, qc.json, idx/, render/)
  library     job library folder (outside this repo); the engine writes <library>/search, /mates, /synonyms
  glossary    the team glossary (markdown) that seeds the synonym list
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(need=('sd_history', 'library')):
    p = os.environ.get('SDB_CONFIG') or os.path.join(ROOT, 'config.local.json')
    if not os.path.exists(p):
        sys.exit(f'missing {p}: copy config.example.json and fill in the paths')
    raw = json.load(open(p, encoding='utf-8'))
    c = dict(raw.get('pipeline') or {})
    c.update({k: v for k, v in (raw.get('engine') or {}).items() if v})
    for k in need:
        if not c.get(k):
            sys.exit(f'config.local.json: engine.{k} (or pipeline.{k}) is not set')
    return c


def out_dir(cfg, name):
    d = os.path.join(cfg['library'], name)
    os.makedirs(d, exist_ok=True)
    return d
