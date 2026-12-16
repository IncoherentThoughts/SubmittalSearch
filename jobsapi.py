"""Jobs tab data: read-only views of the built job library (<data_dir>/jobs) and the field examples (<data_dir>/fx).

Routes (dispatched from server.py; JSON unless noted)
  /api/jobs                   the job list: <data_dir>/jobs/index.json as built, newest first
  /api/jobs/<id>              one job's manifest, each section with `source` (the drawing's path under
                              config `source_root`, for click-to-copy; '' when that is not set)
  /api/jobs/<id>/shapes       {id, sheets: {<sheet key>: {<shape id>: master name}}, fx: [names with a Field examples
                              card]} for the viewer's Shape panel (built by engine/build_shapes.py)
  /api/jobs/fx?m=&ex=         field example #ex of shape type m: {m, tag, page, job, job_id, views: [{key, hl, focus}]}
  /jobs-data/<id>/<file>      a job's sheet SVG or thumbnail (file, not JSON)

Nothing here writes; nothing reads outside data_dir. The library is rebuilt by pipeline/ and the fx index by
the field-examples tool, so manifests are re-read when their files change (mtime) and kept otherwise.
"""
import json, os, re, threading

ID_RE = re.compile(r'^[0-9a-f]{6,40}$')
_lock = threading.Lock()
_cache = {}           # path -> (mtime, parsed)


def _load(path):
    """Parsed JSON of path, cached until the file changes; None when missing or unreadable."""
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return None
    with _lock:
        hit = _cache.get(path)
        if hit and hit[0] == mt:
            return hit[1]
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    with _lock:
        _cache[path] = (mt, data)
    return data


class Jobs:
    def __init__(self, data_dir, source_root=''):
        self.data_dir = data_dir
        self.jobs_dir = os.path.join(data_dir, 'jobs')
        self.source_root = source_root or ''

    # ---- job list and manifests ----
    def index_path(self):
        return os.path.join(self.jobs_dir, 'index.json')

    def index(self):
        return _load(self.index_path()) or []

    def manifest(self, job_id):
        """The job's manifest plus section `source` paths, or None for an unknown id."""
        if not ID_RE.match(job_id or ''):
            return None
        m = _load(os.path.join(self.jobs_dir, job_id, 'manifest.json'))
        if not isinstance(m, dict):
            return None
        out = dict(m)
        out['sections'] = [dict(s, source=self.source_path(m.get('name', ''), s.get('file', '')))
                           for s in m.get('sections', [])]
        return out

    def shapes(self, job_id):
        """Master name per top-level shape id per sheet, from <data_dir>/shapes/<id>.json; None if unknown / not built."""
        if not ID_RE.match(job_id or ''):
            return None
        d = _load(os.path.join(self.data_dir, 'shapes', job_id + '.json'))
        if not isinstance(d, dict) or d.get('id') != job_id:
            return None
        sh = d.get('sheets') or {}
        fx = _load(os.path.join(self.data_dir, 'fx', 'data.json'))
        types = {t.get('m') for t in fx.get('types', [])} if isinstance(fx, dict) else set()
        names = {n for recs in sh.values() for n in recs.values()}
        return dict(id=job_id, sheets=sh, fx=sorted(names & types))

    def source_path(self, job_name, file):
        """Where the drawing lives (a string to copy; never opened). Empty without `source_root`."""
        if not self.source_root or not job_name or not file:
            return ''
        sep = '\\' if '\\' in self.source_root or re.match(r'^[A-Za-z]:', self.source_root) else '/'
        return self.source_root.rstrip('\\/') + sep + job_name + sep + file

    def data_file(self, rel):
        """<data_dir>/jobs/<id>/<file> for a sheet SVG or thumbnail; None for anything else."""
        parts = rel.split('/')
        if len(parts) == 2 and ID_RE.match(parts[0]) and re.match(r'^thumb\.webp$', parts[1]):
            return os.path.join(self.jobs_dir, parts[0], parts[1])
        if len(parts) == 3 and ID_RE.match(parts[0]) and parts[1] == 'svg' and re.match(r'^[0-9a-f]{6,40}\.svg$', parts[2]):
            return os.path.join(self.jobs_dir, *parts)
        return None

    # ---- field examples ----
    def fx_example(self, m, ex):
        """Example ex of shape type m with each traced sheet's boxes, its wiring paths and the type's other sheets; None if
        unknown. ex is an example's index ("0") or a citation's sheet, c<job>.<sheet> ("c2.0"): that sheet with every
        placement of the type boxed (only when the index gave the sheet a key)."""
        d = _load(os.path.join(self.data_dir, 'fx', 'data.json'))
        if not isinstance(d, dict):
            return None
        t = next((t for t in d.get('types', []) if t.get('m') == m), None)
        if not t:
            return None
        ex = str(ex)
        cm = re.match(r'^c(\d+)\.(\d+)$', ex)
        try:
            if cm:
                c = t['cites'][int(cm.group(1))]
                s = c['sheets'][int(cm.group(2))]
                if not s.get('key'):
                    return None
                hl = [dict(id=h.get('id'), k='dev', inf=0, b=h.get('b')) for h in s.get('hl', [])]
                bs = [h['b'] for h in hl if h.get('b')]
                focus = [min(b[0] for b in bs), min(b[1] for b in bs),
                         max(b[0] + b[2] for b in bs) - min(b[0] for b in bs),
                         max(b[1] + b[3] for b in bs) - min(b[1] for b in bs)] if bs else None
                e = dict(job=c.get('job', ''), file=s.get('file', ''), page=s.get('page', ''), tag='',
                         views=[dict(key=s['key'], page=s.get('page', ''), hl=hl, focus=focus)])
            else:
                e = t['ex'][int(ex)]
        except (ValueError, IndexError, TypeError, KeyError):
            e = None
        if not e:
            return None
        by_name = {j.get('name'): j.get('id') for j in self.index()}
        paths = e.get('paths') or ([dict(pt='', io='', steps=e['steps'])] if e.get('steps') else [])
        return dict(m=m, ex=ex, kind='cite' if cm else 'example', tag=e.get('tag', ''), page=e.get('page', ''),
                    job=e.get('job', ''), job_id=by_name.get(e.get('job')), file=e.get('file', ''), paths=paths,
                    views=[dict(key=v.get('key'), page=v.get('page', ''), hl=v.get('hl', []), focus=v.get('focus'))
                           for v in e.get('views', [])],
                    examples=[dict(job=x.get('job', ''), tag=x.get('tag', ''), page=x.get('page', ''))
                              for x in t.get('ex', [])],
                    cites=[dict(job=c.get('job', ''), date=c.get('date', ''), by=c.get('by', ''), sheets=[
                        dict(file=s.get('file', ''), page=s.get('page', ''), n=s.get('n', 1), open=bool(s.get('key')))
                        for s in c.get('sheets', [])]) for c in t.get('cites', [])])
