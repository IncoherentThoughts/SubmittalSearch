"""Shape names for the Jobs viewer's Shape panel: which stencil master each top-level shape on a sheet comes from.

usage: python -I engine/build_shapes.py [--job <name> ...]   (paths from config.local.json)
out:   <library>/shapes/<job id>.json  {"job", "id", "sheets": {<sheet key>: {<shape id>: <master name>}},
                                       "boxes": {<sheet key>: {<shape id>: [x, y, w, h]}}}

Read from the drawing index (no Visio): per foreground page, every top-level shape that has a master. Shape id = the
top-level Visio shape ID, the data-s attribute of the slimmed SVG (as in mates). Shapes with no master (hand-drawn
lines, text boxes, plain groups) are left out; the viewer says "not a stencil shape" for them. Only sheets the
library holds are written. Boxes are in the slimmed SVG's units (points, y down: 72 per inch from the page's top left),
from each shape's Pin / LocPin / Width / Height / Angle cells; they crop the Shapes tab's placement thumbnails.
"""
import json
import math
import os
import sys

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import config, sheets  # noqa: E402


def job_shapes(job, idx, keep=None):
    """-> {sheet key: {shape id: master}} for the job's foreground pages. idx = the job's drawing index ({'files': ...});
    keep = the sheet keys to write (None: every page)."""
    out = {}
    for f, fe in (idx.get('files') or {}).items():
        for p in fe.get('pages') or []:
            if p.get('background'):
                continue
            key = sheets.sheet_key(job, f, p['id'])
            if keep is not None and key not in keep:
                continue
            shapes = p.get('shapes') if isinstance(p.get('shapes'), list) else []
            names = {str(s['id']): s['master'] for s in shapes if s.get('id') is not None and (s.get('master') or '').strip()}
            if names:
                out[key] = names
    return out


def shape_box(cells, page_h):
    """[x, y, w, h] in SVG points (y down) of a top-level shape from its index cells; None without them.
    page_h = the page height in inches. A rotated shape gets the box around its turned corners."""
    try:
        px, py = float(cells['PinX']), float(cells['PinY'])
        w, h = float(cells['Width']), float(cells['Height'])
        lx, ly = float(cells.get('LocPinX', w / 2)), float(cells.get('LocPinY', h / 2))
        a = float(cells.get('Angle') or 0)
        ph = float(page_h)
    except (KeyError, TypeError, ValueError):
        return None
    c, s = math.cos(a), math.sin(a)
    pts = [(px + (x - lx) * c - (y - ly) * s, py + (x - lx) * s + (y - ly) * c) for x, y in ((0, 0), (w, 0), (w, h), (0, h))]
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    return [round(x0 * 72, 1), round((ph - y1) * 72, 1), round((x1 - x0) * 72, 1), round((y1 - y0) * 72, 1)]


def job_boxes(job, idx, keep=None):
    """-> {sheet key: {shape id: [x, y, w, h]}} for the named shapes job_shapes reports (same pages)."""
    out = {}
    for f, fe in (idx.get('files') or {}).items():
        for p in fe.get('pages') or []:
            if p.get('background'):
                continue
            key = sheets.sheet_key(job, f, p['id'])
            if keep is not None and key not in keep:
                continue
            shapes = p.get('shapes') if isinstance(p.get('shapes'), list) else []
            bx = {}
            for s in shapes:
                if s.get('id') is None or not (s.get('master') or '').strip() or not isinstance(s.get('cells'), dict):
                    continue
                b = shape_box(s['cells'], p.get('h'))
                if b:
                    bx[str(s['id'])] = b
            if bx:
                out[key] = bx
    return out


def build(cfg, only=None, log=print):
    """Write shapes/<job id>.json for the jobs named in only (every job when None). -> {job name: shapes named}"""
    H = cfg['sd_history']
    d = config.out_dir(cfg, 'shapes')
    built = {}
    for job in sheets.all_jobs(cfg):
        if only is not None and job['name'] not in only:
            continue
        p = os.path.join(H, 'idx', job['name'] + '.json')
        try:
            with open(p, encoding='utf-8') as f:
                idx = json.load(f)
        except (OSError, ValueError):
            log(f"{job['name']}: no drawing index, skipped")
            continue
        keep = {sh['key'] for s in job['sections'] for sh in s['sheets']}
        m = job_shapes(job['name'], idx, keep)
        bx = job_boxes(job['name'], idx, keep)
        tmp = os.path.join(d, job['id'] + '.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(dict(job=job['name'], id=job['id'], sheets=m, boxes=bx), f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, os.path.join(d, job['id'] + '.json'))
        built[job['name']] = sum(len(v) for v in m.values())
    log(f"{len(built)} jobs, {sum(built.values())} named shapes")
    return built


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--job', action='append', default=None, help='rebuild only this job')
    a = ap.parse_args()
    build(config.load(), only=set(a.job) if a.job else None)


if __name__ == '__main__':
    main()
