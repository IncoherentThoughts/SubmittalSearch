"""Build the search index: every text-bearing shape of every sheet, with its sheet / section / job and box.

usage: python -I engine/build_index.py      (paths from config.local.json)
out:   <library>/search/index.json, <library>/search/report.md

Text and boxes come from the raw Visio SVG renders (engine/svgtext.py), so the index holds exactly what the sheet
shows, in the same coordinates the viewer draws in. Rerun after the render pipeline adds or redoes sheets.
"""
import datetime
import json
import os
import sys
import time

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import config, sheets, svgtext  # noqa: E402

VERSION = 1


def build(cfg, log=print):
    t0 = time.perf_counter()
    H = cfg['sd_history']
    shapes, jobs, missing = [], [], []
    stats = dict(jobs=0, sheets=0, shapes=0, pictures=0, missing=0, library_jobs=0, render_jobs=0)
    for job in sheets.all_jobs(cfg):
        stats['jobs'] += 1
        stats[job['source'] + '_jobs'] += 1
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
    stats['missing'] = len(missing)
    stats['seconds'] = round(time.perf_counter() - t0, 1)
    log(f"{stats['jobs']} jobs, {stats['sheets']} sheets, {stats['shapes']} text shapes, {stats['missing']} sheets "
        f"without a raw render, {stats['seconds']} s")
    return dict(version=VERSION, built=datetime.datetime.now().isoformat(timespec='seconds'), stats=stats,
                jobs=jobs, shapes=shapes), missing


def main():
    cfg = config.load()
    idx, missing = build(cfg)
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
    open(os.path.join(d, 'report.md'), 'w', encoding='utf-8').write('\n'.join(rep) + '\n')
    print('wrote', os.path.join(d, 'index.json'), round(os.path.getsize(os.path.join(d, 'index.json')) / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()
