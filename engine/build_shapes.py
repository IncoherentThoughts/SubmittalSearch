"""Top-level shapes per sheet for the Jobs viewer: the Shape panel's master names, every shape's box (box-select and
Copy to Visio) and which shapes are never copied.

usage: python -I engine/build_shapes.py [--job <name> ...]   (paths from config.local.json)
out:   <library>/shapes/<job id>.json  {"job", "id", "sheets": {<sheet key>: {<shape id>: <master name>}},
                                       "boxes": {<sheet key>: {<shape id>: [x, y, w, h]}},
                                       "excluded": {<sheet key>: {<shape id>: <reason>}},
                                       "parts": {<sheet key>: {<shape id>: [{"pn": <part number>, "fbo": true|false|null}]}}}

Read from the drawing index (no Visio): per foreground page, its top-level shapes. Shape id = the top-level Visio
shape ID, the data-s attribute of the slimmed SVG (as in mates).
  sheets    shapes that have a master (stencil shapes); hand-drawn lines, text boxes and plain groups are not named,
            the viewer says "not a stencil shape" for them
  boxes     every top-level shape but page guides, in the slimmed SVG's units (points, y down: 72 per inch from the
            page's top left), from each shape's Pin / LocPin / Width / Height / Angle cells; they crop the Shapes tab's
            placement thumbnails and are what the viewer box-selects
  excluded  shapes Copy to Visio never copies (engine/vsclip.py): cable, cable-end, zone (User.ShapeClass, own row
            else master, as the index resolves it) and list (an embedded Excel object, read from the drawing's local
            copy <sd_history>/_mirror/<job>/<file>, only for pages that have a foreign object)
  parts     the part number(s) on a top-level shape and whether each is furnished by others: the shape's own
            Prop.PartNumber first, then its sub-shapes' (a group holding parts), one entry per distinct number, as
            entered. fbo = User.FBO on the same row (None when the row has none). A shape with User.FBO but no part
            number gets one entry with pn "". Shapes with neither are left out.
Only sheets the library holds are written.
"""
import json
import math
import os
import sys

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import config, sheets, vsclip  # noqa: E402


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


def _pages(job, idx, keep):
    """(file, page, sheet key, top-level shapes) for the kept foreground pages."""
    for f, fe in (idx.get('files') or {}).items():
        for p in fe.get('pages') or []:
            if p.get('background'):
                continue
            key = sheets.sheet_key(job, f, p['id'])
            if keep is not None and key not in keep:
                continue
            yield f, p, key, p.get('shapes') if isinstance(p.get('shapes'), list) else []


def job_boxes(job, idx, keep=None):
    """-> {sheet key: {shape id: [x, y, w, h]}} for every top-level shape but page guides."""
    out = {}
    for _, p, key, shapes in _pages(job, idx, keep):
        bx = {}
        for s in shapes:
            if s.get('id') is None or s.get('type') == 'Guide' or not isinstance(s.get('cells'), dict):
                continue
            b = shape_box(s['cells'], p.get('h'))
            if b:
                bx[str(s['id'])] = b
        if bx:
            out[key] = bx
    return out


def job_excluded(job, idx, keep=None, lists=None):
    """-> {sheet key: {shape id: reason}} for the shapes Copy to Visio never copies (cable, cable-end, zone, list).
    lists(file, [page ids]) -> {page id: {list shape ids}}, asked only about pages with a foreign top-level shape;
    None skips lists."""
    out, foreign = {}, {}
    for f, p, key, shapes in _pages(job, idx, keep):
        ex = {}
        for s in shapes:
            c = s.get('cells') if isinstance(s.get('cells'), dict) else {}
            if s.get('id') is not None and c.get('User.ShapeClass') in vsclip.CLASSES:
                ex[str(s['id'])] = vsclip.CLASSES[c['User.ShapeClass']]
            elif s.get('type') == 'Foreign':
                foreign.setdefault(f, {})[str(p['id'])] = key
        if ex:
            out[key] = ex
    if lists:
        for f, pages in foreign.items():
            try:
                found = lists(f, sorted(pages))
            except Exception:          # no local copy, or one the builder can't read: lists stay unknown
                continue
            for pid, ids in (found or {}).items():
                for sid in ids:
                    out.setdefault(pages[pid], {})[str(sid)] = 'list'
    return out


def _fbo(v):
    """User.FBO as stored ('True' / 'False' / '1' / '0') -> True / False; None when absent or unreadable"""
    t = str(v).strip().lower() if v is not None else ''
    return True if t in ('true', '1') else False if t in ('false', '0') else None


def job_parts(job, idx, keep=None):
    """-> {sheet key: {shape id: [{'pn', 'fbo'}]}}: each top-level shape's part numbers (own row, then sub-shapes) and
    furnished-by-others flags."""
    out = {}
    for _, p, key, shapes in _pages(job, idx, keep):
        subs = {}
        for s in p.get('subs') or []:
            if isinstance(s, dict) and s.get('top') is not None:
                subs.setdefault(str(s['top']), []).append(s)
        got = {}
        for s in shapes:
            if s.get('id') is None:
                continue
            sid = str(s['id'])
            rows, seen = [], set()
            for r in [s] + subs.get(sid, []):
                c = r.get('cells') if isinstance(r.get('cells'), dict) else {}
                pn = str(c.get('Prop.PartNumber') or '').strip()
                fbo = _fbo(c.get('User.FBO'))
                if pn and pn not in seen:
                    seen.add(pn)
                    rows.append(dict(pn=pn, fbo=fbo))
                elif not pn and r is s and fbo:
                    rows.append(dict(pn='', fbo=True))
            if rows:
                got[sid] = rows
        if got:
            out[key] = got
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
        pt = job_parts(job['name'], idx, keep)
        mirror = os.path.join(H, '_mirror', job['name'])
        ex = job_excluded(job['name'], idx, keep, lambda f, pids: vsclip.list_ids(os.path.join(mirror, f), pids))
        tmp = os.path.join(d, job['id'] + '.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(dict(job=job['name'], id=job['id'], sheets=m, boxes=bx, excluded=ex, parts=pt), f, ensure_ascii=False,
                      separators=(',', ':'))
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
