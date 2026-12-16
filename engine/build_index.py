"""Build the search index: every text-bearing shape of every sheet, with its sheet / section / job and box.

usage: python -I engine/build_index.py [--job <name> ...]   (paths from config.local.json; --job: only those jobs
       are read again, the rest is copied from the last index)
out:   <library>/search/index.json, <library>/search/report.md

Text and boxes come from the raw Visio SVG renders (engine/svgtext.py), so the index holds exactly what the sheet
shows, in the same coordinates the viewer draws in. Rerun after the render pipeline adds or redoes sheets.

Each shape row is [text, el, mid, top, x, y, w, h, soo]: soo = 1 when the text is sequence-of-operation prose
(engine/soo.py), which search leaves out unless asked. Every row is marked again on each build, reused jobs too.
"""
import datetime
import json
import os
import sys
import time

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import config, sheets, soo, svgtext  # noqa: E402

VERSION = 2      # 2: shape rows carry an SOO flag (engine/soo.py) as their 9th field


def reuse(old, old_shapes, shapes):
    """Append a job of a previous index to shapes as it was, its [a, b) ranges moved to the new place. -> job"""
    a, b = old['s']
    d = len(shapes) - a
    shapes.extend(old_shapes[a:b])

    def move(x):
        return dict(x, s=[x['s'][0] + d, x['s'][1] + d])
    return dict(move(old), sections=[dict(move(sec), sheets=[move(sh) for sh in sec['sheets']])
                                     for sec in old['sections']])


def mark_soo(jobs, shapes):
    """set every shape row's SOO flag (its 9th field) from its text and its sheet's name. -> number of SOO shapes"""
    n = 0
    for j in jobs:
        for sec in j['sections']:
            for sh in sec['sheets']:
                a, b = sh['s']
                for k in range(a, b):
                    f = 1 if soo.is_soo(shapes[k][0], sh.get('name', '')) else 0
                    shapes[k] = shapes[k][:8] + [f]
                    n += f
    return n


def build(cfg, log=print, only=None, prev=None):
    """only = job names to read again from their renders; every other job is copied from prev (the last index)
    when prev has it. Default: read every job."""
    t0 = time.perf_counter()
    H = cfg['sd_history']
    shapes, jobs, missing = [], [], []
    stats = dict(jobs=0, sheets=0, shapes=0, pictures=0, missing=0, library_jobs=0, render_jobs=0, reused_jobs=0)
    old = {j['id']: j for j in (prev or {}).get('jobs', [])} if only is not None else {}
    for job in sheets.all_jobs(cfg):
        stats['jobs'] += 1
        stats[job['source'] + '_jobs'] += 1
        if only is not None and job['name'] not in only and job['id'] in old:
            j = reuse(old[job['id']], prev['shapes'], shapes)
            for sec in j['sections']:
                for sh in sec['sheets']:
                    stats['sheets'] += 1
                    stats['pictures'] += sh.get('pictures', 0)
                    if sh.get('missing'):
                        missing.append((j['name'], sec['file'], sh['page_id']))
            jobs.append(j)
            stats['reused_jobs'] += 1
            continue
        ja = len(shapes)
        for sec in job['sections']:
            sa = len(shapes)
            for sh in sec['sheets']:
                a = len(shapes)
                p = sheets.raw_svg(H, job['name'], sec['file'], sh['page_id'])
                pics = 0
                if os.path.exists(p):
                    r = svgtext.extract(p)
                    pics = r['pictures']
                    if not sh.get('number') and r['number'] and r['number'] != '0':
                        sh['number'] = r['number']
                        sh['label'] = f"{r['number']} {sh['name']}"
                    for s in r['shapes']:
                        shapes.append([s['text'], s['el'], s['mid'], s['top']] + s['box'])
                else:
                    missing.append((job['name'], sec['file'], sh['page_id']))
                    sh['missing'] = True
                sh['pictures'] = pics
                sh['s'] = [a, len(shapes)]
                stats['sheets'] += 1
                stats['pictures'] += pics
            sec['s'] = [sa, len(shapes)]
        job['s'] = [ja, len(shapes)]
        jobs.append(job)
    stats['shapes'] = len(shapes)
    stats['soo_shapes'] = mark_soo(jobs, shapes)
    stats['missing'] = len(missing)
    stats['seconds'] = round(time.perf_counter() - t0, 1)
    log(f"{stats['jobs']} jobs, {stats['sheets']} sheets, {stats['shapes']} text shapes ({stats['soo_shapes']} SOO), "
        f"{stats['missing']} sheets without a raw render, {stats['seconds']} s")
    return dict(version=VERSION, built=datetime.datetime.now().isoformat(timespec='seconds'), stats=stats,
                jobs=jobs, shapes=shapes), missing


def load_prev(cfg):
    p = os.path.join(cfg['library'], 'search', 'index.json')
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write(cfg, idx, missing):
    """index.json (atomic, so the server's reload never sees half a file) + report.md"""
    d = config.out_dir(cfg, 'search')
    tmp = os.path.join(d, 'index.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(idx, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, os.path.join(d, 'index.json'))
    s = idx['stats']
    rep = [f"# Search index {idx['built']}", '',
           '| count | n |', '|---|---|'] + [f'| {k} | {v} |' for k, v in s.items()]
    rep += ['', f'## Sheets without a raw render ({len(missing)})', '']
    rep += [f'- {j} / {f} / page {p}' for j, f, p in missing]
    off = [(j['name'], sh['label'], idx['shapes'][k][0]) for j in idx['jobs'] for sec in j['sections']
           for sh in sec['sheets'] if not soo.SHEET.search(sh.get('name', ''))
           for k in range(*sh['s']) if idx['shapes'][k][8]]
    rep += ['', f'## SOO text on other sheets ({len(off)}): left out of search unless SOO is on', '']
    rep += [f'- {j} / {lab}: {t[:100]}' for j, lab, t in off]
    open(os.path.join(d, 'report.md'), 'w', encoding='utf-8').write('\n'.join(rep) + '\n')
    return os.path.join(d, 'index.json')


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--job', action='append', default=None, help='read only this job again; keep the rest as indexed')
    a = ap.parse_args()
    cfg = config.load()
    idx, missing = build(cfg, only=set(a.job) if a.job else None, prev=load_prev(cfg) if a.job else None)
    p = write(cfg, idx, missing)
    print('wrote', p, round(os.path.getsize(p) / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()
