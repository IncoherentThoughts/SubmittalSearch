"""Jobs home panel (DESIGN.md › UI › Jobs home panel): the library's numbers, in one JSON object.

Route (dispatched from submittals/routes.py)
  /api/home-stats   {jobs, in_progress, sheets, drawings, span: [first month, last month] | null,
                     latest: {id, name, number} | null, per_year: [[year, jobs], ...] oldest first,
                     kinds: [[kind, sheets], ...] five commonest drawing kinds then Other,
                     mates: {same, other, unknown}, searchable, stencil_shapes, tags, syn_pending, refreshed}

Read from data_dir only: the job index and manifests, mates, the search index, the shape catalog, tags, the synonym
queue and the build report. A file that is missing counts as zero. The result is kept until one of the top-level files
changes (a refresh rewrites them), so it is computed about once per run.
"""
import collections
import glob
import json
import os
import re
import threading

_lock = threading.Lock()
_cache = {}           # data_dir -> (stamp, result)

KINDS_SHOWN = 5


def _paths(d):
    return {
        'index': os.path.join(d, 'jobs', 'index.json'),
        'search': os.path.join(d, 'search', 'index.json'),
        'catalog': os.path.join(d, 'shapefinder', 'data.js'),
        'tags': os.path.join(d, 'tags.json'),
        'syn': os.path.join(d, 'synonyms', 'candidates.json'),
        'report': os.path.join(d, 'report.json'),
        'mates': os.path.join(d, 'mates', 'report.json'),
    }


def _load(p, default=None):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _stamp(paths):
    out = []
    for p in paths.values():
        try:
            out.append(os.path.getmtime(p))
        except OSError:
            out.append(None)
    return tuple(out)


def kind_of(section):
    """A drawing file's kind: its label without the number prefix or a trailing (...); 'Submittal' for the submittal
    drawing; None for blank pages (not counted)."""
    if section.get('submittal'):
        return 'Submittal'
    k = re.sub(r'^[\d.\s]+-?\s*', '', section.get('label') or '').strip()
    k = re.sub(r'\s*\(.*\)$', '', k)
    if k.lower() == 'blank page':
        return None
    return k or 'Other'


def _kinds(d):
    c = collections.Counter()
    for p in glob.glob(os.path.join(d, 'jobs', '*', 'manifest.json')):
        for s in (_load(p) or {}).get('sections', []):
            k = kind_of(s)
            if k:
                c[k] += len(s.get('sheets', []))
    top = c.most_common(KINDS_SHOWN)
    rest = sum(c.values()) - sum(n for _, n in top)
    return [list(x) for x in top] + ([['Other', rest]] if rest else [])


def _mates(d):
    c = collections.Counter()
    for p in glob.glob(os.path.join(d, 'mates', '*.json')):
        if os.path.basename(p) == 'report.json':
            continue
        for sheet in ((_load(p) or {}).get('sheets') or {}).values():
            for shape in sheet.values():
                if isinstance(shape, dict) and shape.get('cls') == 'Cable':
                    c[shape.get('status') or ''] += 1
    same, other = c.pop('same-page', 0), c.pop('cross-page', 0)
    return {'same': same, 'other': other, 'unknown': sum(c.values())}


def _stencil_shapes(p):
    """Masters in the shape catalog (data.js: `window.X = {...}`): the sum of every stencil's shape list."""
    try:
        with open(p, encoding='utf-8') as f:
            t = f.read()
        cat, _ = json.JSONDecoder().raw_decode(t[t.index('{'):])
    except (OSError, ValueError):
        return 0
    return sum(len(v.get('s') or []) for v in (cat.get('st') or {}).values() if isinstance(v, dict))


def compute(d):
    P = _paths(d)
    jobs = _load(P['index'], [])
    dates = sorted(j['first_issued'] for j in jobs if j.get('first_issued'))
    newest = max(jobs, key=lambda j: (j.get('first_issued') or '', j.get('name') or ''), default=None)
    syn = (_load(P['syn'], {}) or {}).get('candidates') or []
    return {
        'jobs': len(jobs),
        'in_progress': sum(1 for j in jobs if j.get('in_progress')),
        'sheets': sum(j.get('sheets') or 0 for j in jobs),
        'drawings': sum(j.get('sections') or 0 for j in jobs),
        'span': [dates[0][:7], dates[-1][:7]] if dates else None,
        'latest': {'id': newest['id'], 'name': newest.get('name', ''), 'number': newest.get('number', '')} if newest else None,
        'per_year': [list(x) for x in sorted(collections.Counter(x[:4] for x in dates).items())],
        'kinds': _kinds(d),
        'mates': _mates(d),
        'searchable': ((_load(P['search'], {}) or {}).get('stats') or {}).get('shapes', 0),
        'stencil_shapes': _stencil_shapes(P['catalog']),
        'tags': len(_load(P['tags'], []) or []),
        'syn_pending': sum(1 for c in syn if c.get('status', 'pending') == 'pending'),   # as engine/synreview.py counts
        'refreshed': str((_load(P['report'], {}) or {}).get('built') or '')[:10],
    }


def stats(d):
    """compute(d), kept until one of the library's top-level files changes."""
    st = _stamp(_paths(d))
    with _lock:
        hit = _cache.get(d)
        if hit and hit[0] == st:
            return hit[1]
    out = compute(d)
    with _lock:
        _cache[d] = (st, out)
    return out
