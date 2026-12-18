"""Jump to mate data (DESIGN.md › Jump to mate): one job's cable mates, from <data_dir>/mates/<job id>.json as built
by engine/build_mates.py. Read-only.

Route (dispatched from submittals/routes.py)
  /api/mates/<job id>   {id, sheets: {<sheet key>: {<shape id>: cable}}}; 404 for an unknown id or no mates file
  cable: {status, cls, tag?, grid?, mate_grid?, mate_device?, mate_terminal?, mate?: {sheet, shape}}

`mate` is present only when the build found the target: a same-page / cross-page mate whose sheet is in the library
and whose SVG has the shape. Anything else (dangling, stale cross-file copy, target not rendered) has no `mate`, and
the viewer shows "mate unknown" with the stored hints. Nothing is guessed here.
"""
import os

from .jobsapi import ID_RE, _load

KEEP = ('status', 'cls', 'tag', 'grid', 'mate_grid', 'mate_device', 'mate_terminal')


def slim(rec):
    out = {k: rec[k] for k in KEEP if rec.get(k)}
    t = rec.get('mate')
    if t and t.get('in_library', True) and t.get('found', True) and t.get('sheet') and t.get('shape'):
        out['mate'] = dict(sheet=t['sheet'], shape=t['shape'])
    return out


class Mates:
    def __init__(self, data_dir):
        self.dir = os.path.join(data_dir, 'mates')

    def job(self, job_id):
        if not ID_RE.match(job_id or ''):
            return None
        d = _load(os.path.join(self.dir, job_id + '.json'))
        if not isinstance(d, dict) or d.get('id') != job_id:
            return None
        return dict(id=job_id, sheets={k: {sid: slim(r) for sid, r in recs.items()}
                                       for k, recs in (d.get('sheets') or {}).items()})
