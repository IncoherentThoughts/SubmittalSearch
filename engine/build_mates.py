"""Cable mates for jump-to-mate (DESIGN.md › Jump to mate), from the drawing index (no Visio).

usage: python -I engine/build_mates.py         (paths from config.local.json)
out:   <library>/mates/<job id>.json, <library>/mates/report.md, report.json

SystemDraw pairs a cable ("Cable") with its other end ("Cable Dup"): each holds User.ShapeMateID = the UniqueID of the
other. Per drawing file the mate is looked up among the foreground pages of that same file:
  same-page        mate on the cable's own page
  cross-page       mate on another page of the same drawing file
  stale-cross-file the GUID only exists in another drawing file of the job (a copied template): no jump target
  dangling         the GUID exists nowhere (page copied in SystemDraw): no jump target
  no-mate-id       the cable has no ShapeMateID
Nothing is guessed: only same-page / cross-page records carry a jump target. Every record keeps the cable's own
mate hints (MateGridLocation like "4.2,D2", MateConnectedDeviceTag, MateTerminalTag) for the "mate unknown" note.

File layout: {"job", "id", "sheets": {<sheet key>: {<shape id>: record}}}; shape id = the top-level Visio shape ID,
the data-s attribute of the slimmed SVG.
"""
import collections
import json
import os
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


def main():
    cfg = config.load()
    H = cfg['sd_history']
    d = config.out_dir(cfg, 'mates')
    qc = json.load(open(os.path.join(H, 'qc.json'), encoding='utf-8'))
    excluded = collections.defaultdict(set)
    for j, f, _ in qc.get('exclude_files', []):
        excluded[j].add(f)
    jobs = sheets.all_jobs(cfg)
    in_library = {sh['key'] for j in jobs for s in j['sections'] for sh in s['sheets']}
    total, rows = collections.Counter(), []
    for job in jobs:
        idx = json.load(open(os.path.join(H, 'idx', job['name'] + '.json'), encoding='utf-8'))
        m, c = job_mates(job['name'], idx, excluded[job['name']], in_library)
        json.dump(dict(job=job['name'], id=job['id'], counts=dict(c), sheets=m),
                  open(os.path.join(d, job['id'] + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        total.update(c)
        rows.append((job['name'], c))
    n = sum(total.values())
    rep = ['# Cable mates', '', f'{n} cables in {len(jobs)} jobs', '', '| status | cables | share |', '|---|---|---|']
    rep += [f'| {s} | {total[s]} | {100 * total[s] / max(n, 1):.1f}% |' for s in STATUSES]
    rep += ['', '## Per job', '', '| job | ' + ' | '.join(STATUSES) + ' |', '|---' * (len(STATUSES) + 1) + '|']
    rep += [f'| {j} | ' + ' | '.join(str(c[s]) for s in STATUSES) + ' |' for j, c in rows]
    open(os.path.join(d, 'report.md'), 'w', encoding='utf-8').write('\n'.join(rep) + '\n')
    json.dump(dict(total=dict(total), jobs={j: dict(c) for j, c in rows}), open(os.path.join(d, 'report.json'), 'w'), indent=1)
    print(n, 'cables;', ', '.join(f'{s} {total[s]}' for s in STATUSES))


if __name__ == '__main__':
    main()
