"""Cable mates for jump-to-mate (DESIGN.md › Jump to mate), from the drawing index (no Visio).

usage: python -I engine/build_mates.py [--job <name> ...]   (paths from config.local.json)
out:   <library>/mates/<job id>.json, <library>/mates/report.md, report.json
       (report: per job, resolved = a jump target on a rendered sheet, unresolved = no target, by status)

SystemDraw pairs a cable ("Cable") with its other end ("Cable Dup"): each holds User.ShapeMateID = the UniqueID of the
other. Per drawing file the mate is looked up among the foreground pages of that same file:
  same-page        mate on the cable's own page
  cross-page       mate on another page of the same drawing file
  stale-cross-file the GUID only exists in another drawing file of the job (a copied template): no jump target
  dangling         the GUID exists nowhere (page copied in SystemDraw): no jump target
  no-mate-id       the cable has no ShapeMateID
Nothing is guessed: only same-page / cross-page records carry a jump target. Each target is checked against the
library: mate.in_library (the sheet was rendered) and mate.found (its SVG has the shape, data-s); a target failing
either is counted "target-missing" and the viewer says "mate unknown" for it. Every record keeps the cable's own
mate hints (MateGridLocation like "4.2,D2", MateConnectedDeviceTag, MateTerminalTag) for the "mate unknown" note.

File layout: {"job", "id", "sheets": {<sheet key>: {<shape id>: record}}}; shape id = the top-level Visio shape ID,
the data-s attribute of the slimmed SVG.
"""
import collections
import json
import os
import re
import sys

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import config, sheets  # noqa: E402

CABLE = ('Cable', 'Cable Dup')
STATUSES = ('same-page', 'cross-page', 'stale-cross-file', 'dangling', 'no-mate-id')
HINTS = {'User.MateGridLocation': 'mate_grid', 'User.MateConnectedDeviceTag': 'mate_device',
         'User.MateTerminalTag': 'mate_terminal', 'User.GridLocation': 'grid', 'User.Tag': 'tag'}


def job_mates(job, idx, excluded=(), in_library=None):
    """-> ({sheet key: {shape id: record}}, Counter of statuses). idx = the job's drawing index ({'files': ...})."""
    files = idx['files']
    where = {}                                    # uid -> (file, page id, shape id), every file of the job
    per_file = {}
    for f, fe in files.items():
        u = {}
        for p in fe['pages']:
            if p['background']:
                continue
            for s in p['shapes']:
                if s.get('uid'):
                    u[s['uid']] = (p['id'], s['id'])
                    where.setdefault(s['uid'], (f, p['id'], s['id']))
        per_file[f] = u
    out, counts = collections.defaultdict(dict), collections.Counter()
    for f, fe in files.items():
        if f in excluded:
            continue
        own = per_file[f]
        for p in fe['pages']:
            if p['background']:
                continue
            key = sheets.sheet_key(job, f, p['id'])
            for s in p['shapes']:
                c = s.get('cells') or {}
                if c.get('User.ShapeClass') not in CABLE:
                    continue
                rec = dict(cls=c['User.ShapeClass'])
                rec.update({v: c[k] for k, v in HINTS.items() if c.get(k)})
                mid = c.get('User.ShapeMateID') or ''
                if not mid:
                    rec['status'] = 'no-mate-id'
                elif mid in own:
                    pid, sid = own[mid]
                    mk = sheets.sheet_key(job, f, pid)
                    rec['status'] = 'same-page' if pid == p['id'] else 'cross-page'
                    rec['mate'] = dict(sheet=mk, page_id=pid, shape=sid)
                    if in_library is not None:
                        rec['mate']['in_library'] = mk in in_library
                elif mid in where:
                    of, pid, sid = where[mid]
                    rec['status'] = 'stale-cross-file'
                    rec['stale'] = dict(file=of, page_id=pid, shape=sid)
                else:
                    rec['status'] = 'dangling'
                counts[rec['status']] += 1
                out[key][s['id']] = rec
    return dict(out), counts


DATA_S = re.compile(r'data-s="([^"]+)"')


def svg_shape_ids(path):
    """The data-s shape ids of a rendered sheet SVG; None if the file is missing."""
    try:
        with open(path, encoding='utf-8') as f:
            return set(DATA_S.findall(f.read()))
    except OSError:
        return None


def check_targets(mates, shape_ids):
    """Mark every jump target found / not found. shape_ids(sheet key) -> set of shape ids, or None (no sheet).
    -> Counter with 'resolved' (target on a rendered sheet that has the shape) and 'target-missing'."""
    c = collections.Counter()
    for recs in mates.values():
        for r in recs.values():
            t = r.get('mate')
            if not t:
                continue
            ids = shape_ids(t['sheet']) if t.get('in_library', True) else None
            t['found'] = bool(ids is not None and t['shape'] in ids)
            c['resolved' if t['found'] else 'target-missing'] += 1
    return c


def summary(c):
    """Per-job report row: resolved / unresolved (+ why) from the status and target counts."""
    n = sum(c[s] for s in STATUSES)
    return dict(cables=n, resolved=c['resolved'], unresolved=n - c['resolved'], dangling=c['dangling'],
                stale=c['stale-cross-file'], no_mate_id=c['no-mate-id'], target_missing=c['target-missing'])


COLS = ('cables', 'resolved', 'unresolved', 'dangling', 'stale', 'no_mate_id', 'target_missing')


def build(cfg, only=None, log=print):
    """Write mates/<job id>.json for the jobs named in only (every job when None) and the report (rows of the other
    jobs kept from the last report.json). -> per-job summary rows written"""
    H = cfg['sd_history']
    d = config.out_dir(cfg, 'mates')
    qc = json.load(open(os.path.join(H, 'qc.json'), encoding='utf-8'))
    excluded = collections.defaultdict(set)
    for j, f, _ in qc.get('exclude_files', []):
        excluded[j].add(f)
    jobs = sheets.all_jobs(cfg)
    in_library = {sh['key'] for j in jobs for s in j['sections'] for sh in s['sheets']}
    svg_dir = os.path.join(cfg['library'], 'jobs')
    old = {}
    if only is not None:
        try:
            old = json.load(open(os.path.join(d, 'report.json'), encoding='utf-8')).get('jobs', {})
        except (OSError, ValueError):
            old = {}
    total, rows, built = collections.Counter(), [], {}
    for job in jobs:
        if only is not None and job['name'] not in only:
            if job['name'] in old:
                c = collections.Counter({k: v for k, v in old[job['name']].items()
                                         if k in STATUSES or k in ('resolved', 'target-missing')})
                total.update(c)
                rows.append((job['name'], job['id'], c))
            continue
        idx = json.load(open(os.path.join(H, 'idx', job['name'] + '.json'), encoding='utf-8'))
        m, c = job_mates(job['name'], idx, excluded[job['name']], in_library)
        c.update(check_targets(m, lambda k, jid=job['id']: svg_shape_ids(os.path.join(svg_dir, jid, 'svg', k + '.svg'))))
        tmp = os.path.join(d, job['id'] + '.json.tmp')
        json.dump(dict(job=job['name'], id=job['id'], counts=dict(c), sheets=m),
                  open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, os.path.join(d, job['id'] + '.json'))
        total.update(c)
        rows.append((job['name'], job['id'], c))
        built[job['name']] = summary(c)
    n = sum(total[s] for s in STATUSES)
    t = summary(total)
    rep = ['# Cable mates', '', f'{n} cables in {len(rows)} jobs: {t["resolved"]} resolved (jump target found), '
           f'{t["unresolved"]} unresolved ("mate unknown")', '', '| status | cables | share |', '|---|---|---|']
    rep += [f'| {s} | {total[s]} | {100 * total[s] / max(n, 1):.1f}% |' for s in STATUSES]
    rep += [f'| target-missing (resolved in the index, not on a rendered sheet) | {total["target-missing"]} | '
            f'{100 * total["target-missing"] / max(n, 1):.1f}% |']
    rep += ['', '## Per job', '', '| job | ' + ' | '.join(COLS) + ' |', '|---' * (len(COLS) + 1) + '|']
    for j, _, c in rows:
        r = summary(c)
        rep.append(f'| {j} | ' + ' | '.join(str(r[k]) for k in COLS) + ' |')
    open(os.path.join(d, 'report.md'), 'w', encoding='utf-8').write('\n'.join(rep) + '\n')
    json.dump(dict(total=dict(total, **t), jobs={j: dict(c, id=jid, **summary(c)) for j, jid, c in rows}),
              open(os.path.join(d, 'report.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    log(f"{n} cables; {t['resolved']} resolved, {t['unresolved']} unresolved; " +
        ', '.join(f'{s} {total[s]}' for s in STATUSES + ('target-missing',)))
    return built


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--job', action='append', default=None, help='rebuild only this job (the report keeps the rest)')
    a = ap.parse_args()
    build(config.load(), only=set(a.job) if a.job else None)


if __name__ == '__main__':
    main()
