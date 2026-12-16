"""Jobs tab data: read-only views of the built job library (<data_dir>/jobs) and the field examples (<data_dir>/fx).

Routes (dispatched from server.py; JSON unless noted)
  /api/jobs                   the job list: <data_dir>/jobs/index.json as built, newest first
  /api/jobs/<id>              one job's manifest, each section with `source` (the drawing's path under
                              config `source_root`, for click-to-copy; '' when that is not set)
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
        """Example number ex of shape type m, with each traced sheet's boxes; None if either is unknown."""
        d = _load(os.path.join(self.data_dir, 'fx', 'data.json'))
        if not isinstance(d, dict):
            return None
        t = next((t for t in d.get('types', []) if t.get('m') == m), None)
        try:
            e = t['ex'][int(ex)] if t else None
        except (ValueError, IndexError, TypeError):
            e = None
        if not e:
            return None
        by_name = {j.get('name'): j.get('id') for j in self.index()}
        return dict(m=m, tag=e.get('tag', ''), page=e.get('page', ''), job=e.get('job', ''),
                    job_id=by_name.get(e.get('job')), file=e.get('file', ''),
                    views=[dict(key=v.get('key'), page=v.get('page', ''), hl=v.get('hl', []), focus=v.get('focus'))
                           for v in e.get('views', [])])
