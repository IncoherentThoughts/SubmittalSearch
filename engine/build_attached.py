"""Which shapes a part is attached to in past jobs, for the Parts tab's "Often attached to" cell.

usage: python -I engine/build_attached.py   (paths from config.local.json)
out:   <library>/parts/attached.json  {"jobs": n, "parts": {<part key>: [{"m": master, "jobs": n, "n": n}, ...]}}

Read from the drawing index (no Visio), foreground pages of the sheets the library holds. A part is any shape whose
own row has Prop.PartNumber; a part on a sub-shape stands for its top-level shape. The part's shape is attached to:
  - a top-level stencil shape glued straight to it (either end of the glue), and
  - one hop on: a stencil shape at the other end of a connector glued to it (a cable, a line, a signal line).
Connectors (1D shapes: BeginX), cables, cable ends and zones are only ever the hop, never a result; nor is the part's
own master or the shape itself. A part on a sub-shape is also attached to the group it sits in (the top-level master).
Cable ends mated on another sheet are not followed: the far end's device is unknown here.

Per part (key = the part number's match key, as the parts catalog's pnorm), shapes are ranked by how many jobs they
were found attached in, then by how many times; the first TOP are kept. Fast enough (~2 s) to rebuild whole.
"""
import json
import os
import re
import sys
from collections import defaultdict

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import config, sheets  # noqa: E402

TOP = 10
NOT_RESULT = {'Cable', 'Cable Dup', 'Zone', 'Signal Line'}


def pkey(pn):
    """Part-number match key: the parts catalog's pnorm (lower case, letters, digits and + only)."""
    return re.sub(r'[^0-9a-z+]', '', str(pn or '').lower())


def _cells(s):
    return s.get('cells') if isinstance(s.get('cells'), dict) else {}


def page_links(page):
    """-> {part key: {master}} for one page: the stencil shapes each part on it is attached to."""
    tops = {str(s['id']): s for s in page.get('shapes') or [] if isinstance(s, dict) and s.get('id') is not None}
    adj = defaultdict(set)
    for g in page.get('glue') or []:
        a, b = str(g.get('frm_top') or g.get('frm')), str(g.get('to_top') or g.get('to'))
        if a != b:
            adj[a].add(b)
            adj[b].add(a)

    def result(sid):
        """the master name if top-level shape sid can be a result, else ''"""
        s = tops.get(sid)
        if not s:
            return ''
        c = _cells(s)
        if 'BeginX' in c or c.get('User.ShapeClass') in NOT_RESULT:
            return ''
        return (s.get('master') or '').strip()

    def hop(sid):
        s = tops.get(sid)
        return bool(s) and ('BeginX' in _cells(s) or _cells(s).get('User.ShapeClass') in NOT_RESULT)

    # (part key, own master, top-level shape it stands for, the group it sits in or '')
    found = []
    for sid, s in tops.items():
        pn = pkey(_cells(s).get('Prop.PartNumber'))
        if pn:
            found.append((pn, (s.get('master') or '').strip(), sid, ''))
    for s in page.get('subs') or []:
        pn = pkey(_cells(s).get('Prop.PartNumber')) if isinstance(s, dict) else ''
        top = str(s.get('top')) if pn else ''
        if pn and top in tops:
            found.append((pn, (s.get('master') or '').strip(), top, result(top)))

    out = defaultdict(set)
    for pn, own, sid, group in found:
        ms = {group} if group else set()
        for n in adj[sid]:
            if hop(n):
                ms.update(result(m) for m in adj[n] if m != sid)
            else:
                ms.add(result(n))
        ms.discard('')
        ms.discard(own)
        if ms:
            out[pn] |= ms
    return out


def job_links(job, idx, keep=None):
    """-> {part key: {master: placements}} over the job's kept foreground pages (one count per page and master)."""
    out = defaultdict(lambda: defaultdict(int))
    for f, fe in (idx.get('files') or {}).items():
        for p in fe.get('pages') or []:
            if p.get('background'):
                continue
            if keep is not None and sheets.sheet_key(job, f, p['id']) not in keep:
                continue
            for pn, ms in page_links(p).items():
                for m in ms:
                    out[pn][m] += 1
    return out


def rank(per_job, top=TOP):
    """per_job = [{part key: {master: placements}}, one per job] -> {part key: [{m, jobs, n}] best first}"""
    agg = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for links in per_job:
        for pn, ms in links.items():
            for m, n in ms.items():
                a = agg[pn][m]
                a[0] += 1
                a[1] += n
    return {pn: [dict(m=m, jobs=j, n=n) for m, (j, n) in
                 sorted(ms.items(), key=lambda x: (-x[1][0], -x[1][1], x[0].lower()))[:top]]
            for pn, ms in sorted(agg.items())}


def build(cfg, only=None, log=print):
    """Write <library>/parts/attached.json from every job (only is accepted for the refresh step, and ignored:
    the counts are across jobs, so it is always rebuilt whole). -> {part key: [...]}"""
    H = cfg['sd_history']
    per_job = []
    for job in sheets.all_jobs(cfg):
        try:
            with open(os.path.join(H, 'idx', job['name'] + '.json'), encoding='utf-8') as f:
                idx = json.load(f)
        except (OSError, ValueError):
            continue
        keep = {sh['key'] for s in job['sections'] for sh in s['sheets']}
        per_job.append(job_links(job['name'], idx, keep))
    parts = rank(per_job)
    d = config.out_dir(cfg, 'parts')
    tmp = os.path.join(d, 'attached.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(dict(jobs=len(per_job), parts=parts), f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, os.path.join(d, 'attached.json'))
    log(f'attached: {len(parts)} parts across {len(per_job)} jobs')
    return parts


if __name__ == '__main__':
    build(config.load())
