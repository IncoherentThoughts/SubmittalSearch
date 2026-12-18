"""The Estimates home's landing numbers (GET /api/estimating/stats; the fetch-style panel, ui/estimating/estimates/
landing.js). Computed on each request from the home list (Store.home) and each counted document's parsed workbook with
its overrides applied; nothing is cached or stored. Standard library only.

  jobs          entries on the home list (a job with estimates; each No-job-yet estimate on its own); no_job of them
  docs          {base, revision, change}: stored documents by type
  points        I/O points of the jobs as estimated: per counted document (a job's newest of Base and its revisions, plus
                its change orders: revisions.current), every priced block's I/O total (overrides applied, removed rows
                out), summed as the workbook's own totals row sums them (not times the block's units). Not priced
                blocks are out.
  io            the same points by I/O type, in template order (AI, DI, DO, AO, RNET, TPI): [[type, n]]
  blocks        those priced equipment blocks
  rows, checked the overall checklist, as on the home list (sum of the entries' rows and checked)
  completed     entries with every row checked; started: some checked, not all; not_started: none checked
  latest        the newest entry: {id (the document the viewer opens), name, number}
  month         documents uploaded in the current calendar month; last: the newest upload's date (YYYY-MM-DD)
  per_month     documents uploaded per month, the last six months, oldest first: [[YYYY-MM, n]]
  estimators    distinct estimator names across entries
"""
import datetime

from . import overrides, revisions

TYPES = ('AI', 'DI', 'DO', 'AO', 'RNET', 'TPI')


def _months(today, n=6):
    y, m, out = today.year, today.month, []
    for _ in range(n):
        out.append('%04d-%02d' % (y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def stats(store, today=None):
    today = today or datetime.date.today()
    home = store.home()
    by_id = {s['id']: s for s in store.states()}
    io, blocks, docs = {}, 0, dict(base=0, revision=0, change=0)
    for g in home:
        cur = revisions.current(g['docs'])
        for d in g['docs']:
            docs[d['type'] if d['type'] in docs else 'base'] += 1
            st = by_id.get(d['id'])
            if d['id'] not in cur or not st:
                continue
            p = overrides.apply(store.parsed(d['id']) or {}, store.owner(st, by_id).get('overrides'))
            for b in p.get('blocks', []):
                if b.get('not_priced'):
                    continue
                blocks += 1
                for t, v in (b.get('io') or {}).items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        io[t] = io.get(t, 0) + v
    order = [t for t in TYPES if t in io] + sorted(t for t in io if t not in TYPES)
    io_list = [[t, int(io[t]) if float(io[t]).is_integer() else io[t]] for t in order]
    full = [g for g in home if g['rows'] and g['checked'] >= g['rows']]
    started = [g for g in home if g['checked'] and g not in full]
    uploads = [d['uploaded'] or '' for g in home for d in g['docs']]
    this = '%04d-%02d' % (today.year, today.month)
    months = _months(today)
    L = home[0] if home else None
    return dict(
        jobs=len(home), no_job=sum(1 for g in home if not g['job']), docs=docs,
        points=sum(v for _, v in io_list), io=io_list, blocks=blocks,
        rows=sum(g['rows'] for g in home), checked=sum(g['checked'] for g in home),
        completed=len(full), started=len(started), not_started=len(home) - len(full) - len(started),
        latest=dict(id=(next((d for d in L['docs'] if d['label'] == 'Base'), L['docs'][0]))['id'], name=L['name'],
                    number=L['number']) if L else None,
        month=sum(1 for u in uploads if u[:7] == this), last=max(uploads)[:10] if uploads else '',
        per_month=[[m, sum(1 for u in uploads if u[:7] == m)] for m in months],
        estimators=len({g['estimator'].strip().casefold() for g in home if (g['estimator'] or '').strip()}))
